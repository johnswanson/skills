;; The Clojure tools on small folders. Run from this folder:  bb tools_test.clj
(require '[babashka.classpath :as classpath]
         '[babashka.fs :as fs]
         '[babashka.process :as process]
         '[clojure.string :as str]
         '[clojure.test :refer [deftest is run-tests]])

(def assets (str (fs/parent (fs/parent (fs/parent (fs/absolutize *file*))))))
(classpath/add-classpath assets)
(require '[design.antiunify :as antiunify])

(defn folder
  "A new temporary folder holding FILES ({path text})."
  [files]
  (let [dir (str (fs/create-temp-dir {:prefix "abstraction-discovery-"}))]
    (doseq [[path text] files]
      (fs/create-dirs (fs/parent (fs/path dir path)))
      (spit (str (fs/path dir path)) text))
    dir))

(defn run
  "What tool NAME (antiunify, discriminators, ...) prints for ARGS, run in a folder holding FILES."
  [name files & args]
  (let [dir (folder files)]
    (try
      (let [r (apply process/shell {:dir dir :out :string :err :string :continue true}
                     "bb" "--classpath" assets "-m" (str "design." name) args)]
        (is (zero? (:exit r)) (:err r))
        (:out r))
      (finally (fs/delete-tree dir)))))

(defn report
  "What antiunify prints for one namespace whose definitions are TEXT."
  [text]
  (run "antiunify" {"src/demo/a.clj" (str "(ns demo.a)\n" text)} "--parallelism" "1" "src"))

(defn exact-copies [out] (first (str/split out #"GROUPS AND PAIRS")))

(defn total
  "The source of a function NAME of PARAMS whose body sums the forms TERMS."
  [name params terms]
  (format "(defn %s %s\n  (let [m (* 2 n)]\n    (when (pos? m)\n      (+ n m %s))))\n" name params terms))

(deftest locals-renamed-one-to-one-are-an-exact-copy
  (let [out (report (str (total "total-a" "[n a b]" "(first a) (second b) (count a)")
                         ;; x for a and y for b, then the two names swapped
                         (total "total-b" "[n x y]" "(first x) (second y) (count x)")
                         (total "total-c" "[n b a]" "(first b) (second a) (count b)")))]
    (is (re-find #"== 3 copies, \d+ nodes, up to the names of locals\n" (exact-copies out)))
    (is (str/includes? out "1 sets of exact copies in 1 entries, 0 groups, 0 pairs"))))

(defn not-an-exact-copy
  "Asserts that OUT, the report on two functions, lists them after the exact copies, with the holes HOLES."
  [out holes]
  (is (str/includes? out "0 sets of exact copies in 0 entries") out)
  (is (not (str/includes? (exact-copies out) "total-")) "the first section does not name them")
  (doseq [h holes] (is (str/includes? out (str "    " h "\n")) out))
  (is (not (str/includes? out "likely exact duplicate")) out))

(deftest one-local-where-the-other-copy-has-two-is-not-an-exact-copy
  (let [one (total "total-one" "[n a]" "(first a) (first a)")
        two (total "total-two" "[n x y]" "(first x) (first y)")]
    ;; the tool anti-unifies from the earlier function, so each order tests one direction of the renaming
    (not-an-exact-copy (report (str one two)) ["?1 = a | x" "?2 = a | y"])
    (not-an-exact-copy (report (str two one)) ["?1 = x | a" "?2 = y | a"])))

(deftest a-local-kept-in-one-place-and-renamed-in-another-is-not-an-exact-copy
  (not-an-exact-copy (report (str (total "total-one" "[n a b]" "(first a) (first a)")
                                  (total "total-two" "[n a b]" "(first a) (first b)")))
                     ["?1 = a | b"]))

(deftest locals-not-renamed-one-to-one-are-not-marked-as-renames
  (let [body (fn [params terms] {:params params :body (list 'when '(pos? n) (list* '+ 'n '(* 2 n) terms))})
        marked? (fn [a b] (:renames-only? (antiunify/candidate a b)))]
    (is (marked? (body '[n a] '((first a) (count a))) (body '[n x] '((first x) (count x)))))
    (is (not (marked? (body '[n a] '((first a) (count a))) (body '[n x y] '((first x) (count y))))))))

(deftest a-path-that-is-not-a-file-is-skipped-and-named
  (let [dir (folder {"src/demo/a.clj" (str "(ns demo.a)\n" (total "total-a" "[n a]" "(first a) (count a)")
                                           (total "total-b" "[n x]" "(first x) (count x)"))
                     "src/demo/bad.clj" "(ns demo.bad)\n(defn broken [x"})]
    (try
      ;; what Emacs leaves beside a file that is being edited: a symbolic link to nothing
      (fs/create-sym-link (fs/path dir "src/demo/.#a.clj") "nobody@host.123:456")
      (doseq [tool ["antiunify" "discriminators" "namesakes" "footprint"]]
        (let [{:keys [exit out err]} (process/shell {:dir dir :out :string :err :string :continue true}
                                                    "bb" "--classpath" assets "-m" (str "design." tool) "src")]
          (is (zero? exit) (str tool "\n" err))
          (is (= 1 (count (re-seq #"skipped src/demo/\.#a\.clj:" err))) (str tool " names the path once\n" err))
          (is (str/includes? err "skipped the rest of src/demo/bad.clj after a form it cannot read")
              (str tool " still reports a file that it cannot parse\n" err))
          (when (= tool "antiunify")
            (is (str/includes? out "1 sets of exact copies in 1 entries") out))))
      (finally (fs/delete-tree dir)))))

(let [{:keys [fail error]} (run-tests)]
  (System/exit (if (zero? (+ fail error)) 0 1)))
