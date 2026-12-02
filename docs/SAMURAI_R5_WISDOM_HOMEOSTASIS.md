# SAMURAI R5 — Wisdom Homeostasis / Гомеостаз опыта

Stacked on R4 #126, CI PASS. Run node tools/samurai_wisdom_homeostasis.js checks and python tools/samurai_r5_metrology.py. Local execution used byte-identical R4 core/journal and R5 worker (pins in measurement receipt); the archived measurement rows are transcribed from actual execution output. The runner reproduces the measurement protocol, not the exact timings.

Local 17/17 checks: valid/expired age, wrong contract, missing head, stale-policy fallback, revocation, retained lineage, corrupted snapshot. Age is an untrusted logical counter, not a clock. Trusted current head is a caller responsibility; no anti-rollback guarantee. A designed causal graph records rule origin, validation and revocation. No real-world causal inference.

Four strategies, three isolated processes each, 120 tasks and 5840 answers per process. All output digests match; this is a synthetic common-reference comparison, not independent truth. Pilot has the same workload shapes as evaluation, differing task IDs; no novel-family holdout. CPU process lifecycle includes launch initialization, setup, calibration, batch generation, key preparation, journal verification, rule revalidation, digest and cleanup up to sampling. Parent wall includes startup and exit. Python harness overhead and external machine costs are not attributed to worker CPU. RSS maxRSS equals 95512 KiB for every run and is non-discriminating (potential process-launch high-water effect); do not claim memory gains.

Median lifecycle CPU ms: scan 133.449; RAM R4 124.267; disk R4 142.980; adaptive R5 339.501. The adaptive median pilot cost is 216.014 ms. Large workload route was selected only 1/3 times. R5 fails the full-cycle economy gate; do not promote. No timing assertions in CI; reproducibility of outputs and invariants only.

Next: pin policy to workload/environment and verify reusable calibration costs; separate cold and steady-state performance, include revalidation and storage; independent authored workload families and stronger always-index comparison; real native model and trusted memory receipt before admission.

RU: отрицательный результат сохранён. Калибровка дороже экономии на 120 задачах. Возраст урока задаётся извне, не подтверждается независимым временем. Рабочая память и веса не менялись. Нативный I0, AUTODIDACT, SNAP! не запускались.
