(ns contract.recording
  "Legacy oracle by record and replay.

  The original code runs once, in a JVM of its own, on generated cases, and what it does is saved as data. Each check
  then runs the current code alone on the same cases and compares. The two versions never share a JVM, so no state
  of one can reach the other, and no copy of the original code is needed.

  An oracle spec is a namespace with two vars:

    cases    a test.check generator of one case: plain data, printable and readable
    observe  (fn [case] observation): runs the code on the case and returns, as data, everything a caller can
             observe. `attempt` captures a call's value, printed form, output and exception.

  Cases run in order in one JVM, so state the code keeps between calls evolves the same way when recording and when
  replaying. Observations compare by their printed form, with identity hashes removed: `[1]` and `(1)` differ, `1`
  and `1N` differ, and so does a map whose keys print in another order.

  Loaded by path, never copied into the project (see oracle.sh):

    clojure -M -i recording.clj -i oracle/spec.clj -m contract.recording record oracle.spec oracle/recording.edn N SEED
    clojure -M -i recording.clj -i oracle/spec.clj -m contract.recording replay oracle.spec oracle/recording.edn [N]"
  (:require [clojure.java.io :as io]
            [clojure.java.shell :as shell]
            [clojure.string :as str]
            [clojure.test.check.generators :as gen]))

