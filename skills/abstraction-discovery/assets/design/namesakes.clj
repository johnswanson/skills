(ns design.namesakes
  "Lists function definitions in different namespaces whose names are the same or nearly the same: a starting point
  for one job done in different code. Two namespaces that each define `fetch-json`, or `retry` and `with-retry`, often
  hold two versions of one job, written apart and never compared. The name is only a hint: a common name such as
  `start!` or `valid?` can name a different job in each namespace, and reading decides.

  A name is split into words at -, _, ., >, < and /, with a final ! ? * or ' dropped and a plural s dropped. A word is
  weighted by its rarity, log(N / df), where N is the number of distinct names and df the number of names that hold
  the word: `fetch` says more than `get`. Names with the same words are one set; a longer name joins the set of a
  shorter name whose words it holds and that carries most of its weight (see namesakes). A word of one or two letters
  never makes a set. A set needs two namespaces.

  Sets are ranked by the weight of their words times the log of the number of their namespaces, so that
  `parse-csv-row` in three namespaces comes before `run` in ten. A set none of whose definitions is called by name in
  the code read is listed after the others: a name that a convention or a framework gives (an event handler passed to
  a registration, `-main`) is the same in every namespace without being one job, and code called only from outside
  the paths read (scripts, other source roots) or run by hand at a REPL lands there too. Only a set whose bodies are also unrelated is listed
  there (similarity below 0.6, see similarity): uncalled copies of one body, such as a vendored library's public
  functions, keep their rank. Then pairs of definitions whose docstrings share rare
  words are listed, when their names are not in one set: the same job under two names.

  Usage: bb --classpath <skill>/assets -m design.namesakes src/ [--top N]"
  (:require [clojure.set :as set]
            [clojure.string :as str]
            [design.antiunify :as au]))

(defn- function-def?
  "True when FORM defines a function: what design.antiunify/def-kind reads (defn and macros of its shape), or a
  defmulti. A value defined under one name in several namespaces (a config map, a registry atom) is a convention, not
  a job; so is each defmethod of one multimethod."
  [form]
  (and (seq? form) (symbol? (first form))
       (or (= :defn (au/def-kind form)) (= "defmulti" (name (first form))))))

