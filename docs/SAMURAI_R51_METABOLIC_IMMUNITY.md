# SAMURAI R5.1 — Metabolic Immunity

Stacked on #127, whose CI passed. This is an isolated Python reference experiment, not a modification of the R5 Node runtime. Run python tools/samurai_r51_metabolic_immunity.py. The local archived result is bound to the byte-identical source blob. CI checks functional parity, not timing superiority.

## Design
One pilot calibration is persisted in a temporary local fsynced JSON and loaded once per reuse worker, then held in RAM. Loading validates an externally supplied hash, version/environment/code pin and logical age. Invalid policy falls back to the deterministic shape rule. This is a limited hot/cold prototype, not a durable Memory Cortex integration. No native TACHYON/I0 or neural training is executed.

Compare exact scan, direct index, shape-only selection and stored calibration reuse. Three repetitions, 120 cases and 3750 answers per worker, four size classes. Evaluation uses distinct seeds and three authored variations (missing epoch, repeated query, mixed randomized facts); the size classes and semantics are shared with calibration. Not independently authored or blinded.

## Local results
125 checks passed; all twelve workers return identical answer hashes. Calibration CPU 116.119688 ms. Batch CPU medians ms: scan 90.895820, index 66.741964, shape 60.661385, reuse 67.255408. Process CPU medians ms: scan 989.938698, index 934.362787, shape 956.510359, reuse 1009.810413. Parent wall medians ms: scan 736.259965, index 733.655160, shape 694.400734, reuse 732.241190. Peak RSS 97916 KiB in all workers. No positive incremental gain and no finite break-even estimate on these medians. The stored calibration chooses the same routes as the no-memory shape policy for all four size classes, hence no structural advantage is demonstrated. On the tested workload the no-memory shape policy has lower median batch CPU and parent wall than reuse.

Process startup CPU is large and variable relative to batch cost; identical peak RSS cannot distinguish memory strategies. Timings are descriptive, not a statistically significant ranking. Calibration cost excludes interpreter startup and subsequent checks; parent process orchestration overhead not charged to worker CPU. Do not compare absolute times to R5 JS, which used a different language/workload. All twelve raw worker measurements are preserved; individual pilot samples are not emitted, only medians.

## Admission
HOLD. Keep simple shape routing as the reference challenger; do not promote learned calibration. Next test persistent resident workers with repeated amortization and genuinely different workloads where calibration might choose a better algorithm than the analytical rule. Require independent holdout and trusted memory receipt before native integration. No main merge, live memory, weights or permissions changed.
