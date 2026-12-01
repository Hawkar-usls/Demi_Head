# SAMURAI R2 — Cognitive Integrity / Когнитивная целостность
Stacked on R1 PR #123. Read-only reference experiment. Principles J01–J07 from the pinned Samurai corpus motivate this finite-domain model; the module is not a general semantic interpreter.

An immutable input packet is retained alongside the new projected state. The engine evaluates a topologically ordered bounded integer graph, computes exact counterexamples, recomputes dependent nodes, preserves competing observations, and returns HOLD for external or unresolved nodes. It never authenticates declared roots. No disk persistence, external effect, model update or live memory integration occurs.

Run `node tools/samurai_r2_exam.js` (250 authored regression cases); Python discovery invokes the same runner. The 240 generated cases share four templates, plus ten structural adversarial cases. This is not 250 independent scientific experiments. Input constants are assumptions of a synthetic exam, not independently verified world facts. Review source and CI before admission. Next: separately authored blinded tests, actual authenticated evidence boundary, durable append-only memory and native inference comparison with baseline.

RU: сохраняются исходные записи и идентификатор; исправление строится на точном вычислении, зависимые узлы пересчитываются, неподтверждённые внешние утверждения остаются HOLD. Сохранение истории здесь относится к возвращаемому пакету, не к постоянной памяти. Нативный JANUS не экзаменовался.
