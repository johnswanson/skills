(ns contract.entity
  "The entity check: which code outside an entity's owner reads or writes the entity's keys.

  An entity is a kind of value that one set of namespaces (the owner) makes and defines, such as an order. Its
  declaration is a Clojure file whose last form is a map (references/entities.md has the format):

    {:entity     :shop/order
     :owner      #{shop.order shop.pricing}      ; namespaces that define the representation
     :edges      #{shop.persist}                 ; may read the keys: saving, the owner's tests
     :helpers    #{shop.util}                    ; read keys on behalf of their caller
     :sources    #{shop.order-cache/lookup}      ; functions outside the owner that return values of the entity
     :utilities  #{shop.order/round-cents}       ; owner functions whose results are not the entity
     :indexes    #{:lines-by-no}                 ; keys whose value maps ids to values
     :operations [backordered-lines line-at total]  ; what callers use instead of the keys
     :open-keys  {:id \"invoices refer to an order by id\"}  ; keys callers may read, each with a reason
     :values     <generator of values>
     :invariants {:name (fn [value] boolean)}}

  How the check sees a read. For the length of an oracle replay, every public function of the owner and every
  source is redefined: called from outside the owner, it unwraps its arguments, calls the original, and wraps a map
  it returns in a tracked map. It returns an argument that comes back unchanged (the same object) as it was passed,
  and the result of a utility untracked, except for elements of a tracked argument that come back in it: those stay
  tracked. A function compiled with primitive hints keeps its primitive interfaces, so
  call sites compiled against it still work. A tracked map behaves as the plain map, with the same hash and equality
  for Java and Clojure, and records each read and write made on it from outside the owner: the key, the calling
  function (the first stack frame outside clojure.*, this tool and the helper namespaces) and the count. Maps and
  collections of maps read from a tracked map are tracked too, lazily for a lazy sequence. Reads made by an equality
  or hash comparison, or by printing, are not counted.

  A key that is not a keyword or a symbol (a number, a vector, a string) is a lookup in an index, such as a map from
  ids to lines, and so is any key of a map found under a key in :indexes (ids that are keywords): it counts as the key
  <lookup>, once per definition, whatever the id. A value found by a lookup is labelled with the index's label in
  brackets, such as [:lines]. A read with a literal key, (:kind room), sees one key at its call site; a read whose key
  is computed at run time, (get rooms id), sees many. So a map that one call site outside the owner (a frame's class
  and bytecode index: two reads on one line are two sites) read with 3 or more distinct keyword keys gets a note: its
  keys are likely ids, and its key may be an index to declare.

  Inside the owner, code runs on plain maps and its reads never count. Code is inside the owner when a frame of an
  owner namespace is on its thread's stack: the first frame, or any frame below it while a call into the owner is
  open. So a task that the owner runs on a worker thread is inside the owner, with no dynamic binding needed.

  A read is counted once per namespace, top-level definition and key, so an unrelated edit that moves a line changes
  nothing. Reads from an edge namespace, from oracle.spec, and of an open key are reported apart and never counted.

  A static pass then lists each read of one of the entity's keys outside the owner that the run did not count. A read
  is near when its namespace requires an owner namespace directly, or when the run saw that namespace use the entity;
  any other read is far: most are reads of other maps with the same key names, and the report sums them by namespace.
  In a
  definition that never ran, or in a function literal passed to one of the owner's functions (the owner calls it
  with plain values), it is \"not exercised\". In a definition that ran, it is \"ran, no tracked value seen\": the value
  may have bypassed the wrapping (a cache, a file read back), or the map is not one of the entity's. Neither list
  counts, and the check never fails on them.

  The tracked run is also an oracle replay. When it diverges, the tool reports that and counts nothing; oracle.sh
  then replays without tracking, which tells a broken move (the plain replay fails too) from tracking that changed
  behavior (it passes). An exception thrown by this tool's own code, or one that names a class of this tool, is a
  fault of the tool: it prints ENTITY-CHECK-FAILED and exits 4, and the static rows are written all the same.

  Limits: plain maps only (a record or a sorted map that the owner returns is noted and not tracked);
  the owner's multimethods, protocol functions and non-function vars are not redefined; a lazy sequence of the
  caller's is attributed to the code that realizes it.

  Run by oracle.sh replay when the run has entities (refactor entity):

    clojure -M -i recording.clj -i entity.clj -i oracle/spec.clj -m contract.entity \\
      replay oracle.spec oracle/recording.edn N|all|fixed REPORT-DIR DECLARATION..."
  (:require [clojure.java.io :as io]
            [clojure.string :as str]
            [contract.recording :as rec]))

;; --- what the run records ------------------------------------------------------------------------------------------

