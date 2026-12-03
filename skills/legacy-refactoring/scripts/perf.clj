(ns contract.perf
  "The performance oracle: how fast the code runs, recorded once from the original commit as ratios to a fixed
  reference, and compared at each full-replay checkpoint. The behavioral oracle cannot see a slide in speed; cost tests
  with wide bounds catch only a large fixed cost.

  A perf spec is a namespace, oracle.perf in oracle/perf.clj, with:

    shapes     a map from a name to a function of no arguments that runs one benchmark shape on prepared input
    reference  optional: a function of no arguments that the run never changes (a hand-rolled twin of the code in
               oracle/perf.clj itself); the default is a fixed sort-and-sum workload
    tolerance  optional: the slowdown a shape may show before the check fails, default 0.10 (10%)

  Each shape is timed interleaved with the reference, round by round, so machine load cancels in the ratio; the ratio
  kept is the median over the rounds after warm-up.

    clojure -M -i perf.clj -i oracle/perf.clj -m contract.perf record oracle/perf.edn
    clojure -M -i perf.clj -i oracle/perf.clj -m contract.perf check oracle/perf.edn"
  (:require [clojure.java.io :as io]
            [clojure.java.shell :as shell]
            [clojure.string :as str]))

(def default-reference
  (let [r (java.util.Random. 42)
        xs (vec (repeatedly 20000 #(.nextInt r 1000000)))]
    (fn [] (reduce + (sort xs)))))

(def ^:private sink (volatile! nil))

(defn- time-n [f n]
  (let [t0 (System/nanoTime)]
    (dotimes [_ n] (vreset! sink (f)))
    (- (System/nanoTime) t0)))

(defn- calibrate
  "How many calls of f take at least TARGET-NS."
  [f target-ns]
  (loop [n 1]
    (if (or (>= (time-n f n) target-ns) (> n (bit-shift-left 1 24))) n (recur (* 2 n)))))

(defn- median [xs] (let [v (vec (sort xs))] (v (quot (count v) 2))))

(defn measure
  "Each shape's median ratio of its time per call to the reference's, over ROUNDS rounds after WARMUP rounds."
  [shapes reference {:keys [rounds warmup target-ms] :or {rounds 15 warmup 5 target-ms 20}}]
  (let [target (* target-ms 1000000)
        n-ref (calibrate reference target)
        ns (into {} (for [[k f] shapes] [k (calibrate f target)]))
        ratios (fn [] (into {} (for [[k f] shapes]
                                 (let [r (/ (double (time-n reference n-ref)) n-ref)
                                       s (/ (double (time-n f (ns k))) (ns k))]
                                   [k (/ s r)]))))]
    (dotimes [_ warmup] (ratios))
    (let [rs (repeatedly rounds ratios)]
      (into (sorted-map) (for [k (keys shapes)] [k (median (map #(get % k) rs))])))))

(defn- spec-val [spec-ns sym default]
  (if-let [v (ns-resolve (the-ns spec-ns) sym)] @v default))

(defn- git-head []
  (try (str/trim (:out (shell/sh "git" "rev-parse" "HEAD"))) (catch Exception _ nil)))

(defn- ratios-of [spec-ns]
  (let [shapes (spec-val spec-ns 'shapes nil)]
    (when-not (and (map? shapes) (seq shapes))
      (throw (ex-info (str spec-ns "/shapes must be a map of names to functions of no arguments") {})))
    (measure shapes (spec-val spec-ns 'reference default-reference) {})))

(defn record! [spec-ns path]
  (let [rs (ratios-of spec-ns)]
    (some-> (.getParentFile (io/file path)) .mkdirs)
    (spit path (with-out-str (prn {:base-commit (git-head) :ratios rs})))
    rs))

(defn check
  "Compares the working tree's ratios with the recording: {:pass? bool :rows [[shape recorded now slowdown] ...]}."
  [spec-ns path]
  (let [{:keys [ratios]} (read-string (slurp path))
        tolerance (spec-val spec-ns 'tolerance 0.10)
        now (ratios-of spec-ns)
        rows (for [[k was] ratios :let [is (get now k)]]
               [k was is (when is (- (/ is was) 1.0))])]
    {:pass? (every? (fn [[_ _ is slow]] (and is (<= slow tolerance))) rows) :tolerance tolerance :rows rows}))

(defn -main [cmd path]
  (let [spec-ns 'oracle.perf]
    (case cmd
      "record" (doseq [[k r] (record! spec-ns path)] (printf "%-30s %.3f of the reference%n" k r))
      "check" (let [{:keys [pass? tolerance rows]} (check spec-ns path)]
                (doseq [[k was is slow] rows]
                  (if is
                    (printf "%-30s recorded %.3f  now %.3f  %+.1f%%%s%n" k was is (* 100 slow)
                            (if (> slow tolerance) "  SLOWER" ""))
                    (printf "%-30s recorded %.3f  no longer in oracle.perf/shapes%n" k was)))
                (println (if pass? "PERF-PASSED" (format "PERF-SLOWER: beyond the tolerance of %.0f%%" (* 100 tolerance))))
                (shutdown-agents)
                (System/exit (if pass? 0 1))))
    (shutdown-agents)
    (System/exit 0)))
