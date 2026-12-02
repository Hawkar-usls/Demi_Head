# NIMB GLOW PREDICT R1

Advisory reference towards Rubicon G4, not a runtime integration or evidence of actual predictive usefulness.

```sh
node --test tests/nimb_glow_predict_r1.test.cjs
node tools/nimb_glow_predict_r1.cjs evaluate SPACE.json ROWS.json
node tools/nimb_glow_predict_r1.cjs forecast SPACE.json ROWS.json CANDIDATES.json 2026-12-02T20:00:00.000Z
```

Use the existing NIMB GLOW address-space JSON for SPACE. ROWS and CANDIDATES are JSON arrays. Candidate inputs: unique experiment_id, lowercase family, and NIMB rank as a decimal string. Each historical row also needs started_at and resolved_at (UTC ISO with milliseconds), and useful (boolean). Unresolved rows use null for resolved_at and useful. resolved_at must be the first availability of the final outcome, not when the event happened if it was observed later. Predeclare usefulness per family before collecting outcomes. Do not feed unverified or hypothetical outcomes to any real evaluation.

The smoothed frequency per family (global fallback) is the baseline. The additional feature is the distance band: the near band is at most two changed answers. The predictor shrinks small samples toward the baseline and flags fewer than four resolved cases as insufficient evidence. Walk-forward excludes labels resolved at or after prediction time, including ties. Report Brier loss (lower is better), both across all outcomes and advisory predictions. For complete same-time option sets, report utility and regret for an equal one-choice budget; this is not a causal or matched wall-clock-cost estimate. The quadratic reference implementation is for bounded samples only.

The tests contain authored positive and negative controls, not independent validation. G4 remains on hold pending G2/G3 receipts and prospective matched-cost evaluation.
