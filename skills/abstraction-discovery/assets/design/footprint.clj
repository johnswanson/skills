(ns design.footprint
  "Finds definitions that probably do one job in different code: they use the same domain keys and call the same
  functions, though their syntax shares nothing that anti-unification could see.

  The footprint of a body is a set: the keywords in it and in its parameters (a name in {:keys [a b]} is the key :a),
  and the vars it refers to outside clojure.core, with aliases resolved and a simple name that the file defines or
  refers to taken as that var. Other simple names are locals and are dropped, and so is the definition's own name. A
  key is weighted by its rarity, log(N / df), where df is the number of bodies that have it: a key in half of the
  codebase says little. Two bodies score the weighted Jaccard of their footprints, the weight of the keys they share
  over the weight of all their keys.

  The search is exact for that score: a pair scoring at least MIN-SCORE shares at least that part of either side's
  weight, so it must share one of the smaller side's rarest keys whose weight is more than (1 - MIN-SCORE) of its
  total; only those keys are looked up in an index from key to bodies. What a footprint holds and how keys are
  weighted is a heuristic: a high score means the two bodies work on the same things, not that they do the same job.
  Reading decides that.

  Pairs that antiunify reports (the same syntax), pairs of arities of one definition, and pairs with fewer than
  MIN-SHARED shared keys are left out. Pairs are ranked by the weight they share, so that two bodies sharing many rare
  keys come before two small bodies sharing all of their few. A pair where one calls the other is marked: a caller
  and its callee, or a producer and a consumer of one structure, share keys without doing one job.

  The report shows the top pairs joined into families: definitions connected through the top pairs are one entry
  with its members, since siblings that share one library fill a ranked list of pairs. --top N sets how many entries.

  Usage: bb --classpath <skill>/assets -m design.footprint src/ [--top N]"
  (:require [clojure.string :as str]
            [design.antiunify :as au]))

(defn- referred
  "{sym lib} from the :refer [...] lists of an ns form's :require clauses."
  [ns-form]
  (into {} (for [clause (drop 2 ns-form)
                 :when (and (seq? clause) (= :require (first clause)))
                 spec (rest clause)
                 :when (vector? spec)
                 :let [[lib & opts] spec
                       m (apply hash-map (take (* 2 (quot (count opts) 2)) opts))]
                 :when (sequential? (:refer m))
                 s (:refer m)]
             [s lib])))