(def ^:dynamic *inside*
  "The entities whose owner code runs on this thread now, as the wrappers know it: a fast path only. Whether code runs
  inside the owner is decided by the stack (inside-owner?), so a thread that does not get this binding still runs
  plain."
  #{})

(defonce ^:private run-state (atom nil))

(defonce ^:private ^java.util.concurrent.atomic.AtomicLong owner-calls
  ;; Calls into an owner from outside that have not returned yet, on any thread. While there are none, no owner frame
  ;; can be on a stack below the first frame, and the stack walks stop early.
  (java.util.concurrent.atomic.AtomicLong.))

(declare munged)

(defn- fresh-state [decls]
  {:decls (into {} (map (fn [d] [(:entity d) (assoc d :owner-prefixes (mapv munged (:owner d))
                                                      :helper-prefixes (mapv munged (:helpers d)))]))
                decls)
   :uses {}           ; [entity ns unit key] -> {:category :calls :line :on :kinds}
   :keys {}           ; entity -> keys seen on its values
   :notes #{}
   :ran #{}           ; [ns unit] of definitions that ran
   :site-keys {}      ; [entity label] -> {[ns unit line] distinct keyword keys read there}, for the index note
   :index {}})        ; ns -> sorted [[start-line unit] ...], to name the definition a stack frame is in

(definterface ITracked
  (inner [])
  (entityId [])
  (label []))

(declare wrap unwrap record!)

(def ^:private skip-prefixes ["clojure." "java." "javax." "jdk." "sun." "contract.entity" "contract.recording"])

(defn- munged [ns-sym] (str (clojure.lang.Compiler/munge (str ns-sym)) "$"))

(def ^:private ignored-frames
  "Frames under which a read is not a use: equality, hashing and printing."
  #{["clojure.lang.APersistentMap" "equiv"] ["clojure.lang.APersistentMap" "equals"]
    ["clojure.lang.APersistentMap" "mapEquals"] ["clojure.lang.APersistentMap" "mapEquiv"]
    ["clojure.lang.APersistentMap" "hashCode"] ["clojure.lang.APersistentMap" "hasheq"]
    ["clojure.lang.Util" "equiv"] ["clojure.lang.Util" "equals"] ["clojure.lang.Util" "pcequiv"]
    ["clojure.lang.Util" "hasheq"] ["clojure.lang.Util" "hash"]
    ["java.util.AbstractMap" "equals"] ["java.util.AbstractMap" "hashCode"]})

(def ^:private walker (java.lang.StackWalker/getInstance))