(defn canon
  "The printed form of x with identity hashes removed, so that two JVMs print the same observation alike."
  [x]
  (-> (binding [*print-length* nil *print-level* nil] (pr-str x))
      (str/replace #"@[0-9a-f]{4,}" "@?")
      (str/replace #"0x[0-9a-f]{4,}" "0x?")))

(defn attempt
  "Calls f with output captured. Returns {:value v :printed (pr-str v) :out s :err s}, or {:thrown class :data
  ex-data :out s :err s}. Printing the value inside the capture realizes lazy results while output is still captured.
  Exceptions compare by class and ex-data, never by message: a JVM's helpful NullPointerException messages name
  locals, and a rename changes them."
  [f]
  (let [out (java.io.StringWriter.) err (java.io.StringWriter.)
        r (binding [*out* out *err* err]
            (try (let [v (f)] {:value v :printed (canon v)})
                 (catch Throwable t {:thrown (.getName (class t)) :data (ex-data t)})))]
    (assoc r :out (str out) :err (str err))))

(defn- spec-var [spec-ns sym]
  (or (ns-resolve (the-ns spec-ns) sym)
      (throw (ex-info (str spec-ns " has no var " sym) {:spec spec-ns}))))

(defn generate-cases
  "N cases from generator g, the same N for the same SEED: case i is generated with seed SEED+i at a size that cycles
  through 0..99, as test.check grows sizes."
  [g n seed]
  (mapv (fn [i] (gen/generate g (mod i 100) (+ seed i))) (range n)))

(defn- git-head []
  (try (str/trim (:out (shell/sh "git" "rev-parse" "HEAD"))) (catch Exception _ nil)))

(defn record!
  "Runs the spec's observe on its fixed cases (the optional var `fixed`, a vector of cases), then on N generated cases
  (SEED), and writes the recording to PATH: one case per line, the fixed cases first. The rows go through a writer of
  their own, never *out*, so output the code prints outside `attempt` cannot get into the recording."
  [spec-ns path n seed]
  (let [fixed (vec (some-> (ns-resolve (the-ns spec-ns) 'fixed) deref))
        cases (into fixed (generate-cases @(spec-var spec-ns 'cases) n seed))
        observe @(spec-var spec-ns 'observe)
        f (java.io.File. (str path))
        row (fn [^java.io.Writer w x] (.write w (binding [*print-length* nil *print-level* nil] (pr-str x))) (.write w "\n"))]
    (some-> (.getParentFile f) .mkdirs)
    (with-open [w (io/writer f)]
      (row w {:spec spec-ns :seed seed :n n :fixed (count fixed) :base-commit (git-head)})
      (doseq [c cases]
        (row w {:case (canon c) :obs (canon (observe c))})))
    {:recorded (count cases) :fixed (count fixed) :path (str path)}))

(defn read-recording
  "The recording at PATH as {:header :rows}. Throws when a row is not a recorded case or the number of rows is not the
  number the header promises: a recording damaged that way would let a replay pass without checking every case."
  [path]
  (let [[header & rows] (str/split-lines (slurp path))
        header (read-string header)
        rows (vec (map-indexed (fn [i line]
                                 (let [r (try (read-string line) (catch Exception _ ::unreadable))]
                                   (if (and (map? r) (string? (:case r)) (string? (:obs r)))
                                     r
                                     (throw (ex-info (str path " is damaged: row " (inc i) " is not a recorded case: "
                                                          (subs line 0 (min 200 (count line))))
                                                     {:row (inc i)})))))
                               rows))
        expected (+ (:n header) (or (:fixed header) 0))]
    (when (not= expected (count rows))
      (throw (ex-info (str path " is damaged: the header promises " expected " cases, it has " (count rows))
                      {:expected expected :rows (count rows)})))
    {:header header :rows rows}))

(defn replay
  "Runs the spec's observe on the first N recorded cases (all of them without N; the fixed cases when N is :fixed), in
  recorded order, and compares each observation with the recording. Returns {:pass? true :cases k} or the first
  divergence."
  ([spec-ns path] (replay spec-ns path nil))
  ([spec-ns path n]
   (let [{:keys [header rows]} (read-recording path)
         n (if (= n :fixed) (or (:fixed header) 0) n)
         _ (when (and n (> n (count rows)))
             (throw (ex-info (str "asked for " n " cases; the recording has " (count rows)) {:n n})))
         rows (if n (subvec rows 0 n) rows)
         observe @(spec-var spec-ns 'observe)]
     (loop [i 0]
       (if (= i (count rows))
         {:pass? true :cases i}
         (let [{:keys [case obs]} (rows i)
               actual (canon (observe (read-string case)))]
           (if (= actual obs)
             (recur (inc i))
             {:pass? false :cases (inc i) :index i :case case :expected obs :actual actual})))))))

(defn wipe!
  "Removes every loaded namespace whose name starts with one of PREFIXES, and forgets that it was loaded, so the next
  require evaluates it from its file again: fresh atoms, defonce, memoized functions, multimethods and protocols. For
  checks in a warm REPL. It does not reach state the code put outside its own namespaces (clojure.core's global
  hierarchy, print-method, the spec registry, Java statics, running threads): a fresh JVM does."
  [& prefixes]
  (let [doomed (for [n (all-ns) :let [s (str (ns-name n))]
                     :when (some #(str/starts-with? s %) prefixes)]
                 (ns-name n))]
    (doseq [s doomed]
      (remove-ns s)
      (dosync (commute @#'clojure.core/*loaded-libs* disj s)))
    (vec doomed)))

(defn- abbreviate [s] (if (> (count s) 2000) (str (subs s 0 2000) " ...") s))

(defn -main [cmd spec path & [n seed]]
  (let [spec-ns (symbol spec)]
    (case cmd
      "record" (do (prn (record! spec-ns path (Long/parseLong n) (Long/parseLong seed)))
                   (shutdown-agents) (System/exit 0))
      "replay" (let [r (replay spec-ns path (if (= n "fixed") :fixed (some-> n Long/parseLong)))]
                 (if (:pass? r)
                   (println "ORACLE-PASSED" (:cases r) "cases")
                   (do (println "ORACLE-DIVERGED at case" (:index r))
                       (println "case:    " (abbreviate (:case r)))
                       (println "expected:" (abbreviate (:expected r)))
                       (println "actual:  " (abbreviate (:actual r)))))
                 (shutdown-agents)
                 (System/exit (if (:pass? r) 0 1))))))