(def ^:private def-heads '#{def defn defn- defmacro defmulti defonce defprotocol defrecord deftype})

(def ^:private core-names (set (keys (ns-publics 'clojure.core))))

(defn- destructured-keys
  "The keys named by the destructuring map M: {:keys [a b]} names :a and :b, {:x/keys [a]} names :x/a."
  [m]
  (for [[k v] m
        :when (and (keyword? k) (#{"keys" "syms" "strs"} (name k)) (vector? v))
        s v
        :when (symbol? s)]
    (keyword (or (namespace s) (namespace k)) (name s))))

(def ^:private destructuring-words #{:keys :strs :syms :as :or})

(defn footprint
  "The set of keys of body B, a map from antiunify's bodies. RESOLVE maps a symbol to the var it names, or nil for a
  local or a clojure.core name."
  [b resolve]
  (let [out (volatile! #{})
        walk (fn walk [x]
               (cond (keyword? x) (when-not (or (destructuring-words x) (= "keys" (name x)))
                                    (vswap! out conj x))
                     (symbol? x) (when-let [v (resolve x)] (vswap! out conj v))
                     (map? x) (do (vswap! out into (destructured-keys x))
                                  (doseq [[k v] x] (walk k) (walk v)))
                     (coll? x) (doseq [c x] (walk c))))]
    (walk (:params b))
    (walk (:body b))
    @out))

(defn- library?
  "True of a namespace that is not the project's: Clojure's own (clojure.string, cljs.core) or a Java class
  (Long/MAX_VALUE, java.io.File/separator). Two bodies that both split strings do not do one job."
  [lib]
  (let [n (str lib)]
    (or (str/starts-with? n "clojure.") (str/starts-with? n "cljs.")
        ;; a class name: its last segment is capitalized
        (Character/isUpperCase (char (first (last (str/split n #"\."))))))))

(defn- resolver
  "A function from a symbol to the var it names in the file whose top-level FORMS are given, or nil."
  [forms]
  (let [ns-form (first (filter #(and (seq? %) (= 'ns (first %))) forms))
        ns-name (when ns-form (second ns-form))
        aliases (when ns-form (au/ns-aliases ns-form))
        refers (when ns-form (referred ns-form))
        ;; the names this file defines: the def forms, and every form that antiunify reads as a function
        defs (set (for [f forms :when (and (seq? f) (symbol? (second f))
                                          (or (def-heads (first f)) (au/def-kind f)))]
                    (second f)))]
    (fn [s]
      (let [n (namespace s)]
        (cond (str/includes? (name s) "__") nil                            ; a gensym
              n (let [lib (get aliases (symbol n) (symbol n))]
                  (when-not (library? lib) (symbol (str lib) (name s))))
              (defs s) (symbol (str ns-name) (name s))
              (and (refers s) (not (library? (refers s)))) (symbol (str (refers s)) (name s))
              (core-names s) nil
              ;; Java interop: .method, Class., a class name
              :else nil)))))

(defn footprints
  "Antiunify's bodies under PATHS, each with ::keys, its footprint, and ::var, the var it defines."
  [paths]
  (vec (for [f (au/source-files paths)
             :let [forms (au/read-forms f)
                   resolve (resolver forms)]
             form forms
             b (au/method-bodies f form)
             :let [own (resolve (if (symbol? (:name b)) (:name b) (symbol "_")))]]
         (assoc b ::var own ::keys (disj (footprint b resolve) own)))))

(defn- def-of [b] [(:file b) (:name b)])

(defn pairs
  "Pairs of FPS (from footprints) whose weighted Jaccard is at least MIN-SCORE and that share at least MIN-SHARED keys:
  [{:a :b :score :weight :shared}], :weight the weight of the keys they share and :shared those keys rarest first.
  Ranked by :weight, so that pairs sharing many rare keys come first. Bodies with fewer than MIN-SHARED keys are
  skipped. SKIP? is true of pairs to leave out. One pair per two definitions: the one of their arities sharing the
  most weight."
  ([fps opts] (pairs fps opts nil))
  ([fps {:keys [min-score min-shared skip?] :or {min-score 0.3 min-shared 3 skip? (constantly false)}} progress]
   (let [fps (filterv #(>= (count (::keys %)) min-shared) fps)
         n (count fps)
         df (frequencies (mapcat ::keys fps))
         w (into {} (map (fn [[k d]] [k (Math/log (/ (double n) d))])) df)
         ;; each footprint rarest first
         sorted (mapv #(vec (sort-by (fn [k] [(- (w k)) (str k)]) (::keys %))) fps)
         total (mapv #(reduce + (map w %)) sorted)
         index (persistent! (reduce (fn [m i] (reduce (fn [m k] (assoc! m k (conj (get m k []) i))) m (sorted i)))
                                    (transient {}) (range n)))]
     (->> (range n)
          (au/par-mapcat (fn [i]
                    (when (and progress (zero? (mod i 500))) (progress i n))
                    (let [ks (sorted i)
                          ;; the rarest keys whose weight is more than (1 - min-score) of the total
                          need (* (- 1 min-score) (total i))
                          prefix (loop [acc 0.0 j 0]
                                   (if (or (= j (count ks)) (> acc need)) j (recur (+ acc (w (ks j))) (inc j))))
                          a (fps i)
                          ka (::keys a)]
                      (for [j (into #{} (comp (mapcat #(index (ks %))) (filter #(> % i))) (range prefix))
                            :let [b (fps j)]
                            :when (not= (def-of a) (def-of b))
                            :let [shared (filterv (::keys b) ks)
                                  sw (reduce + (map w shared))
                                  score (/ sw (- (+ (total i) (total j)) sw))]
                            :when (and (>= score min-score) (>= (count shared) min-shared) (not (skip? a b)))]
                        {:a a :b b :score score :weight sw :shared shared}))))
          (group-by (fn [p] (set [(def-of (:a p)) (def-of (:b p))])))
          vals
          (map #(apply max-key :weight %))
          ;; a high score on two keys says less than a high score on twelve
          (sort-by (comp - :weight))
          vec))))

(defn families
  "The first N entries of the ranked pairs PS: pairs in rank order are joined into families (definitions connected
  through pairs), up to the pair that would start entry N + 1. Siblings of one family (several handlers built on one
  library) then take one entry, not one per pair. [{:members [...] :pairs [...]}], in the order of each family's best
  pair."
  [ps n]
  (loop [[p & more] ps parent {} order []]
    (let [root (fn [x] (loop [x x] (let [q (get parent x x)] (if (= q x) x (recur q)))))
          done (fn []
                 (let [fams (group-by (fn [p] (root (def-of (:a p)))) order)]
                   (->> (vals fams)
                        (map (fn [ps] {:pairs ps
                                       :members (sort-by (juxt :file :line)
                                                         (vals (into {} (map (juxt def-of identity)) (mapcat (juxt :a :b) ps))))}))
                        (sort-by (fn [f] (.indexOf ^java.util.List order (first (:pairs f))))))))]
      (if (nil? p)
        (done)
        (let [a (def-of (:a p)) b (def-of (:b p))
              known? (fn [x] (contains? parent x))
              n-fams (count (distinct (map root (keys parent))))]
          (if (and (not (known? a)) (not (known? b)) (>= n-fams n))
            (done)
            (let [parent (cond-> parent (not (known? a)) (assoc a a) (not (known? b)) (assoc b b))
                  root (fn [x] (loop [x x] (let [q (get parent x x)] (if (= q x) x (recur q)))))
                  ra (root a) rb (root b)]
              (recur more (if (= ra rb) parent (assoc parent ra rb)) (conj order p)))))))))

(defn- where [b] (str (:file b) (when (:line b) (str ":" (:line b))) " " (:name b)))

(declare run)

(defn -main
  "Options: --top N (default 30): the number of entries, a pair or a family each. --def-macros a,b and --not-defs a,b
  add or remove heads read as function definitions (design.antiunify/def-kind)."
  [& args]
  (let [[args binds] (au/common-options args)]
    (with-bindings binds (run args))))

(defn- run [args]
  (let [[paths opts] (loop [[a & more] args paths [] opts {:top 30}]
                       (cond (nil? a) [paths opts]
                             (= "--top" a) (recur (rest more) paths (assoc opts :top (Long/parseLong (first more))))
                             :else (recur more (conj paths a) opts)))
        log (fn [& xs] (binding [*out* *err*] (apply println xs)))
        paths (or (seq paths) ["src"])
        fps (footprints paths)
        _ (log "comparing" (count fps) "bodies")
        ;; a pair that antiunify reports is the same syntax: step 1 has it. Only footprint's own pairs are
        ;; anti-unified, each arity of one definition against each arity of the other.
        arities (group-by def-of fps)
        shapes-of (memoize (fn [b] (au/shapes (:body b))))
        same? (memoize (fn [da db]
                         (boolean (some (fn [[a b]] (au/reported a b {} shapes-of))
                                        (for [a (arities da) b (arities db)] [a b])))))
        left-out (atom #{})                    ; filled from par-mapcat's threads
        ps (pairs fps {:skip? (fn [a b] (when (same? (def-of a) (def-of b))
                                          (swap! left-out conj #{(def-of a) (def-of b)})
                                          true))}
                  (fn [i n] (log (format "  footprints: %d of %d bodies" i n))))]
    (let [fams (families ps (:top opts))
          calls? (fn [a b] (or ((::keys a) (::var b)) ((::keys b) (::var a))))]
      (doseq [{:keys [members pairs]} fams]
        (if (= 1 (count pairs))
          (let [{:keys [a b score weight shared]} (first pairs)]
            (println (format "%.2f  %s  ~  %s   shared weight %.1f%s" score (where a) (where b) weight
                             ;; a caller and its callee work on the same things, but do not do the same job
                             (if (calls? a b) "  [one calls the other]" "")))
            (println "   " (str/join " " (take 12 shared)) (if (> (count shared) 12) (str "... (" (count shared) ")") "")))
          (let [files (distinct (map :file members))
                ;; the keys most of the family's pairs share
                common (->> (frequencies (mapcat :shared pairs)) (sort-by (comp - val)) (map key) (take 12))]
            (println (format "== family of %d definitions, %d pairs, in %d file%s; best %.2f"
                             (count members) (count pairs) (count files) (if (= 1 (count files)) "" "s")
                             (:score (first pairs))))
            (doseq [m members] (println "  " (where m)))
            (println "    shared most:" (str/join " " common))
            (when-let [cs (seq (filter #(calls? (:a %) (:b %)) pairs))]
              (println (format "    %d of its pairs are a caller and its callee" (count cs))))))
        (println))
      (println (count ps) "pairs;" (count (mapcat :pairs fams)) "shown in" (count fams) "entries;"
               (count @left-out) "left out as step-1 pairs"))
    (shutdown-agents)))