(defn- prefixed? [^String cn prefixes] (boolean (some #(str/starts-with? cn %) prefixes)))

(defn- caller
  "The first stack frame outside clojure.*, this tool and the helper namespaces, as [class-name file line bytecode-index]; ::ignore
  when the read happens inside an equality, hash or print; ::inside when a frame of an owner namespace is anywhere on
  the stack (looked for below the first frame only while an owner call is open); nil when there is no such frame."
  [helper-prefixes owner-prefixes]
  (.walk ^java.lang.StackWalker walker
         (reify java.util.function.Function
           (apply [_ s]
             (let [it (.iterator ^java.util.stream.Stream s)]
               (loop [first-frame nil]
                 (if-not (.hasNext it)
                   first-frame
                   (let [^java.lang.StackWalker$StackFrame f (.next it)
                         cn (.getClassName f)]
                     (cond
                       (prefixed? cn owner-prefixes) ::inside
                       first-frame (if (pos? (.get owner-calls)) (recur first-frame) first-frame)
                       (contains? ignored-frames [cn (.getMethodName f)]) ::ignore
                       (str/starts-with? cn "clojure.pprint") ::ignore
                       (or (prefixed? cn skip-prefixes) (prefixed? cn helper-prefixes)) (recur nil)
                       :else (recur [cn (.getFileName f) (.getLineNumber f) (.getByteCodeIndex f)]))))))))))

(defn- inside-owner?
  "True when a frame of one of OWNER-PREFIXES is on this thread's stack: the code runs inside an owner call, on this
  thread or on a thread the owner's code started."
  [owner-prefixes]
  (.walk ^java.lang.StackWalker walker
         (reify java.util.function.Function
           (apply [_ s]
             (.anyMatch ^java.util.stream.Stream s
                        (reify java.util.function.Predicate
                          (test [_ f]
                            (prefixed? (.getClassName ^java.lang.StackWalker$StackFrame f) owner-prefixes))))))))

(defn- frame-ns-and-unit
  "[ns unit] of a frame: the namespace from the class name, the top-level definition from the static index of that
  namespace's file by line, else from the class name."
  [index cn line]
  (let [[ns-part fn-part] (str/split (clojure.lang.Compiler/demunge cn) #"/")
        ns-sym (symbol ns-part)
        by-line (when (pos? line)
                  (some (fn [[start unit]] (when (<= start line) unit)) (rseq (get index ns-sym []))))]
    [ns-sym (or by-line
                (when fn-part
                  (let [n (str/replace fn-part #"--\d+$" "")]
                    (if (or (= n "fn") (str/starts-with? n "eval")) "<top-level>" n)))
                "<load>")]))

(defn- field? [k] (or (keyword? k) (symbol? k)))

(defn- as-key
  "The key a read of K records: <lookup> in an index (INDEX?) or for a key that is not a field (see field?)."
  [index? k]
  (if (or index? (not (field? k))) '<lookup> k))

(defn- record!
  "Records one use of KEY on a value of ENTITY found under LABEL, of KIND (:reads, :writes or :iterates)."
  [entity k kind label]
  (when-let [st @run-state]
    (when-not (contains? *inside* entity)
      (let [{:keys [edges open-keys helper-prefixes owner-prefixes]} (get-in st [:decls entity])
            fr (caller helper-prefixes owner-prefixes)]
        (when-not (keyword? fr)
          (let [[cn _ line bci] fr
                [ns-sym unit] (if fr (frame-ns-and-unit (:index st) cn line) ['<unknown> "<unknown>"])
                category (cond (or (contains? edges ns-sym) (= ns-sym 'oracle.spec)) :edge
                               (contains? open-keys k) :open
                               :else :use)]
            (when (and (keyword? k) (not= category :edge))
              ;; a call site: the frame's class and bytecode index, so that two reads on one line (destructuring)
              ;; are two sites
              (swap! run-state update-in [:site-keys [entity label] [ns-sym unit line cn bci]] (fnil conj #{}) k))
            (when category
              (swap! run-state update-in [:uses [entity ns-sym unit k]]
                     (fn [u] (-> (or u {:category category :calls 0 :line line :on #{} :kinds #{}})
                                 (update :calls inc)
                                 (update :on conj label)
                                 (update :kinds conj kind)))))))))))

(defn- note! [s] (swap! run-state update :notes conj s))

;; --- the tracked map -----------------------------------------------------------------------------------------------

(deftype Tracked [m entity label index? ^:volatile-mutable cache]
  ITracked
  (inner [_] m)
  (entityId [_] entity)
  (label [_] label)

  clojure.lang.ILookup
  (valAt [this k] (.valAt this k nil))
  (valAt [_ k nf]
    (record! entity (as-key index? k) :reads label)
    (if (contains? m k)
      (if-let [e (find cache k)]
        (val e)
        (let [v (wrap entity (if (and (field? k) (not index?)) k [label]) (get m k))] (set! cache (assoc cache k v)) v))
      nf))

  clojure.lang.IFn
  (invoke [this k] (.valAt this k nil))
  (invoke [this k nf] (.valAt this k nf))
  (applyTo [this args]
    (case (count args)
      1 (.valAt this (first args) nil)
      2 (.valAt this (first args) (second args))
      (throw (clojure.lang.ArityException. (count args) "Tracked"))))

  clojure.lang.IPersistentMap
  (assoc [_ k v] (record! entity (as-key index? k) :writes label) (Tracked. (assoc m k (unwrap v)) entity label index? nil))
  (assocEx [_ k v]
    (record! entity (as-key index? k) :writes label)
    (if (contains? m k) (throw (RuntimeException. "Key already present")) (Tracked. (assoc m k (unwrap v)) entity label index? nil)))
  (without [_ k] (record! entity (as-key index? k) :writes label) (Tracked. (dissoc m k) entity label index? nil))

  clojure.lang.Associative
  (containsKey [_ k] (record! entity (as-key index? k) :reads label) (contains? m k))
  (entryAt [this k]
    (record! entity (as-key index? k) :reads label)
    (when (contains? m k) (clojure.lang.MapEntry/create k (binding [*inside* (conj *inside* entity)] (.valAt this k)))))

  clojure.lang.IPersistentCollection
  (count [_] (count m))
  (cons [_ o]
    (let [o (unwrap o)
          ks (cond (map? o) (keys o)
                   (instance? java.util.Map$Entry o) [(key o)]
                   (vector? o) [(first o)]
                   :else (map first o))]
      (doseq [k ks] (record! entity (as-key index? k) :writes label))
      (Tracked. (conj m o) entity label index? nil)))
  (empty [_] (Tracked. (empty m) entity label index? nil))
  (equiv [_ o] (.equiv ^clojure.lang.IPersistentCollection m (if (instance? Tracked o) (.inner ^ITracked o) o)))

  clojure.lang.Seqable
  (seq [this]
    (record! entity '* :iterates label)
    (binding [*inside* (conj *inside* entity)]
      (seq (mapv (fn [[k _]] (clojure.lang.MapEntry/create k (.valAt this k))) m))))

  clojure.lang.Counted
  clojure.lang.MapEquivalence
  clojure.lang.IHashEq
  (hasheq [_] (hash m))

  clojure.lang.IMeta
  (meta [_] (meta m))
  clojure.lang.IObj
  (withMeta [_ mm] (Tracked. (with-meta m mm) entity label index? cache))

  clojure.lang.IKVReduce
  (kvreduce [this f init]
    (record! entity '* :iterates label)
    (reduce (fn [acc [k v]] (f acc k v))
            init
            (binding [*inside* (conj *inside* entity)] (mapv (fn [[k _]] [k (.valAt this k)]) m))))

  clojure.lang.IEditableCollection
  (asTransient [_] (record! entity '* :iterates label) (transient m))

  java.lang.Iterable
  (iterator [this] (.iterator ^Iterable (or (.seq this) ())))

  java.util.Map
  (size [_] (count m))
  (isEmpty [_] (empty? m))
  (containsValue [_ v] (.containsValue ^java.util.Map m v))
  (get [this k] (.valAt this k nil))
  (keySet [_] (record! entity '* :iterates label) (.keySet ^java.util.Map m))
  (values [this] (vals (.seq this)))
  (entrySet [this] (set (.seq this)))
  (put [_ _ _] (throw (UnsupportedOperationException.)))
  (remove [_ _] (throw (UnsupportedOperationException.)))
  (putAll [_ _] (throw (UnsupportedOperationException.)))
  (clear [_] (throw (UnsupportedOperationException.)))

  Object
  (equals [_ o] (.equals ^Object m (if (instance? Tracked o) (.inner ^ITracked o) o)))
  (hashCode [_] (.hashCode ^Object m))
  (toString [_] (.toString ^Object m)))

(defmethod print-method Tracked [^Tracked t w] (print-method (.inner t) w))
(defmethod print-dup Tracked [^Tracked t w] (print-dup (.inner t) w))

(defn tracked? [x] (instance? Tracked x))

(defn wrap
  "V with every map in it tracked as a value of ENTITY found under LABEL: a map directly, the maps in a vector, set or
  list by a copy, the maps in any other sequence lazily as it is realized. Other values pass through."
  [entity label v]
  (cond
    (tracked? v) v
    (record? v) (do (note! (str "a record (" (.getName (class v)) ") under " label " is not tracked: "
                                "only plain maps are tracked"))
                    v)
    (and (map? v) (sorted? v)) (do (note! (str "a sorted map under " label " is not tracked")) v)
    (map? v) (let [index? (contains? (get-in @run-state [:decls entity :indexes]) label)]
               (when-not index? (swap! run-state update-in [:keys entity] (fnil into #{}) (filter keyword?) (keys v)))
               (Tracked. v entity label index? nil))
    (instance? java.util.Map$Entry v) v
    (or (vector? v) (set? v)) (if (some coll? v) (into (empty v) (map #(wrap entity label %)) v) v)
    (list? v) (if (some coll? v) (with-meta (apply list (map #(wrap entity label %) v)) (meta v)) v)
    (seq? v) (with-meta (map #(wrap entity label %) v) (meta v))
    :else v))

(defn unwrap
  "V with every tracked map in it replaced by the plain map: the arguments the owner's own code receives."
  [v]
  (cond
    (tracked? v) (.inner ^ITracked v)
    (instance? java.util.Map$Entry v) v
    (and (map? v) (not (record? v))) (if (some #(or (tracked? %) (coll? %)) (vals v))
                                       (into (empty v) (map (fn [[k x]] [k (unwrap x)])) v)
                                       v)
    (or (vector? v) (set? v)) (if (some coll? v) (into (empty v) (map unwrap) v) v)
    (list? v) (if (some coll? v) (with-meta (apply list (map unwrap v)) (meta v)) v)
    (seq? v) (with-meta (map unwrap v) (meta v))
    :else v))

;; --- the declaration -----------------------------------------------------------------------------------------------

(defn load-declaration
  "The declaration in FILE (its last form), checked. Throws ex-info naming what is wrong."
  [file]
  (let [d (load-file (str file))
        bad (fn [msg] (throw (ex-info (str file ": " msg) {:file (str file)})))]
    (when-not (map? d) (bad "the last form must be the declaration map"))
    (when-not (keyword? (:entity d)) (bad ":entity must be a keyword, such as :shop/order"))
    (when-not (and (set? (:owner d)) (seq (:owner d)) (every? symbol? (:owner d)))
      (bad ":owner must be a non-empty set of namespace symbols"))
    (doseq [k [:edges :helpers]]
      (when-not (and (set? (get d k #{})) (every? symbol? (get d k #{})))
        (bad (str k " must be a set of namespace symbols"))))
    (when-not (and (set? (get d :sources #{})) (every? qualified-symbol? (get d :sources #{})))
      (bad ":sources must be a set of qualified function symbols, such as 'shop.order-cache/lookup"))
    (when-not (and (set? (get d :utilities #{})) (every? qualified-symbol? (get d :utilities #{}))
                   (every? #(contains? (:owner d) (symbol (namespace %))) (get d :utilities #{})))
      (bad ":utilities must be a set of qualified symbols of owner functions, such as 'shop.order/round-cents"))
    (when-not (and (set? (get d :indexes #{})) (every? keyword? (get d :indexes #{})))
      (bad ":indexes must be a set of keys whose value maps ids to values, such as #{:lines-by-no}"))
    (when-not (and (map? (get d :open-keys {}))
                   (every? (fn [[k r]] (and (keyword? k) (string? r) (not (str/blank? r)))) (get d :open-keys {})))
      (bad ":open-keys must map each key to the reason it is open, a non-blank string"))
    (doseq [o (concat (:owner d) (map (comp symbol namespace) (:sources d)))] (when-not (find-ns o) (require o)))
    (doseq [s (:sources d)]
      (when-not (fn? (some-> (resolve s) deref)) (bad (str ":sources: " s " is not a function"))))
    (assoc d :file (str file) :edges (get d :edges #{}) :helpers (get d :helpers #{}) :open-keys (get d :open-keys {})
             :sources (get d :sources #{}) :utilities (get d :utilities #{})
             :indexes (get d :indexes #{}))))

;; --- the static pass -----------------------------------------------------------------------------------------------

(defn- alias-map [ns-form]
  (into {} (for [clause (drop 2 ns-form)
                 :when (and (seq? clause) (= :require (first clause)))
                 spec (rest clause)
                 :when (vector? spec)
                 :let [[lib & opts] spec
                       m (apply hash-map (take (* 2 (quot (count opts) 2)) opts))]
                 a [(:as m) (:as-alias m)]
                 :when a]
             [a lib])))

(defn- required-libs
  "The namespaces that NS-FORM requires or uses: plain symbols, vectors, and prefix lists such as (shop [order :as o])."
  [ns-form]
  (set (for [clause (drop 2 ns-form)
             :when (and (seq? clause) (#{:require :use} (first clause)))
             spec (rest clause)
             lib (cond (symbol? spec) [spec]
                       (vector? spec) [(first spec)]
                       (seq? spec) (for [x (rest spec) :let [x (if (vector? x) (first x) x)] :when (symbol? x)]
                                     (symbol (str (first spec) "." x)))
                       :else [])
             :when (symbol? lib)]
         lib)))

(defn- read-file
  "{:ns sym :aliases {alias lib} :requires #{lib} :forms [...]} for one source file. Forms carry :line metadata. Auto-resolved
  keywords resolve through the file's own aliases, without loading or creating any namespace."
  [file]
  (let [text (slurp file)
        rdr #(clojure.lang.LineNumberingPushbackReader. (java.io.StringReader. text))
        opts {:eof ::eof :read-cond :allow :features #{:clj}}
        state (atom {:ns 'user :aliases {}})
        resolver (reify clojure.lang.LispReader$Resolver
                   (currentNS [_] (:ns @state))
                   (resolveClass [_ _] nil)
                   (resolveAlias [_ a] (get (:aliases @state) a))
                   (resolveVar [_ _] nil))]
    (binding [*read-eval* false *reader-resolver* resolver]
      (with-open [r (rdr)]
        (let [forms (loop [acc []]
                      (let [f (try (read opts r) (catch Exception _ ::eof))]
                        (if (= f ::eof)
                          acc
                          (do (when (and (seq? f) (= 'ns (first f)) (symbol? (second f)))
                                (reset! state {:ns (second f) :aliases (alias-map f) :requires (required-libs f)}))
                              (recur (conj acc f))))))]
          (assoc @state :forms forms :file (str file)))))))

(defn- unit-name
  "The name of a top-level definition, as the report names it: the defined name, with a defmethod's dispatch value."
  [form]
  (when (and (seq? form) (symbol? (first form)))
    (let [op (name (first form)) nm (second form)]
      (cond
        (= op "defmethod") (str nm " " (pr-str (nth form 2 nil)))
        (and (str/starts-with? op "def") (symbol? nm)) (str nm)))))

(def ^:private key-fns
  "Functions whose keyword arguments are keys of the map they work on."
  '#{get get-in contains? find select-keys assoc assoc-in update update-in dissoc})

(def ^:private keyword-taking
  "Functions that take a keyword as a function argument, as in (map :status lines)."
  '#{map mapv filter filterv remove keep sort-by group-by some every? juxt comp partition-by min-key max-key
     mapcat keep-indexed run! not-any? not-every? frequencies distinct-by index-by})

(defn- keywords-in [x]
  (cond (keyword? x) [x]
        (vector? x) (filter keyword? x)
        :else []))

(defn- destructured-keys
  "The keys a map binding form reads: {:keys [a b]}, {x :k}, {:ns/keys [a]}."
  [m]
  (concat
   (for [[k v] m
         :when (and (keyword? k) (= "keys" (name k)) (vector? v))
         s v :when (or (symbol? s) (keyword? s))]
     (keyword (or (namespace k) (namespace s)) (name s)))
   (for [[k v] m :when (and (or (symbol? k) (map? k) (vector? k)) (keyword? v))] v)))

(defn- reads-in
  "Every key read found in FORM, as {:key :line :callback}. CALLBACK names the owner function a function literal
  holding the read was passed to. OWNER-FN? tells whether a symbol in call position names an owner function."
  [form owner-fn? line callback]
  (let [line (or (:line (meta form)) line)]
    (cond
      (map? form)
      (concat (for [k (destructured-keys form)] {:key k :line line :callback callback})
              (mapcat #(reads-in % owner-fn? line callback) (concat (keys form) (vals form))))

      (seq? form)
      (let [[op & args] form
            op-name (when (symbol? op) (symbol (name op)))
            here (cond
                   (and (keyword? op) (seq args)) [op]
                   (contains? key-fns op-name) (mapcat keywords-in (rest args))
                   (contains? keyword-taking op-name) (filter keyword? args)
                   :else [])
            to-owner (when (and (symbol? op) (owner-fn? op)) op)]
        (concat (for [k here] {:key k :line line :callback callback})
                (mapcat (fn [a]
                          (let [lit? (and (seq? a) ('#{fn fn*} (first a)))]
                            (reads-in a owner-fn? line (if (and to-owner lit?) to-owner callback))))
                        (if (symbol? op) args form))))

      (coll? form) (mapcat #(reads-in % owner-fn? line callback) form)
      :else [])))

(defn source-files [paths]
  (sort (for [p paths
              ^java.io.File f (file-seq (io/file p))
              :when (and (.isFile f) (re-find #"\.clj[c]?$" (.getName f)))]
          (str f))))

(defn static-pass
  "Reads the source under PATHS. Returns {:index {ns [[start-line unit] ...]} :requires {ns #{lib}} :reads [{:ns :unit
  :key :line :callback}]}, the reads in every namespace outside the owners, edges and helpers of DECLS."
  [paths decls]
  (let [skip (into #{} (mapcat (fn [d] (concat (:owner d) (:edges d) (:helpers d)))) decls)
        owners (into #{} (mapcat :owner) decls)]
    (reduce
     (fn [acc file]
       (let [{ns-sym :ns aliases :aliases requires :requires forms :forms} (read-file file)
             units (for [f forms :let [u (unit-name f) l (:line (meta f))] :when (and u l)] [l u])
             owner-fn? (fn [sym]
                         (if-let [a (namespace sym)]
                           (contains? owners (get aliases (symbol a) (symbol a)))
                           (when-let [n (find-ns ns-sym)]
                             (let [v (try (ns-resolve n sym) (catch Exception _ nil))]
                               (and (var? v) (contains? owners (ns-name (.ns ^clojure.lang.Var v))))))))]
         (cond-> (-> acc
                     (assoc-in [:index ns-sym] (vec (sort-by first units)))
                     (update-in [:requires ns-sym] (fnil into #{}) requires))
           (not (contains? skip ns-sym))
           (update :reads into
                   (for [f forms
                         :let [u (unit-name f)]
                         r (reads-in f owner-fn? (:line (meta f)) nil)]
                     (assoc r :ns ns-sym :unit (or u "<top-level>") :file file))))))
     {:index {} :requires {} :reads []}
     (source-files paths))))

;; --- installing and removing the tracking --------------------------------------------------------------------------

(defn- tracked-parts
  "An IdentityHashMap from each plain map inside the tracked arguments ARGS (an argument itself, or an element of a
  collection argument) to its tracked form."
  ^java.util.IdentityHashMap [args]
  (let [m (java.util.IdentityHashMap.)]
    (doseq [a args
            x (cons a (when (and (coll? a) (not (map? a)) (not (tracked? a))) (take 1000 a)))
            :when (tracked? x)]
      (.put m (.inner ^ITracked x) x))
    m))

(defn- returned
  "What a redefined function hands back for RESULT, the original's return value on the unwrapped arguments PLAIN: the
  argument as it was passed (in ARGS) when RESULT is one of them, unchanged; RESULT untracked when WRAP? is false,
  except that a map that came in tracked, as an argument or an element of one, goes back tracked (a utility that
  shuffles the caller's tracked values); else RESULT tracked under LABEL."
  [entity label wrap? args plain result]
  (if-let [i (first (keep-indexed (fn [i a] (when (identical? a result) i)) plain))]
    (nth args i)
    (cond
      wrap? (wrap entity label result)
      :else (let [parts (tracked-parts args)
                  back (fn [x] (or (.get parts x) x))]
              (cond (.isEmpty parts) result
                    (.containsKey parts result) (.get parts result)
                    (vector? result) (mapv back result)
                    (set? result) (into (empty result) (map back) result)
                    (seq? result) (with-meta (map back result) (meta result))
                    :else result)))))

(defn- tracking-wrapper
  "F redefined to make tracked values of ENTITY. Called inside the owner (on this thread's owner call, or with an owner
  frame on the stack while a call into the owner is open), it runs plain. Called from outside, it unwraps its
  arguments and hands back what it returns, tracked under LABEL unless WRAP? is false (a utility); see returned.
  OWNER? tells whether F is the owner's own function, whose code runs inside the owner; a source (:sources) is not."
  [entity owner-prefixes label owner? wrap? f]
  (fn [& args]
    (cond
      (contains? *inside* entity) (apply f args)
      (and (pos? (.get owner-calls)) (inside-owner? owner-prefixes)) (binding [*inside* (conj *inside* entity)]
                                                                       (apply f args))
      owner? (let [plain (mapv unwrap args)]
               (returned entity label wrap? args plain
                         (binding [*inside* (conj *inside* entity)]
                           (.incrementAndGet owner-calls)
                           (try (apply f plain) (finally (.decrementAndGet owner-calls))))))
      :else (let [plain (mapv unwrap args)]
              (returned entity label wrap? args plain (apply f plain))))))

(defn- coverage-wrapper [k f]
  (let [seen (volatile! false)]
    (fn [& args]
      (when-not @seen (vreset! seen true) (swap! run-state update :ran conj k))
      (apply f args))))

(defn- wrappable? [^clojure.lang.Var v]
  (and v (bound? v) (fn? @v) (not (:macro (meta v))) (not (:protocol (meta v)))))

(defn- prim-interfaces
  "The primitive interfaces of the function F (IFn$OL, IFn$LLO ...): a function compiled with primitive hints, which
  call sites compiled against it invoke through .invokePrim."
  [f]
  (sort (for [^Class c (supers (class f)) :when (re-matches #"clojure\.lang\.IFn\$[LDO]+" (.getName c))] (.getName c))))

(def ^:private prim-proxy
  ;; one class per set of primitive interfaces: (fn [g] object), an AFunction with those interfaces that calls G
  (memoize (fn [ifaces]
             (eval `(fn [g#] (proxy [clojure.lang.AFunction ~@(map symbol ifaces)] []
                               (~'invoke [& args#] (apply g# args#))
                               (~'applyTo [args#] (apply g# args#))
                               (~'invokePrim [& args#] (apply g# args#))))))))

(defn- like
  "G, the redefinition of F, with F's primitive interfaces, so that call sites compiled against F still work. The
  primitive call goes through G's boxed arguments and result."
  [f g]
  (let [ifaces (prim-interfaces f)]
    (if (seq ifaces) ((prim-proxy ifaces) g) g)))

(defn install!
  "Starts tracking for DECLS with STATIC (from static-pass): redefines each owner's public functions and marks the
  definitions the static pass found as they run. Returns a function that undoes it."
  [decls static]
  (reset! run-state (assoc (fresh-state decls) :index (:index static)))
  (let [undo (atom [])
        alter! (fn [v g] (let [orig @v] (alter-var-root v #(like % (g %))) (swap! undo conj #(alter-var-root v (constantly orig)))))]
    (doseq [{:keys [entity owner sources utilities]} decls
            :let [prefixes (mapv munged owner)]]
      (doseq [o owner
              [sym v] (ns-publics (the-ns o))
              :when (wrappable? v)]
        (alter! v #(tracking-wrapper entity prefixes (str sym) true
                                     (not (contains? utilities (symbol (str o) (str sym)))) %)))
      (doseq [s sources
              :let [v (resolve s)]
              :when (and (wrappable? v) (not (contains? owner (symbol (namespace s)))))]
        (alter! v #(tracking-wrapper entity prefixes (str s) false true %))))
    (doseq [[ns-sym unit] (distinct (map (juxt :ns :unit) (:reads static)))
            :when (find-ns ns-sym)]
      (let [[nm dispatch] (str/split unit #" " 2)
            v (ns-resolve (the-ns ns-sym) (symbol nm))]
        (cond
          (and (nil? dispatch) (wrappable? v)) (alter! v #(coverage-wrapper [ns-sym unit] %))
          (and dispatch v (instance? clojure.lang.MultiFn @v))
          (let [mm ^clojure.lang.MultiFn @v
                dv (try (read-string dispatch) (catch Exception _ ::none))
                method (when (or (keyword? dv) (string? dv) (number? dv)) (get (methods mm) dv))]
            (when method
              (.addMethod mm dv (coverage-wrapper [ns-sym unit] method))
              (swap! undo conj #(.addMethod mm dv method)))))))
    (fn [] (doseq [u (rseq @undo)] (u)) (reset! run-state nil))))

;; --- the report ----------------------------------------------------------------------------------------------------

(defn report
  "The result of a tracked run for each declaration: {entity {:uses [...] :edges [...] :open [...] :not-exercised
  [...] :untracked [...] :notes [...]}}. Each use is {:ns :unit :key :calls :line :on :kinds}."
  [static]
  (let [{:keys [decls uses ran notes] :as st} @run-state]
    (into (sorted-map)
          (for [[entity d] decls
                :let [entries (for [[[e ns-sym unit k] u] uses :when (= e entity)]
                                (assoc u :ns ns-sym :unit unit :key k))
                      by (fn [c] (vec (sort-by (juxt (comp str :ns) :unit (comp str :key)) (filter #(= c (:category %)) entries))))
                      seen (set (map (juxt :ns :unit :key) entries))
                      entity-keys (into (set (get-in st [:keys entity])) (:keys d))
                      ;; near: requires an owner directly, or the run saw it use the entity
                      reach (into (set (for [[n libs] (:requires static) :when (some (:owner d) libs)] n))
                                  (map :ns entries))
                      outside? (fn [n] (not (or (contains? (:owner d) n) (contains? (:edges d) n) (contains? (:helpers d) n))))
                      unseen (filter #(and (contains? entity-keys (:key %))
                                           (not (contains? (:open-keys d) (:key %)))
                                           (outside? (:ns %))
                                           (not (contains? seen [(:ns %) (:unit %) (:key %)])))
                                     (:reads static))
                      unreached? #(or (:callback %) (not (contains? ran [(:ns %) (:unit %)])))
                      ;; [ns unit key] where the definition had a counted use on a value found under key: a read of
                      ;; key there on a plain map (the definition's own context map) has nothing left to check
                      tracked-under (set (for [e entries l (:on e)] [(:ns e) (:unit e) (if (vector? l) (first l) l)]))
                      covered? #(contains? tracked-under [(:ns %) (:unit %) (:key %)])
                      listing (fn [pred] (->> (filter pred unseen)
                                              (map #(cond-> (select-keys % [:ns :unit :key :line :callback])
                                                      (not (contains? reach (:ns %))) (assoc :far true)))
                                              distinct
                                              (sort-by (juxt (comp str :ns) :unit :line (comp str :key)))
                                              vec))]]
            [entity {:file (:file d) :uses (by :use) :edges (by :edge) :open (by :open)
                     :not-exercised (listing unreached?)
                     :untracked (listing #(and (not (unreached? %)) (not (covered? %))))
                     :notes (vec (sort (concat notes
                                               (let [gone (filter #(and (not (unreached? %)) (covered? %)) unseen)
                                                     n (count (distinct (map (juxt :ns :unit :key) gone)))
                                                     rows (count (distinct (map (juxt :ns :unit :key :line) gone)))]
                                                 (when (pos? n)
                                                   [(str rows " rows (" n " definition and key pairs) of \"ran, no "
                                                         "tracked value seen\" are left out: the same "
                                                         "definition had a counted use on a value found under that key "
                                                         "(a map of its own that holds the entity's value)")]))
                                               (for [[[e label] sites] (:site-keys st)
                                                     :when (= e entity)
                                                     :let [[[ns-sym unit line] ks] (apply max-key (comp count val) sites)]
                                                     :when (>= (count ks) 3)]
                                                 (str "the map under " label " was read with " (count ks)
                                                      " different keys at one line (" ns-sym "/" unit ", line " line
                                                      "): a key computed at run time, so its keys are likely ids; "
                                                      "declare " label " in :indexes")))))}]))))

(defn- use-line [{:keys [ns unit key calls line on kinds]}]
  (format "  %-44s %-8s %-12s on %-14s (%d call%s, line %s)" (str ns "/" unit)
          (str/join "," (map name (sort kinds))) (str key) (str/join "," (sort (map str on))) calls
          (if (= 1 calls) "" "s") line))

(defn print-report [rep cases]
  (doseq [[entity {:keys [uses edges open not-exercised untracked notes]}] rep]
    (println (format "ENTITY %s: %d outside use%s over %d cases" entity (count uses) (if (= 1 (count uses)) "" "s") cases))
    (doseq [u uses] (println (use-line u)))
    (when (seq open) (println "OPEN KEYS (not counted):") (doseq [u open] (println (use-line u))))
    (when (seq edges) (println "EDGES (allowed, not counted):") (doseq [u edges] (println (use-line u))))
    (when (seq (remove :far not-exercised))
      (println "NOT EXERCISED (static, not checked):")
      (doseq [{:keys [ns unit key line callback]} (remove :far not-exercised)]
        (println (format "  %-44s reads %-12s line %s%s" (str ns "/" unit) key line
                         (if callback (str ", in a function passed to " callback) ", never ran")))))
    (when (seq (remove :far untracked))
      (println "RAN, NO TRACKED VALUE SEEN (static, not checked: a value may bypass tracking, or the map is not one of"
               "the entity's):")
      (doseq [{:keys [ns unit key line]} (remove :far untracked)]
        (println (format "  %-44s reads %-12s line %s" (str ns "/" unit) key line))))
    (when-let [far (seq (filter :far (concat not-exercised untracked)))]
      (println "FAR: IN NAMESPACES THAT NEITHER REQUIRE THE OWNER NOR USED THE ENTITY IN THE RUN (static, not checked:"
               "mostly other maps with the same key names; each read is in the report file):")
      (doseq [[ns rows] (sort-by (comp str key) (group-by :ns far))]
        (println (format "  %-44s %d read%s in %s" ns (count rows) (if (= 1 (count rows)) "" "s")
                         (str/join ", " (distinct (map :unit rows)))))))
    (doseq [n notes] (println "NOTE:" n))))

(defn- tsv [& xs] (str/join "\t" (map #(str/replace (str %) #"[\t\n]" " ") xs)))

(defn write-report!
  "Writes one file per entity into DIR, named after its declaration file: lines the refactor script reads."
  [dir rep status cases]
  (.mkdirs (io/file dir))
  (doseq [[entity {:keys [file uses edges open not-exercised untracked notes]}] rep]
    (spit (io/file dir (str (str/replace (.getName (io/file file)) #"\.clj$" "") ".tsv"))
          (str/join "\n"
                    (concat [(apply tsv "status" status) (tsv "entity" entity) (tsv "cases" cases)]
                            (for [[tag xs] [["use" uses] ["edge" edges] ["open" open]]
                                  {:keys [ns unit key calls line on kinds]} xs]
                              (tsv tag ns unit key calls line (str/join "," (sort (map str on)))
                                   (str/join "," (map name (sort kinds)))))
                            (for [{:keys [ns unit key line callback far]} not-exercised]
                              (tsv "unexercised" ns unit key line (or callback "") (if far "far" "")))
                            (for [{:keys [ns unit key line far]} untracked]
                              (tsv "untracked" ns unit key line (if far "far" "")))
                            (for [n notes] (tsv "note" n))
                            [""])))))

;; --- running -------------------------------------------------------------------------------------------------------

(defn check
  "Replays the recording at PATH (N cases, all without N, the fixed ones for :fixed) with DECLS tracked. Returns
  {:replay <contract.recording/replay's result> :report <report> :static <static-pass>}."
  [spec-ns path n decls {:keys [source-paths] :or {source-paths ["src"]}}]
  (let [static (static-pass source-paths decls)
        undo (install! decls static)]
    (try
      (let [r (try (rec/replay spec-ns path n)
                   (catch Throwable t {:pass? false :thrown t}))]
        {:replay r :report (report static) :static static})
      (finally (undo)))))

(defn- tool-fault?
  "True when the exception T (or one of its causes) is a fault of this tool: thrown from the tool's own code, the first
  frame outside clojure.* and java.* being this tool's, or naming one of this tool's functions in its message (a call
  site that cannot use a redefined function). A cast of a tracked map (contract.entity.Tracked) is not: that is code
  that tests the class of the value, so tracking changed behavior."
  [^Throwable t]
  (boolean
   (some (fn [^Throwable t]
           (or (some-> (.getMessage t) (str/includes? "contract.entity$"))
               (some-> (->> (.getStackTrace t)
                            (map #(.getClassName ^StackTraceElement %))
                            (remove #(prefixed? % ["clojure." "java." "jdk." "sun."]))
                            first)
                       (str/starts-with? "contract.entity"))))
         (take-while some? (iterate #(.getCause ^Throwable %) t)))))

(defn -main [cmd spec path n report-dir & decl-files]
  (when-not (= cmd "replay") (println "usage: contract.entity replay SPEC RECORDING N|all|fixed REPORT-DIR DECL...") (System/exit 2))
  (let [decls (try (mapv load-declaration decl-files)
                   (catch Exception e (println "ENTITY-DECLARATION-ERROR" (.getMessage e)) (System/exit 2)))
        n (case n "all" nil "fixed" :fixed (Long/parseLong n))
        source-paths (vec (distinct (mapcat #(:source-paths % ["src"]) decls)))
        t0 (System/nanoTime)
        {:keys [replay report]} (check (symbol spec) path n decls {:source-paths source-paths})
        secs (/ (- (System/nanoTime) t0) 1e9)]
    (if (:pass? replay)
      (do (write-report! report-dir report ["ok"] (:cases replay))
          (print-report report (:cases replay))
          (println (format "ORACLE-PASSED %d cases (entity check on, %.1f s)" (:cases replay) secs))
          (shutdown-agents)
          (System/exit 0))
      (let [where (if (:thrown replay)
                    (str "threw " (.getName (class (:thrown replay))) ": " (.getMessage ^Throwable (:thrown replay)))
                    (str "case " (:index replay)))]
        (when (some-> (:thrown replay) tool-fault?)
          (write-report! report-dir report ["failed" where] (or (:cases replay) 0))
          (println "ENTITY-CHECK-FAILED: the entity check itself failed, not the code under test:" where)
          (.printStackTrace ^Throwable (:thrown replay) System/out)
          (println "This is a fault of the tool (scripts/entity.clj). The static rows are in" report-dir)
          (shutdown-agents)
          (System/exit 4))
        (write-report! report-dir report ["diverged" where] (or (:cases replay) 0))
        (println "ENTITY-TRACKING-DIVERGED at" where)
        (when-not (:thrown replay)
          (println "case:    " (subs (:case replay) 0 (min 2000 (count (:case replay)))))
          (println "expected:" (subs (:expected replay) 0 (min 2000 (count (:expected replay)))))
          (println "actual:  " (subs (:actual replay) 0 (min 2000 (count (:actual replay))))))
        (shutdown-agents)
        (System/exit 3)))))
