(ns design.antiunify
  "Finds 'the same algorithm, subject to details' by anti-unification.

  Plotkin's least general generalization (1970): given two expressions, build
  the most specific pattern both are instances of, with a hole wherever they
  differ. The same pair of differing subterms always gets the same hole, so a
  consistently renamed local is one hole, not many.

  A pair of function bodies whose generalization is large and has few holes is
  a candidate for one higher-order function. Holes in operator position are
  the functions to pass in. This finds candidates mechanically; deciding
  whether to extract, and naming the result, is judgement left to a reviewer.

  Pairs that share a member and fit one pattern are reported as a group, with one pattern for all of its members.

  Usage: clojure -M -m design.antiunify src/   (prints ranked candidates)
  Options: --no-contexts (match inside guard and binding forms only)
           --subtrees (compare every subtree of 15 nodes or more, and keep only maximal pairs)"
  (:require [clojure.java.io :as io]
            [clojure.java.shell :as sh]
            [clojure.string :as str]
            [clojure.walk :as walk])
  (:refer-clojure :exclude [ns-aliases]))

;; ---------------------------------------------------------------------------
;; Reading code as data

(defn ns-aliases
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
          reader #(clojure.lang.LineNumberingPushbackReader. (java.io.StringReader. text))
          head (try (with-open [r (reader)] (read opts r)) (catch Exception _ nil))
          ns-form (when (and (seq? head) (= 'ns (first head)) (symbol? (second head))) head)
          file-ns (when ns-form
                    (try
                      (let [n (create-ns (second ns-form))]
                        (binding [*ns* n]
                          ;; so that syntax-quote resolves core names as the file does
                          (when-not (get (ns-map n) 'ns) (refer-clojure))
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

(defn source-files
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

;; ---------------------------------------------------------------------------
;; Which forms define a function

(def ^:dynamic *def-macros*
  "Heads read as function definitions beyond the ones def-kind finds: symbols as the code writes them (my.macros/defn)
  or bare names (defhandler). The tools' --def-macros option sets it."
  #{})

(def ^:dynamic *not-defs*
  "Heads never read as function definitions, though def-kind would read them. The tools' --not-defs option sets it."
  #{})

(def ^:private not-function-defs
  "Names of def... forms that define something other than a function body."
  #{"def" "defonce" "defrecord" "deftype" "defprotocol" "defmulti" "definterface" "defstruct" "deftest" "defspec"})

(defn- named-as? [h heads] (or (contains? heads h) (contains? heads (symbol (name h)))))

(defn- params-on
  "MORE (the forms of a definition after its name) from its argument vector or first arity on, or nil. A docstring,
  an attribute map, a keyword and a symbol before it are skipped, and so is a schema after :- (which can be a vector)."
  [more]
  (loop [xs (seq more) n 0]
    (let [[x & r] xs]
      (cond (or (nil? xs) (> n 8)) nil
            (= :- x) (recur (next r) (inc n))
            (vector? x) xs
            (and (seq? x) (vector? (first x))) xs
            (or (string? x) (map? x) (keyword? x) (symbol? x)) (recur r (inc n))
            :else nil))))

(defn def-kind
  "How FORM defines function bodies, or nil. :defmethod for a head named defmethod, in any namespace
  (my.lib/defmethod). :defn for one named defn, defn- or defmacro in any namespace (schema/defn), for a head in
  *def-macros*, and for any other head named def... whose form has an argument vector followed by a body, or arities
  (a web framework's defhandler). Never for a head in *not-defs*, or for def, defrecord, defprotocol and the like."
  [form]
  (when (and (seq? form) (symbol? (first form)))
    (let [h (first form) n (name h)]
      (cond (named-as? h *not-defs*) nil
            (= n "defmethod") :defmethod
            (contains? #{"defn" "defn-" "defmacro"} n) :defn
            (named-as? h *def-macros*) :defn
            (and (str/starts-with? n "def") (not (contains? not-function-defs n))
                 (let [[p & body] (params-on (if (symbol? (second form)) (nnext form) (next form)))]
                   (or (and (vector? p) (seq body)) (and (seq? p) (vector? (first p))))))
            :defn))))

(defn def-name
  "The name of a definition that def-kind reads: its second form when that is a symbol; else, for a definition named
  by its first forms (a route: (defhandler :get \"/:id\" [id] ...)), those forms up to the first string, a :- or
  the argument vector, as one symbol."
  [form]
  (let [nm (second form)]
    (if (symbol? nm)
      nm
      (let [[ks more] (split-with #(or (keyword? %) (symbol? %)) (rest form))
            ks (take-while #(not= :- %) ks)
            route (first (filter string? (take 1 more)))]
        (symbol (str/join " " (map pr-str (concat ks (when route [route])))))))))

(defn- core-def? [h] (and (nil? (namespace h)) (contains? '#{defn defn- defmacro defmethod} h)))

(def ^:private method-hosts
  "Forms whose direct children are method implementations, (name [args] body...)."
  '#{defrecord deftype reify proxy extend-type extend-protocol specify specify!})

(defn method-bodies
  "Named bodies worth comparing: the bodies of each form that def-kind reads (defn, defn- and defmacro, each arity;
  defmethod; macros of the same shape), and method implementations inside defrecord, deftype, reify, proxy,
  extend-type, extend-protocol. :line is the line of the defining form, :via the head when it is not one of
  clojure.core's, and :nested is true for methods of a host inside another form, whose code that form's body holds
  too."
  [file form]
  (let [out (volatile! [])
        add (fn [line nm via nested params body]
              ;; an arity's own return schema, ([x] :- Schema body), is not part of its body
              (let [body (if (= :- (first body)) (nnext body) body)]
                (vswap! out conj (cond-> {:file (str file) :line line :name nm :params params
                                          :body (if (= 1 (count body)) (first body) (cons 'do body))}
                                   via (assoc :via via)
                                   nested (assoc :nested true)))))
        arities (fn [line nm via nested more]
                  (if (vector? (first more))
                    (add line nm via nested (first more) (rest more))
                    ;; several arities: each is a body of its own
                    (doseq [arity more :when (and (seq? arity) (vector? (first arity)))]
                      (add (or (:line (meta arity)) line) nm via nested (first arity) (rest arity)))))]
    (walk/prewalk
     (fn [x]
       (when (seq? x)
         (let [[h nm & more] x
               line (:line (meta x))
               via (when (and (symbol? h) (not (core-def? h))) (str h))]
           (case (def-kind x)
             :defn (if (symbol? nm)
                     (arities line nm via false (params-on more))
                     ;; a definition named by its first forms, such as a route: (defhandler :get "/:id" [id] ...)
                     (arities line (def-name x) via false (params-on (rest x))))
             :defmethod (arities line (symbol (str nm " " (pr-str (first more)))) via false (params-on (rest more)))
             (when (and (symbol? h) (method-hosts h))
               (doseq [m (rest x) :when (and (seq? m) (symbol? (first m)))]
                 (arities (or (:line (meta m)) line) (first m) nil (not (identical? x form)) (rest m)))))))
       x)
     form)
    @out))

(defn bodies
  "The bodies (method-bodies) of every .clj, .cljc and .cljs file under PATHS. Its metadata holds :unread, {head
  count} of the top-level forms named def... that were not read as functions (data definitions, or a defining macro
  that def-kind cannot see; see report-def-heads)."
  [paths]
  (let [unread (volatile! {})
        bs (vec (for [f (source-files paths)
                      form (read-forms f)
                      :let [_ (when (and (seq? form) (symbol? (first form)) (nil? (def-kind form))
                                         (str/starts-with? (name (first form)) "def")
                                         (not (contains? not-function-defs (name (first form)))))
                                (vswap! unread update (str (first form)) (fnil inc 0)))]
                      b (method-bodies f form)]
                  b))]
    (with-meta bs {:unread @unread})))

(defn report-def-heads
  "Prints to stderr which macros the bodies BS were read through, and which def... heads were not read as functions,
  with counts, so that a defining macro the reading missed (--def-macros) or a data definition read as a function
  (--not-defs) shows."
  [bs]
  (binding [*out* *err*]
    (let [via (frequencies (keep :via bs))
          unread (:unread (meta bs))
          top (fn [m] (str/join ", " (map (fn [[h c]] (str h " " c)) (take 12 (sort-by (comp - val) m)))))]
      (when (seq via) (println "read as functions through macros:" (top via)))
      (when (seq unread) (println "def... heads not read as functions:" (top unread)))
      (when (or (seq via) (seq unread))
        (println "  --def-macros a,b reads more heads as functions; --not-defs a,b stops reading some")))))

(declare parallelism-binding)

(defn common-options
  "ARGS without the options the tools share, and a map of the dynamic bindings they ask for: --def-macros a,b and
  --not-defs a,b (see def-kind), and --parallelism N (see parallelism-binding, which also sets the default)."
  [args]
  (loop [[a b & more :as xs] args out [] binds {} requested nil]
    (let [heads #(set (map symbol (remove str/blank? (str/split (or % "") #","))))]
      (cond (empty? xs) [out (merge binds (parallelism-binding requested))]
            (= a "--def-macros") (recur more out (assoc binds #'*def-macros* (heads b)) requested)
            (= a "--not-defs") (recur more out (assoc binds #'*not-defs* (heads b)) requested)
            (= a "--parallelism") (recur more out binds (Long/parseLong b))
            :else (recur (rest xs) (conj out a) binds requested)))))

;; ---------------------------------------------------------------------------
;; Parallelism

(defn- proc-stat-cpu
  "[busy total] jiffies of all cores from /proc/stat, or nil."
  []
  ;; read with java.nio: slurp asks the stream how much is available, which a /proc file can refuse
  (try (let [[_ & xs] (str/split (first (java.nio.file.Files/readAllLines (.toPath (io/file "/proc/stat")))) #"\s+")
             [user nice system idle iowait irq softirq steal] (map #(Long/parseLong %) (take 8 xs))
             total (+ user nice system idle iowait irq softirq steal)]
         [(- total idle iowait) total])
       (catch Exception _ nil)))

(defn- jvm-cpu-load
  "The system's CPU load from 0 to 1 by the JVM's platform bean (Linux and macOS), sampled twice 200 ms apart, or nil.
  Babashka has no such bean, so the form is only read and run on the JVM."
  []
  (when-not (System/getProperty "babashka.version")
    (try ((eval (read-string
                 "(fn [] (let [b (java.lang.management.ManagementFactory/getOperatingSystemMXBean)]
                           (when (instance? com.sun.management.OperatingSystemMXBean b)
                             (.getCpuLoad ^com.sun.management.OperatingSystemMXBean b)
                             (Thread/sleep 200)
                             (let [l (.getCpuLoad ^com.sun.management.OperatingSystemMXBean b)]
                               (when (<= 0.0 l 1.0) l)))))")))
         (catch Throwable _ nil))))

(defn- uptime-load
  "The one-minute load average that uptime prints (Linux and macOS), or nil."
  []
  (try (some->> (:out (sh/sh "uptime")) (re-find #"load averages?:\s*([0-9]+[.,][0-9]+)") second
                (#(Double/parseDouble (str/replace % "," "."))))
       (catch Exception _ nil)))

(defn free-cores
  "How many cores are free now, as a fraction of cores: the cores times the idle share of two reads of /proc/stat 200
  ms apart (Linux); else the cores times one less the JVM's system CPU load (macOS, or Linux without /proc); else the
  cores less uptime's load average; nil when none can be read."
  []
  (let [cores (.availableProcessors (Runtime/getRuntime))]
    (or (when-let [[b0 t0] (proc-stat-cpu)]
          (Thread/sleep 200)
          (let [[b1 t1] (proc-stat-cpu) dt (- t1 t0)]
            (when (pos? dt) (* cores (- 1.0 (/ (double (- b1 b0)) dt))))))
        (some->> (jvm-cpu-load) (- 1.0) (* cores))
        (some->> (uptime-load) (- cores) (max 0.0)))))

(def ^:dynamic *parallelism*
  "How many threads par-mapcat uses. The tools set it with --parallelism (see parallelism-binding)."
  1)

(defn parallelism-binding
  "{#'*parallelism* p} for a run: half the free cores (free-cores) by default, and REQUESTED when given, but never more
  than the free cores and never less than 1. Says on stderr what it chose and why."
  [requested]
  (let [free (free-cores)
        cap (if free (max 1 (long (Math/floor free))) 1)
        p (if requested (max 1 (min requested cap)) (max 1 (long (Math/floor (/ (or free 1) 2)))))]
    (binding [*out* *err*]
      (println (str "parallelism " p
                    (if free (format " (%.1f of %d cores free" free (.availableProcessors (Runtime/getRuntime)))
                        " (free cores unknown")
                    (cond (and requested (> requested cap)) (str "; --parallelism " requested " is capped at the free cores)")
                          requested ")"
                          :else (str "; the default is half the free cores; --parallelism sets it, up to " cap ")")))))
    {#'*parallelism* p}))

(defn par-mapcat
  "(mapcat F XS), its results in the order of XS, computed on *parallelism* threads. XS is split into small chunks,
  so that threads stay busy when items cost unequal time; F runs with the caller's dynamic bindings."
  [f xs]
  (let [p *parallelism* xs (vec xs)]
    (if (or (<= p 1) (< (count xs) 2))
      (doall (mapcat f xs))
      (let [ex (java.util.concurrent.Executors/newFixedThreadPool p)
            g (bound-fn [c] (doall (mapcat f c)))
            futs (mapv (fn [c] (.submit ex ^java.util.concurrent.Callable (fn [] (g c))))
                       (partition-all (max 1 (quot (count xs) (* 16 p))) xs))]
        (try (doall (mapcat #(.get ^java.util.concurrent.Future %) futs))
             (finally (.shutdown ex)))))))

;; ---------------------------------------------------------------------------
;; Anti-unification

(defn- size [x] (if (coll? x) (reduce + 1 (map size x)) 1))

(def ^:private wrappers
  "Heads of forms that guard or bind around a body; a copy wrapped in one is still a copy."
  '#{and or when when-not when-let when-some if if-not if-let if-some let do binding try})

(defn- hole? [x] (and (symbol? x) (str/starts-with? (name x) "?")))

(defn- same?
  "Equal as code: two regex literals with the same source are the same, though they are not =."
  [x y]
  (or (= x y)
      (and (instance? java.util.regex.Pattern x) (instance? java.util.regex.Pattern y) (= (str x) (str y)))))

(defn- shared-size
  "Nodes of pattern P that are not holes."
  [p]
  (if (coll? p) (reduce + 1 (map shared-size p)) (if (hole? p) 0 1)))

(def ^:dynamic *contexts*
  "When true (the default), any call may be a context around a copy, not only the guard and binding forms in
  wrappers, and a leaf may match a symbol argument of it: (log/with-context ctx (process x)) pairs with (process x).
  Only the forms in wrappers are left out of the size a copy is judged by; another context counts against it."
  true)

(defn- by-hole-number [h1 h2] (compare (Long/parseLong (subs (name h1) 1)) (Long/parseLong (subs (name h2) 1))))

(defn- renumber
  "PAT and HOLES ({[a b] ?n}) with the holes numbered ?1, ?2, ... in order of first appearance in PAT, one hole per
  distinct pair. Returns [pattern {?n [a b]}], the map sorted by number."
  [pat holes]
  (let [pair-of (into {} (map (fn [[pair h]] [h pair])) holes)
        new (volatile! {})                ; pair -> new hole
        rename (fn rename [x]
                 (cond (and (symbol? x) (pair-of x))
                       (let [pair (pair-of x)]
                         (or (@new pair)
                             (let [h (symbol (str "?" (inc (count @new))))] (vswap! new assoc pair h) h)))
                       (seq? x) (apply list (map rename x))
                       (vector? x) (mapv rename x)
                       :else x))
        p (rename pat)]
    [p (into (sorted-map-by by-hole-number) (map (fn [[pair h]] [h pair])) @new)]))

(defn lgg
  "Least general generalization of a and b. Returns [pattern holes wrapped removed], where holes maps each hole symbol
  to the pair [a-part b-part] it stands for. Where one side is a call and the other does not line up with it, at any
  depth, the other is also matched against each argument of the call, and the better match is kept: a copy with an
  extra guard is still a copy. Without *contexts*, only guard and binding forms (and, when, let, ...) are tried this
  way. wrapped lists those places as [:a-inside head] or [:b-inside head], and removed counts the nodes of each side
  that guard and binding forms left out, as [a b]. Holes are numbered in order of first appearance. With PLAIN?, no
  call is matched as a context or wrapper: every difference is a hole."
  ([a b] (lgg a b false))
  ([a b plain?]
   (let [holes (volatile! {})            ; [a b] -> ?n
         wrapped (volatile! [])
         hole (fn [x y]
                (or (get @holes [x y])
                    (let [h (symbol (str "?" (inc (count @holes))))]
                      (vswap! holes assoc [x y] h)
                      h)))
         removed (volatile! [0 0])       ; nodes of each side left out by matching inside a wrapper
         ;; X is a wrapper that the direct match cannot line up with Y: a different head, or the same head with a
         ;; different number of forms
         wrapper? (fn [x y] (and (seq? x) (or *contexts* (wrappers (first x)))
                                 (not (and (seq? y) (= (first x) (first y)) (= (count x) (count y))))))
         ;; ALLOW: whether wrappers may be tried here. An alternative is matched without further alternatives, so each
         ;; node is matched directly once and each alternative once: the work grows with size times depth, not
         ;; exponentially.
         go (fn go [x y allow]
              (let [direct (fn []
                             (cond
                               (same? x y) x
                               (and (seq? x) (seq? y) (= (count x) (count y))) (apply list (map #(go %1 %2 allow) x y))
                               (and (vector? x) (vector? y) (= (count x) (count y))) (mapv #(go %1 %2 allow) x y)
                               :else (hole x y)))
                    alts (when allow
                           (concat (when (wrapper? x y)
                                     (for [xi (rest x) :when (or (coll? xi) (and *contexts* (symbol? xi)))]
                                       [#(do (when (wrappers (first x))
                                               (vswap! removed update 0 + (- (size x) (size xi))))
                                             (go xi y false))
                                        [:a-inside (first x)]]))
                                   (when (wrapper? y x)
                                     (for [yi (rest y) :when (or (coll? yi) (and *contexts* (symbol? yi)))]
                                       [#(do (when (wrappers (first y))
                                               (vswap! removed update 1 + (- (size y) (size yi))))
                                             (go x yi false))
                                        [:b-inside (first y)]]))))]
                (if (empty? alts)
                  (direct)
                  (let [h0 @holes w0 @wrapped r0 @removed
                        score (fn [p] (- (shared-size p) (- (count @holes) (count h0))))
                        ;; each alternative from the same state, then undone
                        scored (doall (for [[t w] alts]
                                        (let [sc (score (t))]
                                          (vreset! holes h0) (vreset! wrapped w0) (vreset! removed r0)
                                          [sc t w])))
                        p (direct)
                        best (reduce (fn [b c] (if (> (first c) (first b)) c b)) [(score p)] scored)]
                    (if (= 1 (count best))
                      p
                      (let [[_ t w] best]
                        (vreset! holes h0) (vreset! wrapped (conj w0 w)) (vreset! removed r0)
                        (t)))))))
         [pat holes] (renumber (go a b (not plain?)) @holes)]
     [pat holes @wrapped @removed])))

(defn- operator-holes
  "Holes that appear in call position: the functions a HOF would take."
  [pat]
  (let [ops (volatile! #{})]
    (walk/postwalk (fn [x]
                     (when (and (seq? x) (symbol? (first x))
                                (str/starts-with? (name (first x)) "?"))
                       (vswap! ops conj (first x)))
                     x)
                   pat)
    @ops))

(defn- renames-only?
  "True when every hole pairs two symbols: likely just different local names."
  [holes]
  (every? (fn [[_ [x y]]] (and (symbol? x) (symbol? y))) holes))

(defn- bound-names
  "The symbols that body B (a map from bodies) can bind: every symbol in its parameters and in any vector in its body
  (binding vectors and destructuring), and the names that #(...) and syntax-quote generate. A vector of data counts
  too, so this can call a name local when it is not; exact? only needs the names that differ."
  [b]
  (let [out (volatile! #{})
        all (fn all [x] (cond (symbol? x) (vswap! out conj x)
                              (coll? x) (run! all x)))
        walk (fn walk [x] (cond (vector? x) (all x)
                                (coll? x) (run! walk x)
                                (and (symbol? x) (str/ends-with? (name x) "#")) (vswap! out conj x)))]
    (all (:params b))
    (walk (:body b))
    @out))

(defn- pairs-locals?
  "True when the bodies A and B have holes, neither copy is wrapped, and every hole pairs two locals: each side a name
  its own body binds, never in call position."
  [a b holes ops wrapped]
  (and (empty? wrapped)
       (seq holes)
       (let [la (bound-names a) lb (bound-names b)]
         (every? (fn [[h [x y]]] (and (la x) (lb y) (not (ops h)))) holes))))

(defn- one-to-one?
  "True when HOLES, each a pair of names, rename the names of pattern PAT one to one: no name is in two holes on the
  same side, and no name of a hole also stands in PAT itself, where both bodies have it. Names are compared, not
  scopes: where one body binds one name in two scopes and the other body binds two names there, the renaming is not
  one to one."
  [pat holes]
  (let [xs (map first (vals holes)) ys (map second (vals holes))
        renamed (into (set xs) ys)]
    (and (apply distinct? xs) (apply distinct? ys)
         (not-any? renamed (tree-seq coll? seq pat)))))

(defn candidate
  "The pair A, B anti-unified: the pattern, its holes, how much they share, :exact? when they are one copy up to a
  one-to-one renaming of locals (no hole, or pairs-locals? and one-to-one?, and neither copy wrapped), and :wrapped
  when one copy matched inside a context (a guard, a binding, or with *contexts* any call) of the other."
  [a b]
  (let [[pat holes wrapped [ra rb]] (lgg (:body a) (:body b))
        n-holes (count holes)
        hole-size (reduce + (map (fn [[_ [x y]]] (max (size x) (size y))) holes))
        ;; the guard a copy is wrapped in does not count against it
        total (max (- (size (:body a)) ra) (- (size (:body b)) rb))
        shared (- (size pat) n-holes)
        ops (operator-holes pat)
        locals? (pairs-locals? a b holes ops wrapped)
        exact? (and (empty? wrapped) (or (empty? holes) (and locals? (one-to-one? pat holes))))]
    {:a (select-keys a [:file :name :path :line ::body]) :b (select-keys b [:file :name :path :line ::body])
     :pattern pat :holes holes
     :operator-holes ops
     :exact? (boolean exact?)
     :shared-nodes shared
     :similarity (double (/ shared total))
     :hole-weight hole-size
     ;; a copy inside a context that is not a guard or binding form differs by that context, which no hole shows; and
     ;; locals that are not renamed one to one are a difference, not a rename
     :renames-only? (and (renames-only? holes) (every? (comp wrappers second) wrapped) (or (not locals?) exact?))
     :wrapped (not-empty wrapped)}))

(def ^:private core-names (set (keys (ns-publics 'clojure.core))))

(defn- label
  "What node X is, with local names blanked: a call's head, the kind of collection, or the leaf itself. A name that
  is not namespaced, not in clojure.core and not a special form is taken as local."
  [x]
  (let [leaf (fn [x]
               (cond (symbol? x) (if (or (namespace x) (str/includes? (name x) ".") (special-symbol? x)
                                         (core-names x))
                                   x '_)
                     (or (keyword? x) (boolean? x)) x
                     (string? x) :str
                     (number? x) :num
                     (nil? x) :nil
                     :else :lit))]
    (cond (seq? x) (if (symbol? (first x)) (leaf (first x)) :call)
          (vector? x) :vec
          (map? x) :map
          (set? x) :set
          :else (leaf x))))

(defn shapes
  "The small shapes of X, as a set: each parent with a child's position and label, once as is, once with the parent
  blanked (a different function in that place) and once with the child blanked (a hole there). The nth copy of a
  shape is [shape n], so the set counts repeats."
  [x]
  (let [out (transient [])
        walk (fn walk [x]
               (let [p (label x)
                     cs (cond (seq? x) (rest x) (map? x) (mapcat identity x) (coll? x) (seq x))]
                 (doseq [[i c] (map-indexed vector cs)
                         :let [i (min i 4) cl (label c)]]
                   (conj! out [p i cl])
                   (conj! out [:* i cl])
                   (conj! out [p i :*])
                   (when (coll? c) (walk c)))))]
    (walk x)
    (set (mapcat (fn [[k n]] (map #(vector k %) (range n))) (frequencies (persistent! out))))))

(defn- overlap
  "Elements shared by two sorted int arrays."
  ^long [^ints x ^ints y]
  (loop [i 0 j 0 n 0]
    (if (or (= i (alength x)) (= j (alength y)))
      n
      (let [a (aget x i) b (aget y j)]
        (cond (= a b) (recur (inc i) (inc j) (inc n))
              (< a b) (recur (inc i) j n)
              :else (recur i (inc j) n))))))

(def defaults
  "The thresholds a pair passes to be reported. A pair can share at most the smaller body's nodes, so bodies smaller
  than :min-shared are skipped, and so are pairs whose sizes differ by more than :min-similarity allows, with room
  for a wrapper as large as the copy inside it. Only pairs that share at least :min-overlap of the smaller body's
  shapes are anti-unified. Without :wrapped-window?, pairs whose sizes differ by more than :min-similarity allows
  without a wrapper are skipped too. A member joins a group (see group) only if the group's pattern keeps at least
  :keep of its shared nodes."
  {:min-shared 10 :min-similarity 0.6 :max-holes 6 :min-overlap 0.5 :wrapped-window? true :keep 0.8})

(defn- in-window?
  "True when bodies of sizes SA and SB can pass MIN-SIMILARITY: similarity <= smaller/larger without wrappers, and with
  WRAPPED? a wrapped copy may be up to twice that."
  [min-similarity wrapped? sa sb]
  (<= (max sa sb) (* (if wrapped? 2 1) (/ (min sa sb) min-similarity))))

(defn- passes? [{:keys [min-shared min-similarity max-holes]} c]
  (and (>= (:shared-nodes c) min-shared)
       (>= (:similarity c) min-similarity)
       (<= (count (:holes c)) max-holes)))

(defn reported
  "The candidate that candidates reports for the pair of bodies A and B, or nil: the same thresholds (OPTS over
  defaults), applied to one pair. A caller with pairs of its own, such as footprint, pays one anti-unification per
  pair instead of a run over the whole codebase. SHAPES-OF, when given, maps a body to its set of shapes (memoize it
  for bodies that are in many pairs). Give A before B in the order of the bodies, as candidates sees them."
  ([a b opts] (reported a b opts nil))
  ([a b opts shapes-of]
   (let [{:keys [min-shared min-similarity min-overlap] :as opts} (merge defaults opts)
         shapes-of (or shapes-of (comp shapes :body))
         sa (size (:body a)) sb (size (:body b))]
     (when (and (>= (min sa sb) min-shared)
                (in-window? min-similarity (:wrapped-window? opts) sa sb))
       (let [xa (shapes-of a) xb (shapes-of b)
             shared (count (filter xb xa))]
         (when (>= shared (* min-overlap (min (count xa) (count xb))))
           ;; candidates anti-unifies from the side with fewer shapes, the earlier body on a tie, and lgg is not
           ;; quite symmetric
           (let [c (if (< (count xb) (count xa)) (candidate b a) (candidate a b))]
             (when (passes? opts c) c))))))))

(defn candidates
  "Ranked pairs of bodies sharing a large skeleton, under the thresholds in defaults (OPTS overrides them). Exact
  duplicates (zero holes) are included; they are the easiest wins.

  Only pairs that share at least :min-overlap of the smaller body's shapes are anti-unified. They are found through an
  index from each shape to the bodies that have it: a pair that shares that much must share one of the smaller body's
  rarest |A| - ceil(MIN-OVERLAP |A|) + 1 shapes, so only those are looked up. On about 4,200 bodies of real code the
  pairs this skips never passed the other thresholds. SKIP? is true of pairs not to compare (by default two arities
  of one definition). PROGRESS, when given, is called with the number of bodies done."
  ([bodies opts] (candidates bodies opts nil))
  ([bodies opts progress]
   (let [{:keys [min-shared min-similarity min-overlap skip? wrapped-window?] :as opts}
         (merge defaults {:skip? (fn [a b] (= [(:file a) (:name a)] [(:file b) (:name b)]))} opts)
         sized (->> bodies
                    (map #(assoc % ::size (size (:body %))))
                    (filter #(>= (::size %) min-shared))
                    vec)
         n (count sized)
         shape-sets (mapv #(shapes (:body %)) sized)
         ;; rarest shapes first, so that the shapes looked up have the fewest bodies
         rank (let [df (frequencies (mapcat identity shape-sets))]
                (into {} (map-indexed (fn [i [k _]] [k i])) (sort-by val df)))
         arrays (mapv #(int-array (sort (map rank %))) shape-sets)
         index (persistent! (reduce (fn [m i] (reduce (fn [m r] (assoc! m r (conj (get m r []) i))) m (arrays i)))
                                    (transient {}) (range n)))
         ;; each pair is looked up from its smaller side
         larger? (fn [i j] (let [ci (alength ^ints (arrays i)) cj (alength ^ints (arrays j))]
                             (or (> cj ci) (and (= cj ci) (> j i)))))]
     (->> (range n)
          (par-mapcat (fn [i]
                    (let [a (sized i)
                          ^ints xa (arrays i)
                          na (alength xa)
                          prefix (min na (inc (- na (long (Math/ceil (* min-overlap na))))))]
                      (when (and progress (zero? (mod i 200))) (progress i n))
                      (doall
                       (for [j (into #{} (comp (mapcat #(index (aget xa %))) (filter #(larger? i %))) (range prefix))
                             :let [b (sized j)]
                             :when (and (in-window? min-similarity wrapped-window? (::size a) (::size b))
                                        (not (skip? a b))
                                        (>= (overlap xa (arrays j)) (* min-overlap na)))
                             :let [c (candidate a b)]
                             :when (passes? opts c)]
                         c)))))
          (sort-by (juxt (comp - :shared-nodes) (comp count :holes)))
          vec))))

(defn- where
  "Where unit U is: its file (and line, for a subtree), its definition, and for a subtree its path in the body."
  [{:keys [file line name path]}]
  (str file (when line (str ":" line)) " " name (when (seq path) (str " " path))))

(defn- report-holes [holes operator-holes]
  (doseq [[h parts] holes]
    (println (format "    %s = %s%s" h (str/join " | " (map pr-str parts))
                     (if (operator-holes h) "   <- pass as a function" "")))))

(defn- report-pair
  "One pair, headed by PREFIX, with the lines NOTES after its holes."
  [{:keys [a b pattern holes operator-holes shared-nodes similarity renames-only? wrapped]} prefix notes]
  (println (format "%s%s  ~  %s   shared=%d similarity=%.2f%s%s"
                   prefix (where a) (where b) shared-nodes similarity
                   (if renames-only? "  [renames only: likely exact duplicate]" "")
                   (if wrapped (str "  [one copy is wrapped: " (pr-str wrapped) "]") "")))
  (println "  pattern:" (pr-str pattern))
  (report-holes holes operator-holes)
  (doseq [n notes] (println "  " n))
  (println))

(defn report [cs]
  (doseq [c cs] (report-pair c "" nil)))

(defn- body-key [u] [(:file u) (:line u) (:name u) (:path u)])

(defn copies
  "The exact pairs of CS (see candidate) joined into sets of copies: definitions connected through exact pairs.
  [{:members [...] :pairs [...]}], the largest bodies first."
  [cs]
  (let [exact (filter :exact? cs)
        parent (volatile! {})
        root (fn [x] (loop [x x] (let [p (get @parent x x)] (if (= p x) x (recur p)))))]
    (doseq [c exact
            :let [ra (root (body-key (:a c))) rb (root (body-key (:b c)))]
            :when (not= ra rb)]
      (vswap! parent assoc ra rb))
    (->> (vals (group-by #(root (body-key (:a %))) exact))
         (map (fn [ps] {:pairs ps
                        :members (sort-by (juxt :file :line)
                                          (vals (into {} (map (juxt body-key identity)) (mapcat (juxt :a :b) ps))))}))
         (sort-by (fn [{:keys [pairs members]}] [(- (reduce max (map :shared-nodes pairs))) (- (count members))])))))

(defn report-copies
  "Each set of exact copies once: its members and one pattern. Sets between the same files, when there are three or
  more, are one entry with a line per set and no patterns: a file copied whole (a vendored library, a copied
  namespace) is one finding, not one per definition. Returns the number of entries."
  [sets]
  (let [files (fn [s] (vec (sort (distinct (map :file (:members s))))))
        entries (->> (group-by files sets)
                     (mapcat (fn [[fs ss]] (if (>= (count ss) 3) [[fs ss]] (map (fn [s] [nil [s]]) ss))))
                     (sort-by (fn [[_ ss]] (- (reduce max (mapcat #(map :shared-nodes (:pairs %)) ss))))))]
    (doseq [[fs ss] entries]
      (if fs
        (do (println (format "== %d sets of exact copies between the same %d files:" (count ss) (count fs)))
            (doseq [f fs] (println "  " f))
            (doseq [{:keys [members pairs]} ss]
              (println (format "     %s  lines %s, %d nodes" (str/join ", " (distinct (map :name members)))
                               (str/join ", " (map :line members)) (reduce max (map :shared-nodes pairs))))))
        (let [{:keys [members pairs]} (first ss)
              {:keys [pattern holes shared-nodes]} (apply max-key :shared-nodes pairs)]
          (println (format "== %d copies, %d nodes%s" (count members) shared-nodes
                           (if (seq holes) ", up to the names of locals" "")))
          (doseq [u members] (println "  " (where u)))
          (println "  pattern:" (pr-str pattern))))
      (println))
    (count entries)))

;; ---------------------------------------------------------------------------
;; Subtrees

(def ^:private template-heads
  "Heads of the calls that syntax-quote expands into, under either reader."
  '#{clojure.core/seq clojure.core/concat clojure.core/list clojure.core/sequence clojure.core/vec clojure.core/apply})

(defn- template? [x] (and (seq? x) (template-heads (first x))))

(defn subtrees
  "Every collection of at least MIN nodes inside BODIES, as a unit of its own: the body's map with :body the
  subtree, :path its place in the body (indexes into each form, a map read as its keys and values in turn), :line the
  line of it or of the nearest form above it, and ::body the body's number. A form inside two bodies (a method inside
  a defn) is kept once, from the outer body. Syntax-quote expands into nested calls of seq, concat and list, so a
  template is one unit: a call of those inside another is not a unit, though the code unquoted in it is."
  [bodies min]
  (let [seen (java.util.IdentityHashMap.)
        ;; a method of a host inside another form is in that form's body already
        bs (sort-by #(- (size (:body %))) (remove :nested bodies))
        walk (fn walk [path line in-template x]
               (when (and (coll? x) (>= (size x) min))
                 (let [line (or (:line (meta x)) line)
                       t (template? x)
                       below (mapcat (fn [i c] (walk (conj path i) line t c))
                                     (range) (if (map? x) (mapcat identity x) (seq x)))]
                   (if (and t in-template) below (cons [path line x] below)))))]
    (vec (for [[i b] (map-indexed vector bs)
               [path line node] (walk [] (:line b) false (:body b))
               :when (not (.containsKey seen node))]
           (do (.put seen node true)
               (assoc b :body node :path path :line line ::body i))))))

(defn- unit-key [u] [(::body u) (:path u)])

(defn- nested?
  "True when one unit is inside the other (or they are the same)."
  [a b]
  (and (= (::body a) (::body b))
       (let [[p q] (sort-by count [(:path a) (:path b)])]
         (= p (subvec q 0 (count p))))))

(defn maximal
  "CS without the pairs that another pair in CS encloses: each side inside, or equal to, a side of the other pair."
  [cs]
  (let [ks (set (map (fn [c] (hash-set (unit-key (:a c)) (unit-key (:b c)))) cs))
        ;; the unit itself first, then each form above it in its body
        ups (fn [[b p]] (map (fn [n] [b (subvec p 0 n)]) (range (count p) -1 -1)))]
    (vec (remove (fn [c]
                   (let [self (hash-set (unit-key (:a c)) (unit-key (:b c)))]
                     (some (fn [s] (and (not= s self) (ks s)))
                           (for [x (ups (unit-key (:a c))) y (ups (unit-key (:b c)))] (hash-set x y)))))
                 cs))))

(defn subtree-candidates
  "Candidates among the subtrees of BODIES of at least MIN nodes (default 15): pairs found as candidates finds them,
  except that a unit is never paired with a unit inside it, and that only maximal pairs are kept. Returns the units
  and the pairs, as [units pairs]."
  ([bodies opts] (subtree-candidates bodies opts nil))
  ([bodies {:keys [min] :or {min 15} :as opts} progress]
   (let [us (subtrees bodies min)]
     (when progress (progress 0 (count us)))
     ;; the copy inside a wrapper is a unit of its own when it has MIN nodes, and is paired directly: a window for
     ;; wrapped copies would anti-unify, and mostly reject, pairs of a unit and a much larger one
     [us (maximal (candidates us (merge {:min-shared min :skip? nested? :wrapped-window? false} (dissoc opts :min))
                              progress))])))

;; ---------------------------------------------------------------------------
;; Groups

(defn- fill
  "Part P of a group's pattern with each hole replaced by member I's part (HOLES: {?n [part per member]})."
  [p holes i]
  (cond (and (hole? p) (holes p)) (nth (holes p) i)
        (seq? p) (apply list (map #(fill % holes i) p))
        (vector? p) (mapv #(fill % holes i) p)
        :else p))

(defn- add-member
  "Group G ({:pattern p :holes {?n [part per member]} :n members}) with the form X as one more member. The pattern is
  the plain lgg of G's pattern and X, so every difference is a hole: a context has no place in a group's pattern, and
  matching inside one would hide the difference."
  [{:keys [pattern holes n]} x]
  (let [[pat hs] (lgg pattern x true)]
    {:pattern pat
     :n (inc n)
     :holes (into (sorted-map-by by-hole-number)
                  (map (fn [[h [p y]]] [h (conj (mapv #(fill p holes %) (range n)) y)]))
                  hs)}))

(defn group
  "The pairs CS (as candidates returns them, exact pairs included) joined into groups, with one pattern for each.
  Exact pairs first join their units into sets of copies; a set is one member. The best pair of free members seeds a
  group when the plain lgg of their forms passes :min-shared and :max-holes (OPTS over defaults). The group then
  takes, of the free members paired with one of its own, the one whose addition keeps the most shared nodes, while
  the pattern keeps at least :keep of its shared nodes and passes :max-holes. A member is in at most one group, so
  one pair cannot chain two groups into one. FORM-OF maps a unit of CS to its form.

  Returns {:groups [...] :pairs [...]}. A group is {:id n :members [[unit ...] ...] :pattern p :holes {?n [part per
  member]} :operator-holes #{...} :shared-nodes n}, each member a set of copies. :pairs holds the best pair between
  each two members that are not in one group, which no group reports, with :a-member and :b-member (the key of each
  side's member), :a-group and :b-group (the :id of the group its side is in) and :a-copies and :b-copies (the other
  exact copies of its side), where there are any."
  [cs form-of opts]
  (let [{:keys [min-shared max-holes keep]} (merge defaults opts)
        parent (volatile! {})
        root (fn [x] (loop [x x] (let [p (get @parent x x)] (if (= p x) x (recur p)))))
        _ (doseq [c cs
                  :when (:exact? c)
                  :let [ra (root (body-key (:a c))) rb (root (body-key (:b c)))]
                  :when (not= ra rb)]
            (vswap! parent assoc ra rb))
        unit (into {} (map (juxt body-key identity)) (mapcat (juxt :a :b) cs))
        copies-of (group-by root (keys unit))
        member (comp root body-key)
        form (comp form-of unit)
        between (->> cs
                     (remove #(= (member (:a %)) (member (:b %))))
                     (group-by #(hash-set (member (:a %)) (member (:b %))))
                     vals
                     (map #(first (sort-by (juxt (comp - :shared-nodes) (comp count :holes)) %)))
                     (sort-by (juxt (comp - :shared-nodes) (comp count :holes) (comp body-key :a) (comp body-key :b))))
        nbrs (reduce (fn [m c] (let [a (member (:a c)) b (member (:b c))]
                                 (-> m (update a (fnil conj #{}) b) (update b (fnil conj #{}) a))))
                     {} between)
        fits? (fn [g] (and (>= (shared-size (:pattern g)) min-shared) (<= (count (:holes g)) max-holes)))
        taken (volatile! {})            ; member -> group number
        groups (volatile! [])]
    (doseq [c between
            :let [a (member (:a c)) b (member (:b c))]
            :when (not (or (@taken a) (@taken b)))
            :let [g (add-member {:pattern (form a) :holes {} :n 1} (form b))]
            :when (fits? g)]
      (let [n (count @groups)]
        (vswap! taken assoc a n b n)
        (loop [g g ms [a b]]
          (let [base (shared-size (:pattern g))
                best (->> (sort (distinct (mapcat nbrs ms)))
                          (remove @taken)
                          (map (fn [m] [m (add-member g (form m))]))
                          (filter (fn [[_ g']] (and (fits? g') (>= (shared-size (:pattern g')) (* keep base)))))
                          (reduce (fn [b x] (if (or (nil? b) (> (shared-size (:pattern (second x)))
                                                                (shared-size (:pattern (second b)))))
                                              x b))
                                  nil))]
            (if-let [[m g'] best]
              (do (vswap! taken assoc m n) (recur g' (conj ms m)))
              (vswap! groups conj
                      {:id n
                       :members (mapv (fn [m] (vec (sort-by (juxt :file :line) (map unit (copies-of m))))) ms)
                       :pattern (:pattern g)
                       :holes (:holes g)
                       :operator-holes (operator-holes (:pattern g))
                       :shared-nodes (shared-size (:pattern g))}))))))
    {:groups @groups
     :pairs (for [c between
                  :let [a (member (:a c)) b (member (:b c))
                        others (fn [m u] (not-empty (vec (sort-by (juxt :file :line)
                                                                  (map unit (remove #{(body-key u)} (copies-of m)))))))]
                  :when (not (and (@taken a) (= (@taken a) (@taken b))))]
              (cond-> (assoc c :a-member a :b-member b)
                (@taken a) (assoc :a-group (@taken a))
                (@taken b) (assoc :b-group (@taken b))
                (others a (:a c)) (assoc :a-copies (others a (:a c)))
                (others b (:b c)) (assoc :b-copies (others b (:b c)))))}))

(defn report-grouped
  "The groups and pairs that group returns, ranked together by the nodes an extraction would remove: shared nodes
  times one less than the members (a pair is a group of two). Each entry is numbered. A group lists the entries
  related to it: the pairs from one of its members, and the groups at their other ends. A pair names the group each
  side is in and the side's other exact copies. Where following those links reaches more entries, the entry lists its
  family: every entry reachable from it, once. Returns [groups pairs] counted."
  [{:keys [groups pairs]}]
  (let [score (fn [[kind x]] (* (:shared-nodes x) (if (= kind :group) (dec (count (:members x))) 1)))
        entries (map-indexed (fn [i e] (conj e (inc i)))
                             (sort-by (juxt (comp - score) (comp count :holes second))
                                      (concat (map #(vector :group %) groups) (map #(vector :pair %) pairs))))
        number (into {} (for [[kind x n] entries :when (= kind :group)] [(:id x) n]))
        related (reduce (fn [m [kind x n]]
                          (if (= kind :pair)
                            (let [ga (:a-group x) gb (:b-group x)]
                              (cond-> m
                                ga (update ga (fnil into (sorted-set)) (remove nil? [n (some-> gb number)]))
                                gb (update gb (fnil into (sorted-set)) (remove nil? [n (some-> ga number)]))))
                            m))
                        {} entries)
        copies (fn [side us] (str side " has exact copies: " (str/join ", " (map where us))))
        ;; families: entries joined through pairs, the groups at their ends, and the members pairs share
        parent (volatile! {})
        root (fn [x] (loop [x x] (let [p (get @parent x x)] (if (= p x) x (recur p)))))
        join! (fn [x y] (let [a (root x) b (root y)] (when (not= a b) (vswap! parent assoc a b))))
        first-pair (volatile! {})                 ; member -> the first pair entry that has it
        _ (doseq [[kind x n] entries :when (= kind :pair)]
            (doseq [g (keep #(some-> % number) [(:a-group x) (:b-group x)])] (join! n g))
            (doseq [m [(:a-member x) (:b-member x)] :when m]
              (if-let [p (@first-pair m)] (join! n p) (vswap! first-pair assoc m n))))
        family (group-by root (map #(nth % 2) entries))
        family-line (fn [n direct]
                      (let [f (sort (family (root n)))]
                        (when (> (count f) (inc (count direct)))
                          (str "family (" (count f) " entries): " (str/join ", " (map #(str "#" %) f))))))]
    (doseq [[kind x n] entries]
      (if (= kind :pair)
        (report-pair x (format "#%d  " n)
                     (concat (for [[side g] [["left" (:a-group x)] ["right" (:b-group x)]] :when g]
                               (str side " side is in group #" (number g)))
                             (for [[side us] [["left" (:a-copies x)] ["right" (:b-copies x)]] :when us]
                               (copies side us))
                             (keep identity [(family-line n (distinct (keep identity [(:a-group x) (:b-group x)])))])))
        (let [{:keys [id members pattern holes operator-holes shared-nodes]} x]
          (println (format "== #%d group of %d, shared=%d holes=%d" n (count members) shared-nodes (count holes)))
          (doseq [m members] (println "  " (str/join "  =  " (map where m))))
          (println "  pattern:" (pr-str pattern))
          (report-holes holes operator-holes)
          (when-let [r (seq (related id))]
            (println "   related:" (str/join ", " (map #(str "#" %) r))))
          (when-let [f (family-line n (related id))]
            (println "  " f))
          (println))))
    [(count groups) (count pairs)]))

(defn -main
  "Options: --no-contexts turns *contexts* off; --subtrees compares every subtree of 15 nodes or more, not only whole
  bodies, and keeps only maximal pairs; --def-macros a,b and --not-defs a,b add or remove heads read as function
  definitions (see def-kind)."
  [& args]
  (let [[args def-binds] (common-options args)
        {flags true paths false} (group-by #(str/starts-with? % "--") args)
        flags (set flags)]
    (when-let [unknown (seq (remove #{"--no-contexts" "--subtrees"} flags))]
      (binding [*out* *err*] (println "unknown options:" (str/join " " unknown)))
      (System/exit 2))
    (with-bindings (assoc def-binds #'*contexts* (not (flags "--no-contexts")))
      (let [bs (bodies (or (seq paths) ["src"]))
            _ (report-def-heads bs)
            progress (fn [i n] (binding [*out* *err*] (println (format "  %d of %d %s" i n (if (flags "--subtrees") "subtrees" "bodies")))))
            _ (binding [*out* *err*] (println "comparing" (count bs) "bodies"))
            [units cs opts] (if (flags "--subtrees")
                              (conj (subtree-candidates bs {} progress) {:min-shared 15})
                              [bs (candidates bs {} progress) {}])
            sets (copies cs)
            form-of (comp (into {} (map (juxt body-key :body)) units) body-key)]
        ;; exact copies first, whatever their size: they are the cheapest extractions and the easiest to miss below a
        ;; cut of the ranked list
        (println "EXACT COPIES (the same code up to the names of locals), largest first:")
        (println)
        (let [n (report-copies sets)]
          (println "GROUPS AND PAIRS, ranked by shared nodes times one less than the members:")
          (println)
          (let [[ng np] (report-grouped (group cs form-of opts))]
            (println (count sets) "sets of exact copies in" n "entries," ng "groups," np "pairs")))))
    (shutdown-agents)))
