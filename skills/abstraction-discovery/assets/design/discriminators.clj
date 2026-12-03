(ns design.discriminators
  "Finds one value tested in many places: the shotgun-surgery smell, and a
  second source of variation axes alongside anti-unification.

  A discrimination is a test of some SUBJECT against a constant: (= status :open),
  (case (:status order) :paid ...), (#{:a :b} x), (contains? #{...} x),
  (condp = x ...). Subjects are normalized so the same thing reached two ways
  still groups together where it can: (:status line), (order/status line) and a
  local named status are reported side by side.

  The report ranks subjects by how many top-level definitions test them. A
  subject tested in several places usually means callers reach into a
  representation; the candidate is the thing's operations, named for what
  callers mean, with a dispatch point (a multimethod, a protocol, a map of
  policies) behind them where behavior varies by value.

  A subject tested across unrelated parts of a codebase (a :status key of orders, of shipments and of users) is split
  into families: values tested together in one definition belong to one family. Each family is one set of variants;
  several families on one key are one idiom repeated, which is a finding too. Beside each definition of a family, the
  report shows the values it tests when they are not all of the family's.

  With entity declarations (legacy-refactoring, references/entities.md) in design/entities/, or in the folder given
  with --entities DIR, a test of an owner function's result in another namespace, such as (= :backordered
  (order/line-status line)) in a report, is also listed as a leak behind an operation: the caller still knows the
  entity's values.

  Usage: bb --classpath <skill>/assets -m design.discriminators [--entities DIR] src/"
  (:require [clojure.java.io :as io]
            [clojure.set :as set]
            [clojure.string :as str]
            [clojure.walk :as walk])
  (:refer-clojure :exclude [ns-aliases]))

(defn- ns-aliases
  "{alias lib} from the :require clauses of an ns form (libspecs with :as or :as-alias)."
  [ns-form]
  (into {} (for [clause (drop 2 ns-form)
                 :when (and (seq? clause) (= :require (first clause)))
                 spec (rest clause)
                 :when (vector? spec)
                 :let [[lib & opts] spec
                       m (apply hash-map (take (* 2 (quot (count opts) 2)) opts))]
                 ;; a ClojureScript libspec can name a JavaScript module by a string
                 :when (symbol? lib)
                 a [(:as m) (:as-alias m)]
                 :when (symbol? a)]
             [a lib])))