(defn definitions
  "Every top-level function definition under PATHS: {:ns :file :line :name :doc}."
  [paths]
  (vec (for [f (au/source-files paths)
             :let [forms (au/read-forms f)
                   ns-form (first (filter #(and (seq? %) (= 'ns (first %))) forms))
                   ns-name (when ns-form (second ns-form))]
             form forms
             :when (function-def? form)
             :let [nm (au/def-name form)
                   more (if (symbol? (second form)) (nnext form) (next form))
                   doc (first (filter string? (take 3 more)))
                   ;; the names the definition refers to, as written, to see which namesake calls which
                   refs (into #{} (filter symbol?) (tree-seq coll? seq more))]]
         {:ns ns-name :file (str f) :line (:line (meta form)) :name nm :doc doc :refs refs :form (vec more)})))

(def ^:private applying
  "Functions that call the functions given to them: a function passed to one of these is used as a function, as if it
  were called by name. A function passed to any other (a registration) is not."
  '#{map mapv filter filterv remove keep keep-indexed map-indexed mapcat some every? not-any? not-every? reduce
     reduce-kv run! sort-by group-by partition-by juxt comp partial apply fnil memoize complement update update-in
     update-vals update-keys swap! swap-vals! iterate repeatedly take-while drop-while split-with min-key max-key
     frequencies-by trampoline transduce into sequence eduction completing pmap})

(defn uses
  "{:called #{[ns name]} :referred #{[ns name]}} over the files under PATHS. Called: by name in call position, or
  passed to a function that calls it (see applying). Referred to: as a value in any other way, which is how a handler
  is registered: a var quote (#'on-save), an argument to another call (register!), an element of a vector, map or set.
  A qualified name resolves through the file's :as aliases, an unqualified one through its :refer lists, else to the
  file's own namespace. A call from a macro's template is neither."
  [paths]
  (let [called (volatile! (transient #{})) referred (volatile! (transient #{}))]
    (doseq [f (au/source-files paths)
            :let [forms (au/read-forms f)
                  ns-form (first (filter #(and (seq? %) (= 'ns (first %))) forms))
                  own (when ns-form (second ns-form))
                  aliases (if ns-form (au/ns-aliases ns-form) {})
                  refers (into {} (for [clause (drop 2 ns-form)
                                        :when (and (seq? clause) (= :require (first clause)))
                                        spec (rest clause)
                                        :when (vector? spec)
                                        :let [[lib & opts] spec
                                              r (:refer (apply hash-map (take (* 2 (quot (count opts) 2)) opts)))]
                                        :when (sequential? r)
                                        s r]
                                    [s lib]))
                  res (fn [h] [(if-let [a (namespace h)] (get aliases (symbol a) (symbol a)) (get refers h own))
                               (symbol (name h))])
                  call! #(vswap! called conj! (res %))
                  refer! #(vswap! referred conj! (res %))]
            form forms
            :let [defined (when (au/def-kind form) (second form))]
            x (tree-seq coll? seq form)
            :when (coll? x)]
      (if (and (seq? x) (symbol? (first x)))
        (let [[h & args] x]
          (cond (= 'var h) (when (symbol? (first args)) (refer! (first args)))
                (= 'quote h) nil
                :else (let [applies? (contains? applying (symbol (name h)))]
                        (call! h)
                        (doseq [a args :when (and (symbol? a) (not= a defined))]
                          (if applies? (call! a) (refer! a))))))
        (when-not (seq? x)
          (doseq [a (if (map? x) (mapcat identity x) x) :when (symbol? a)] (refer! a)))))
    {:called (persistent! @called) :referred (persistent! @referred)}))

(defn calls
  "#{[ns name]} of the functions called by name in the files under PATHS (see uses)."
  [paths]
  (:called (uses paths)))

(defn similarity
  "How alike the bodies of a set's MEMBERS are: for each member, the best Jaccard similarity of its small shapes (as
  design.antiunify/shapes finds them) with a member in another namespace, averaged over the members. Copies score
  near 1; handlers that a convention names alike, about 0.1 to 0.4. So do some real cases of one job in different
  code, which is why a low score alone never moves a set."
  [members]
  (let [ms (vec members)
        ss (mapv (comp au/shapes :form) ms)
        jac (fn [a b] (if (and (seq a) (seq b)) (/ (count (set/intersection a b)) (double (count (set/union a b)))) 0.0))]
    (/ (reduce + (for [i (range (count ms))]
                   (reduce max 0.0 (for [j (range (count ms)) :when (not= (:ns (ms i)) (:ns (ms j)))]
                                     (jac (ss i) (ss j))))))
       (max 1 (count ms)))))

(def convention-similarity
  "Below this similarity, a set that no code read calls by name is listed apart (see -main)."
  0.6)

(defn words
  "The words of name NM: split at - _ . > < /, lower case, a final ! ? * ' dropped, and a plural s dropped from a
  word of more than three letters (sites, site)."
  [nm]
  (->> (str/split (str/lower-case (str/replace (str nm) #"[!?*']+$" "")) #"[-_.></]+")
       (remove str/blank?)
       (map #(if (and (> (count %) 3) (str/ends-with? % "s") (not (str/ends-with? % "ss"))) (subs % 0 (dec (count %))) %))
       set))

(defn- weights
  "{word weight} over the distinct names of DEFS."
  [defs]
  (let [names (distinct (map :name defs))
        n (count names)
        df (frequencies (mapcat words names))]
    (into {} (map (fn [[w d]] [w (Math/log (/ (double (max n 2)) d))])) df)))

(defn namesakes
  "Sets of definitions in different namespaces with the same or similar names, most telling first:
  [{:names {name count} :members [...] :words #{...} :weight w}].

  Names with the same words (valid, valid?; parse-row, parse-rows) are one set. A longer name joins the set of a
  shorter name whose words it holds (with-retry joins retry, parse-csv-row joins parse-row) when those words carry
  at least MIN-SHARE of its weight and at least MIN-WEIGHT. It joins one set only, the one whose words weigh most, so
  every name of a set holds the set's words and sets do not chain through a word they share with a third name. A set
  is ranked by the weight of its words times the log of the number of its namespaces: a specific name defined in many
  places first. MIN-SHARE is 0.7 and MIN-WEIGHT 2.0 by default."
  ([defs] (namesakes defs {}))
  ([defs opts]
   (let [{:keys [min-share min-weight]} (merge {:min-share 0.7 :min-weight 2.0} opts)
         w (weights defs)
         weight (fn [ws] (reduce + 0.0 (map w ws)))
         by-words (group-by (comp words :name) defs)
         keys* (vec (keys by-words))
         ;; an index from each word to the word sets that hold it
         index (reduce (fn [m k] (reduce #(update %1 %2 (fnil conj []) k) m k)) {} keys*)
         ;; a word of one or two letters (x, n, of) is too short to say what a name means
         telling (fn [ws] (filter #(> (count %) 2) ws))
         parent-of (fn [k]
                     (let [wk (weight k)]
                       (->> (distinct (mapcat index k))
                            (filter (fn [s] (and (< (count s) (count k)) (every? k s) (seq (telling s))
                                                 (>= (weight s) min-weight) (>= (weight s) (* min-share wk)))))
                            (sort-by (fn [s] [(- (weight s)) (str (sort s))]))
                            first)))
         parent (into {} (keep (fn [k] (when-let [p (parent-of k)] [k p]))) keys*)
         root (fn [k] (loop [k k] (if-let [p (parent k)] (recur p) k)))]
     (->> (group-by root keys*)
          (map (fn [[r ks]]
                 (let [members (sort-by (juxt :file :line) (mapcat by-words ks))]
                   {:names (into (sorted-map-by #(compare (str %1) (str %2)))
                                 (map (fn [[nm ds]] [nm (count ds)])) (group-by :name members))
                    :members members :words r :weight (weight r)})))
          ;; a set needs two namespaces, and a word of three letters or more
          (filter #(and (next (distinct (map :ns (:members %)))) (seq (telling (:words %)))))
          (sort-by (fn [s] [(- (* (:weight s) (Math/log (count (distinct (map :ns (:members s))))))) (str (sort (:words s)))]))
          vec))))

(defn- doc-words [doc]
  (when doc
    (set (remove #(< (count %) 4) (re-seq #"[a-z][a-z0-9-]+" (str/lower-case doc))))))

(defn doc-pairs
  "Pairs of definitions in different namespaces whose docstrings share rare words: [{:a :b :score :shared}], by
  weighted Jaccard of their words, at least MIN-SCORE and MIN-SHARED words.

  A pair whose weighted Jaccard is at least MIN-SCORE shares at least MIN-SCORE of each side's weight. So each
  docstring looks up the others only through its heaviest words, up to the point where the weight left is below
  MIN-SCORE of its total: a pair that shares none of them cannot pass. Common words, which every docstring has, are
  never looked up, and the pairs found are the same as comparing every pair."
  ([defs] (doc-pairs defs {}))
  ([defs {:keys [min-score min-shared] :or {min-score 0.35 min-shared 3}}]
   (let [ds (vec (filter #(seq (doc-words (:doc %))) defs))
         dw (mapv #(doc-words (:doc %)) ds)
         n (count ds)
         df (frequencies (mapcat seq dw))
         w (into {} (map (fn [[x d]] [x (Math/log (/ (double (max n 2)) d))])) df)
         index (reduce (fn [m i] (reduce #(update %1 %2 (fnil conj []) i) m (dw i))) {} (range n))
         total (fn [ws] (reduce + 0.0 (map w ws)))]
     (->> (au/par-mapcat
           (fn [i]
             (let [ws (sort-by (fn [x] [(- (w x)) x]) (dw i))
                   wi (total ws)
                   ;; the heaviest words, until the rest weighs less than MIN-SCORE of the whole
                   prefix (loop [[x & more] ws rest-w wi acc []]
                            (if (or (nil? x) (< rest-w (* min-score wi))) acc (recur more (- rest-w (w x)) (conj acc x))))]
               (for [j (distinct (mapcat index prefix))
                     :when (and (> j i) (not= (:ns (ds i)) (:ns (ds j))))
                     :let [shared (set/intersection (dw i) (dw j))
                           sw (total shared)
                           score (/ sw (- (+ (total (dw i)) (total (dw j))) sw))]
                     :when (and (>= (count shared) min-shared) (>= score min-score))]
                 {:a (ds i) :b (ds j) :score score :shared (sort-by (comp - w) shared)})))
           (range n))
          (sort-by (comp - :score))
          vec))))

(defn- where [d] (str (:file d) ":" (:line d) " " (:ns d) "/" (:name d)))

(declare run)

(defn -main
  "Options: --top N (default 40): sets of names shown, and pairs of docstrings shown. --def-macros a,b and --not-defs
  a,b add or remove heads read as function definitions (design.antiunify/def-kind)."
  [& args]
  (let [[args binds] (au/common-options args)]
    (with-bindings binds (run args))))

(defn- run [args]
  (let [[paths opts] (loop [[a & more] args paths [] opts {:top 40}]
                       (cond (nil? a) [paths opts]
                             (= "--top" a) (recur (rest more) paths (assoc opts :top (Long/parseLong (first more))))
                             :else (recur more (conj paths a) opts)))
        paths (or (seq paths) ["src"])
        defs (definitions paths)
        all-sets (namesakes defs)
        {:keys [called referred]} (uses paths)
        {sets true uncalled false} (group-by (fn [s] (boolean (or (some #(called [(:ns %) (:name %)]) (:members s))
                                                                  (>= (similarity (:members s)) convention-similarity))))
                                             all-sets)
        sets (vec sets)
        print-set (fn [{:keys [names members]}]
                    (println (format "== %s   (%d definitions in %d namespaces)"
                                     (str/join ", " (map (fn [[nm c]] (if (> c 1) (str nm " x" c) (str nm))) names))
                                     (count members) (count (distinct (map :ns members)))))
                    (doseq [d members
                            ;; another member's name in the body: unqualified (not its own), or qualified (a wrapper of
                            ;; the same name in another namespace)
                            :let [calls (sort (map str (filter #(and (contains? names (symbol (name %)))
                                                                     (or (namespace %) (not= % (:name d))))
                                                               (:refs d))))]]
                      ;; a wrapper and what it wraps (fetch and fetch-reply) share a name without doing one job twice
                      (println "  " (where d) (if (seq calls) (str "  [calls " (str/join ", " calls) "]") "")))
                    (println))
        set-of (into {} (for [[i s] (map-indexed vector all-sets) nm (keys (:names s))] [nm i]))
        ;; docstring pairs that the sets of names do not already hold: the same job under different names
        docs (remove (fn [{:keys [a b]}] (and (set-of (:name a)) (= (set-of (:name a)) (set-of (:name b)))))
                     (doc-pairs defs))]
    (binding [*out* *err*] (println "read" (count defs) "function definitions"))
    (println "SAME OR SIMILAR NAMES in different namespaces, most specific and widest first:")
    (println)
    (run! print-set (take (:top opts) sets))
    (println (count sets) "sets;" (min (:top opts) (count sets)) "shown")
    (println)
    (println "NEVER CALLED BY NAME in the code read, with unrelated bodies: handlers and entry points that a convention")
    (println "names alike, or code called only from outside these paths or by hand at a REPL. Read a set here when its")
    (println "members could share a job:")
    (println)
    (doseq [s (take (:top opts) uncalled)]
      ;; registered (a handler) or never referred to (dead, external, run by hand, or registered by its macro)
      (println (if (some #(referred [(:ns %) (:name %)]) (:members s))
                 "[registered: referred to as a value, not called]"
                 "[never referred to in the code read: dead code, called from outside it or by hand, or registered by the macro that defines it]"))
      (print-set s))
    (println (count uncalled) "sets;" (min (:top opts) (count uncalled)) "shown")
    (println)
    (println "DOCSTRINGS that share rare words, under names in different sets:")
    (println)
    (doseq [{:keys [a b score shared]} (take (:top opts) docs)]
      (println (format "%.2f  %s  ~  %s" score (where a) (where b)))
      (println "   " (str/join " " (take 10 shared)))
      (println))
    (println (count docs) "pairs;" (min (:top opts) (count docs)) "shown")
    (shutdown-agents)))
