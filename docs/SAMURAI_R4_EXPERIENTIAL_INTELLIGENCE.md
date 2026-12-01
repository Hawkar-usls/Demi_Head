# SAMURAI R4 — Experiential Intelligence / Интеллект опыта

Stacked on R3 #125. Core: node tools/samurai_r4_exam.js. Local journal and R3 comparison: node tools/samurai_r4_storage_exam.js. The former executed in V8 with the same function bodies, the latter awaits repository CI.

The lesson is extracted by reproducing a legacy scope-blind lookup error against an exact scoped reference; it selects a prewritten rule, does not invent a new rule or train weights. Each task constructs a fresh index rather than caching stale answers. External input is not truth; conflicting or missing synthetic evidence returns UNKNOWN. The index is selected only when the nominal operation count is favorable. Absent or revoked lessons fall back to exact scan. The audit uses a supplied candidate answer; its provenance is not authenticated. Revocation fault is injected for testing.

Operation count includes index build and lookup but excludes preparation, lesson extraction/revalidation, runtime and storage overhead. Four renamed symbolic domains share one task structure; independent semantic generalization is not established. The initial prototype failed TASK_HOLD due to a dotted version identifier; it was corrected and the full core exam rerun.

The isolated local journal creates exclusive hash-named files, fsyncs file and directory, verifies the chain from an explicit trusted head and appends a revocation without removing the lesson. No automatic current head, multiwriter CAS, global fork protection, rollback immunity, or crash recovery guarantee. A partial write may be rejected. Use a trusted local POSIX directory; no production deployment.

RU: урок выбирает готовый алгоритм по воспроизводимой ошибке. Сравнены условные операции поиска, не CPU. Журнал сохраняет урок и его отзыв, требует доверенной головы. Рабочая память, веса, нативные JANUS/TACHYON/AUTODIDACT и независимый SNAP! не экзаменовались.