(defn- refer-map
  "{sym lib} for the names an ns form refers by :refer [...]."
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

(defn- resolve-subject
  "The fully qualified symbol a subject symbol names through the ns form's aliases and refers, or nil."
  [ns-form subj]
  (when (and (symbol? subj) ns-form)
    (if-let [a (namespace subj)]
      (symbol (str (get (ns-aliases ns-form) (symbol a) a)) (name subj))
      (when-let [lib (get (refer-map ns-form) subj)] (symbol (str lib) (name subj))))))

(defn read-forms
  "Every top-level form of FILE. Auto-resolved keywords (::x, ::alias/x) resolve as in the file itself: the file's
  ns form is read first, and its aliases are set up in a namespace of the same name before the rest is read. A tagged
  literal with no reader (#js in ClojureScript) reads as its value. When a form cannot be read, the forms before it
  are kept and the file is named on stderr."
  [file]
  (binding [*read-eval* false
            *default-data-reader-fn* (fn [_ v] v)]
    (let [text (slurp file)
          opts {:eof ::eof :read-cond :allow :features #{:clj}}
          reader #(java.io.PushbackReader. (java.io.StringReader. text))
          head (try (with-open [r (reader)] (read opts r)) (catch Exception _ nil))
          ns-form (when (and (seq? head) (= 'ns (first head)) (symbol? (second head))) head)
          file-ns (when ns-form
                    (try
                      (let [n (create-ns (second ns-form))]
                        (binding [*ns* n]
                          (doseq [[a lib] (ns-aliases ns-form)]
                            (create-ns lib)
                            (try (alias a lib) (catch Exception _ nil))))
                        n)
                      (catch Exception _ nil)))]
      (binding [*ns* (or file-ns *ns*)]
        (with-open [r (reader)]
          (loop [acc []]
            (let [f (try (read opts r)
                         (catch Exception e
                           (binding [*out* *err*]
                             (println "skipped the rest of" (str file) "after a form it cannot read:" (.getMessage e)))
                           ::eof))]
              (if (= f ::eof) acc (recur (conj acc f))))))))))

(def ^:private skipped (atom #{}))

(defn- source-files
  "The .clj, .cljc and .cljs files under PATHS. A path of such a name that is not a file, such as a symbolic link to
  nothing (an editor's lock file), is left out and named on stderr, once."
  [paths]
  (for [p paths
        ^java.io.File f (file-seq (io/file p))
        :when (re-find #"\.clj[cs]?$" (str f))
        :when (or (.isFile f)
                  (when-not (or (.isDirectory f) (@skipped (str f)))
                    (swap! skipped conj (str f))
                    (binding [*out* *err*] (println (str "skipped " f ": it is not a file (a link to nothing?)")))))]
    f))

(defn- unthread
  "X with each ->, ->>, some-> and some->> form rewritten as the nested calls it stands for, so that a test written
  in a thread, (-> x :kind (= :a)), reads as (= (:kind x) :a). some-> and some->> stop at nil when they run; for a
  test, the nesting is the same."
  [x]
  (walk/prewalk
   (fn [f]
     (if (and (seq? f) (symbol? (first f)) (contains? '#{-> ->> some-> some->>} (symbol (name (first f))))
              (next f))
       (let [last? (contains? '#{->> some->>} (symbol (name (first f))))]
         (reduce (fn [acc step]
                   (cond (seq? step) (if last? (concat step [acc]) (list* (first step) acc (rest step)))
                         :else (list step acc)))
                 (second f) (nnext f)))
       f))
   x))

(defn- constant? [x]
  (or (keyword? x) (string? x) (number? x) (char? x) (boolean? x)
      ;; a named value such as regions/EU
      (and (symbol? x) (namespace x) (re-matches #"[A-Z][A-Z0-9_\-]*" (name x)))))

(defn subject-key
  "Normalizes the tested expression: (:k x) -> :k, (f x) -> f, a local -> its
  name, anything else -> its printed form."
  [x]
  (cond
    (and (seq? x) (keyword? (first x))) (first x)
    (and (seq? x) (symbol? (first x)) (= 2 (count x))) (first x)
    (and (seq? x) (= 'get (first x)) (keyword? (nth x 2 nil))) (nth x 2)
    (symbol? x) x
    :else (pr-str x)))

(defn- tests-in
  "Every [subject constant local?] discrimination inside form x. local? is true when the subject is a bare local name."
  [x]
  (let [out (volatile! [])
        ;; a bare symbol without a namespace is a local: [subject constant local?]
        add (fn [subj c] (vswap! out conj [(subject-key subj) c (and (symbol? subj) (nil? (namespace subj)))]))]
    (walk/prewalk
     (fn [f]
       (when (seq? f)
         (let [[h a b & more] f]
           (cond
             (#{'= 'not= 'identical?} h)
             (cond (and (constant? b) (not (constant? a))) (add a b)
                   (and (constant? a) (not (constant? b))) (add b a))

             (= 'case h)
             (doseq [k (take-nth 2 (cons b more))
                     :when (not= k (last (cons b more)))]  ; skip default
               (if (seq? k) (doseq [kk k] (add a kk)) (add a k)))

             (and (set? h) a) (doseq [c h :when (constant? c)] (add a c))

             (and (= 'contains? h) (set? a)) (doseq [c a :when (constant? c)] (add b c))

             (and (= 'condp h) (#{'= 'identical?} a))
             (let [[subj & clauses] (cons (first more) (rest more))]
               (doseq [c (take-nth 2 clauses) :when (constant? c)] (add subj c))))))
       f)
     (unthread x))
    @out))

(defn- def-name [form]
  (when (and (seq? form) (symbol? (second form))
             (str/starts-with? (name (first form)) "def"))
    (second form)))

(defn- qualified-def [site] (symbol (str (:ns site)) (str (:def site))))

(defn discriminations
  "All discriminations under the given paths, one map per site."
  [paths]
  (vec (for [f (source-files paths)
             :let [forms (read-forms f)
                   ns-form (some #(when (and (seq? %) (= 'ns (first %))) %) forms)
                   ns-name (second ns-form)]
             form forms
             :let [d (def-name form)]
             :when d
             [subj c local?] (tests-in form)]
         {:file (str f) :ns ns-name :def d :subject subj :value c :local? local?
          :resolved (resolve-subject ns-form subj)})))

(defn- unquoted [x] (if (and (seq? x) (= 'quote (first x))) (second x) x))

(defn entity-declarations
  "The declarations in DIR (design/entities/*.clj): {:entity :owner :edges}, read without evaluating them."
  [dir]
  (vec (for [^java.io.File f (sort (file-seq (io/file dir)))
             :when (and (.isFile f) (str/ends-with? (.getName f) ".clj"))
             :let [d (last (read-forms f))]
             :when (map? d)]
         {:entity (:entity d) :file (str f)
          :owner (set (unquoted (:owner d))) :edges (set (unquoted (:edges d)))})))

(defn entity-leaks
  "Sites outside an entity's owner and edges that test the result of an owner function against constants: the
  entity's values leak through a getter. [{:entity :fn :definition :values}], one per definition and function."
  [sites decls]
  (->> (for [{:keys [ns resolved] :as site} sites
             :when resolved
             {:keys [entity owner edges]} decls
             :when (and (contains? owner (symbol (namespace resolved)))
                        (not (contains? owner ns)) (not (contains? edges ns)))]
         [[entity resolved (qualified-def site)] (:value site)])
       (reduce (fn [m [k v]] (update m k (fnil conj #{}) v)) (sorted-map-by #(compare (str %1) (str %2))))
       (mapv (fn [[[e f d] vs]] {:entity e :fn f :definition d :values (vec (sort-by str vs))}))))


(defn- joins?
  "True when a definition testing the values VS belongs to a family with the values FVS: most of VS are in it. One
  shared value (an :open that orders and tickets both have) does not join two families of three."
  [vs fvs]
  (> (* 2 (count (set/intersection vs fvs))) (count vs)))

(defn- near?
  "True when namespaces A and B are the same, siblings, or parent and child: they differ at most in the last segment
  of the longer one (shop.order, shop.order.view, shop.cart)."
  [a b]
  (let [sa (str/split (str a) #"\.") sb (str/split (str b) #"\.")
        common (count (take-while true? (map = sa sb)))]
    (>= common (dec (max (count sa) (count sb))))))

(defn- joined
  "The families of FAMS that definition G joins. G joins each family that holds most of its values. When it would join
  several, it joins only those for which it tests a value the others lack. Short keywords (:open, :active, :error)
  are reused with different meanings in unrelated parts of a codebase, so a definition that tests only words two
  families share does not show that they are one family. If no family has such a value, G joins those in a namespace
  near its own, or none."
  [g fams]
  (let [cands (filter #(joins? (:values g) (:values %)) fams)]
    (if (< (count cands) 2)
      cands
      (let [own (fn [f] (set/difference (set/intersection (:values g) (:values f))
                                        (apply set/union (map :values (remove #(identical? f %) cands)))))
            distinct* (filter #(seq (own %)) cands)]
        (if (seq distinct*)
          distinct*
          (filter (fn [f] (some #(near? (first (:namespaces g)) %) (:namespaces f))) cands))))))

(defn families
  "The sites of one subject split into families: a definition joins the families that hold most of the values it
  tests (see joined), and those families become one. [{:values #{...} :definitions #{...} :namespaces #{...}
  :tested {definition #{values}}}], largest first. A family whose definitions span several namespaces is one
  namespace reading another's representation."
  [ss]
  (->> (group-by qualified-def ss)
       (sort-by (comp - count val))      ; the definitions testing the most values first: they seed the families
       (map (fn [[d s]] (let [vs (set (map :value s))]
                          {:definitions #{d} :values vs :namespaces #{(:ns (first s))} :tested {d vs}
                           :local? (every? :local? s)})))
       (reduce (fn [fams g]
                 (let [in (set (joined g fams))]
                   (conj (vec (remove in fams))
                         (apply merge-with (fn [a b] (cond (map? a) (merge a b) (set? a) (set/union a b) :else (and a b)))
                                g in))))
               [])
       (sort-by (comp - count :definitions))
       vec))

(defn- numbers?
  "True when every value is a number. Small integers tested in many places are bounds and counts, not a thing's kinds,
  so such a family is not flagged across namespaces."
  [values]
  (every? number? values))

(defn report-data
  "Subjects ranked by how many definitions test them, each with its families of values."
  [sites]
  (->> (group-by :subject sites)
       (map (fn [[subj ss]]
              {:subject subj
               :families (families ss)
               :definitions (vec (sort (set (map #(symbol (str (:ns %)) (str (:def %))) ss))))
               :values (vec (sort-by str (set (map :value ss))))
               :sites (count ss)}))
       (sort-by (juxt (comp - count :definitions) (comp - :sites)))
       vec))

(defn -main [& args]
  (let [[opt dir & more] args
        [entities-dir paths] (if (= opt "--entities") [dir more] ["design/entities" args])
        sites (discriminations (or (seq paths) ["src"]))
        decls (when (.isDirectory (io/file entities-dir)) (entity-declarations entities-dir))
        rows (report-data sites)]
    (doseq [{:keys [subject definitions values sites families]} rows
            :when (or (> (count definitions) 1) (> sites 2))]
      (println (format "%-24s tested in %d definition(s), %d site(s), values %s"
                       (pr-str subject) (count definitions) sites (pr-str values)))
      (if (= 1 (count families))
        (do (when (and (next (:namespaces (first families))) (not (numbers? (:values (first families)))))
              (println "  [across namespaces:" (str/join ", " (sort (:namespaces (first families)))) "]"))
            (doseq [d definitions] (println "    " d)))
        (do (println (format "  %d families of values (one idiom repeated):" (count families)))
            (doseq [{fv :values fd :definitions fns :namespaces ft :tested} families]
              (println (str "    family " (pr-str (vec (sort-by str fv)))
                            (cond (numbers? fv) "   [numbers: bounds or counts, rarely kinds]"
                                  (next fns) (str "   [across namespaces: " (str/join ", " (sort fns)) "]"))))
              ;; the values each definition tests, when not all of the family's: why it is in the family
              (doseq [d (sort fd) :let [tv (ft d)]]
                (println "      " d (if (= tv fv) "" (pr-str (vec (sort-by str tv))))))))))
    (when-let [leaks (seq (entity-leaks sites decls))]
      (println)
      (println "ENTITY LEAKS behind an operation: the caller tests what an owner function returns against constants,")
      (println "so it still knows the entity's values. Ask the owner the caller's question instead.")
      (doseq [{:keys [entity fn definition values]} leaks]
        (println (format "  %s  %s tests (%s ...) against %s" entity definition fn (pr-str values)))))
    (shutdown-agents)))
