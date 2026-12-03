(ns contract.mutate
  "Source-level mutants of a namespace, for grading a differential test.

  The question a refactoring's differential test must answer is: would it
  notice if the refactored code were subtly wrong? This namespace produces
  those subtly wrong versions. Each mutant changes exactly one site in one
  namespace: an operator, a constant, a branch, or a dropped effect. Each one
  is loaded over the real namespace (vars are redefined in place, so callers
  in other namespaces see it), and the test is graded against it.

  Survivors are either weak tests or equivalent mutants. Equivalence is
  decided by a much larger run (more cases, a larger budget), not by
  the test being graded."
  (:require [clojure.java.io :as io]))

(def swaps
  "Call-position operator swaps. Each is a plausible slip in a refactoring."
  '{+ - , - + , * + , inc dec , dec inc , quot * ,
    < <= , <= < , > >= , >= > , = not= , not= = ,
    and or , or and , when when-not , when-not when , if if-not , if-not if ,
    first last , last first , max min , min max , some? nil? , nil? some? ,
    true? false? , false? true? , empty? seq , seq empty? ,
    mapv map , filter remove , remove filter , keep map ,
    neg? pos? , pos? neg? , zero? pos? , even? odd? , odd? even? ,
    Math/round Math/floor , Math/floor Math/ceil , Math/ceil Math/floor})

(def value-swaps
  "Swaps also applied where these functions are passed as values, as in
  (swap! a + n) or (reduce max xs)."
  '#{+ - * inc dec < <= > >= = max min first last})

(def droppable
  "Effects whose call can be replaced by nil: a refactoring that loses an
  effect must be caught."
  '#{println print prn printf swap! reset! vswap! vreset! send throw})

(defn read-forms
  "Reads every form of a namespace file with *ns* bound to that namespace, so
  auto-resolved keywords and aliases read as they do at load time. The
  namespace must already be loaded."
  [ns-sym file]
  (binding [*ns* (the-ns ns-sym) *read-eval* false]
    (with-open [r (java.io.PushbackReader. (io/reader file))]
      (doall (take-while #(not= ::eof %)
                         (repeatedly #(read {:eof ::eof :read-cond :allow} r)))))))

(defn- mutations-at
  "Mutations possible at one node, as [description replacement]."
  [x]
  (cond
    (and (seq? x) (symbol? (first x)) (contains? swaps (first x)))
    [[(str (first x) " -> " (swaps (first x))) (cons (swaps (first x)) (rest x))]]

    (and (seq? x) (symbol? (first x)) (contains? droppable (first x)))
    [[(str "drop (" (first x) " ...)") nil]]

    (and (seq? x) (= 'if (first x)) (= 4 (count x)))
    [["swap if branches" (list 'if (nth x 1) (nth x 3) (nth x 2))]]

    (and (integer? x) (not (instance? clojure.lang.BigInt x)))
    [[(str x " -> " (inc x)) (inc x)]]

    (double? x)
    [[(str x " -> " (+ x 0.01)) (+ x 0.01)]]

    (and (symbol? x) (contains? value-swaps x))
    [[(str x " -> " (swaps x) " (as a value)") (swaps x)]]

    (true? x) [["true -> false" false]]
    (false? x) [["false -> true" true]]
    :else []))

(defn- skip? [x]
  ;; never mutate the ns form, quoted data, or metadata-only forms
  (and (seq? x) (#{'ns 'quote 'comment 'defprotocol 'defrecord-shape} (first x))))

(defn- walk-mutants
  "All single-site mutants of form x, as [description form']."
  [x]
  (if (skip? x)
    []
    (concat
     (mutations-at x)
     (cond
       (seq? x)
       (apply concat
              (for [[i child] (map-indexed vector x)
                    ;; operator position is mutated by swaps above, not recursed
                    :when (not (and (zero? i) (symbol? child)))]
                (for [[d c'] (walk-mutants child)]
                  [d (apply list (assoc (vec x) i c'))])))
       (vector? x)
       (apply concat
              (for [[i child] (map-indexed vector x)]
                (for [[d c'] (walk-mutants child)]
                  [d (assoc x i c')])))
       (map? x)
       (apply concat
              (for [[k v] x]
                (for [[d v'] (walk-mutants v)]
                  [d (assoc x k v')])))
       :else []))))

(defn- top-level-name [form]
  (when (and (seq? form) (symbol? (second form))) (second form)))

(def inert
  "Top-level forms not mutated: redefining them either has no effect
  (defonce, defmulti) or breaks code that already uses them (protocols,
  records, types)."
  '#{ns defonce defmulti defprotocol defrecord deftype definterface})

(defn mutants-by-form
  "Every single-site mutant of a namespace, in source order, as maps:
  :form-index (the top-level form's position in the file), :name, :kind (the
  form's head symbol, such as defn or defmacro), :index (the mutant's position
  within its form), :description and :form (the mutated top-level form)."
  [ns-sym file]
  (let [forms (vec (read-forms ns-sym file))]
    (vec (for [[fi form] (map-indexed vector forms)
               :when (not (and (seq? form) (inert (first form))))
               [mi [desc form']] (map-indexed vector (walk-mutants form))]
           {:ns ns-sym :form-index fi :name (top-level-name form) :kind (when (seq? form) (first form))
            :index mi :description desc :form form'}))))

(defn macro-mutant?
  "True for a mutant of a defmacro. Code that used the macro was expanded when
  it was compiled, so redefining the macro alone changes nothing: such a mutant
  is live only if its users are evaluated again (mutant-sides :macro-users)."
  [m]
  (= 'defmacro (:kind (meta m))))

(defn mutants
  "All single-site mutants of a namespace: a sorted map from
  [ns top-level-name index description] to [ns-sym mutated-top-level-form].
  The index counts the mutants of every top-level form with that name, so two
  forms that share a name (two defmethods) never share a key. Each value's
  metadata holds :form-index and :kind (see mutants-by-form)."
  [ns-sym file]
  (let [ms (mutants-by-form ns-sym file)
        index (atom {})]
    (into (sorted-map-by #(compare (str %1) (str %2)))
          (for [{:keys [name description form form-index kind]} ms
                :let [i (get (swap! index update name (fnil inc -1)) name)]]
            [[ns-sym name i description]
             (with-meta [ns-sym form] {:form-index form-index :kind kind})]))))

(defn load-mutant!
  "Evaluates the one mutated top-level form into its namespace, redefining
  that var in place. Nothing else is re-run."
  [[ns-sym form]]
  (binding [*ns* (the-ns ns-sym)] (eval form)))

(defn load-forms!
  "Evaluates forms into their namespace, redefining vars in place."
  [ns-sym forms]
  (binding [*ns* (the-ns ns-sym)]
    (doseq [f forms] (eval f))))

(defn loadable
  "Splits mutants into those that compile and load, and the :invalid ones
  (a nudged case constant can duplicate a branch, for example). Invalid
  mutants are reported, never counted as caught."
  [mutants base-reset]
  (let [ok (into (empty mutants)
                 (filter (fn [[_ m]] (base-reset)
                           (try (load-mutant! m) true (catch Throwable _ false))))
                 mutants)]
    (base-reset)
    {:valid ok :invalid (vec (remove (set (keys ok)) (keys mutants)))}))

(defn live-loader
  "A function that loads mutant M so that it is live. For a macro mutant, it
  also evaluates again the namespace's forms after the macro, and reloads each
  namespace in USERS from source, so their code expands the mutated macro."
  [ns-sym file m users]
  (if-not (macro-mutant? m)
    #(load-mutant! m)
    (let [later (drop (inc (:form-index (meta m))) (read-forms ns-sym file))]
      (fn []
        (load-mutant! m)
        (load-forms! ns-sym later)
        (doseq [u users :when (not= u ns-sym)] (require u :reload))))))

(defn mutant-sides
  "Turns the loadable mutants into differential sides. Each side's :reset
  runs base-reset (which should reload the project's namespaces to fresh
  state) and then loads its mutant. `new-side` supplies :fresh. Returns
  {:sides {k side} :invalid [k ...] :not-live [k ...] :macros n}.

  A mutant of a defmacro is not live by itself (macro-mutant?). Without
  opts :macro-users it is listed under :not-live, never graded, so it cannot
  survive for no reason. With :macro-users, the namespaces whose code uses the
  macro, each such side reloads them after loading the mutant (live-loader)."
  ([new-side base-reset ns-sym file] (mutant-sides new-side base-reset ns-sym file {}))
  ([new-side base-reset ns-sym file {:keys [macro-users]}]
   (let [all (mutants ns-sym file)
         macro-keys (set (keep (fn [[k m]] (when (macro-mutant? m) k)) all))
         graded (if macro-users all (into (empty all) (remove (comp macro-keys key)) all))
         {:keys [valid invalid]} (loadable graded base-reset)]
     {:sides (into (empty valid)
                   (for [[k m] valid :let [load! (live-loader ns-sym file m macro-users)]]
                     [k (assoc new-side :reset (fn [] (base-reset) (load!)))]))
      :invalid invalid
      :not-live (if macro-users [] (vec (sort-by str macro-keys)))
      :macros (count macro-keys)})))

(defn sample
  "A reproducible random subset of n mutants (all of them if fewer)."
  [mutants n seed]
  (let [ks (vec (keys mutants))
        rnd (java.util.Random. seed)
        picked (loop [chosen #{} ]
                 (if (or (= (count chosen) n) (= (count chosen) (count ks)))
                   chosen
                   (recur (conj chosen (nth ks (.nextInt rnd (count ks)))))))]
    (into (empty mutants) (filter (comp picked key)) mutants)))

(defn mutants-of
  "Mutants of only the named top-level forms of a namespace: the forms a move
  touched. Grading a move's differential test against these is cheap enough
  to do per move, which is what makes 'verified refactoring' a per-commit
  label rather than a per-project one."
  [ns-sym file names]
  (let [wanted (set (map symbol names))]
    (into (empty (mutants ns-sym file))
          (filter (fn [[[_ top] _]] (contains? wanted top)))
          (mutants ns-sym file))))
