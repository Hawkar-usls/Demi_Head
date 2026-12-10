"""Blueprint graph specialization of the original MonkeyPatcher evaluator."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "probes"))
from patch_proposal_evaluator import evaluate
import blueprint_head as bp


def propose(baseline, candidate, expected_sha):
    old = bp.digest(baseline)
    bp.require(old == expected_sha, "STALE_BASELINE")
    new = bp.digest(candidate)
    bp.require(old != new, "NO_GRAPH_DELTA")
    return {"schema": "janus.blueprint.patch.v1", "baseline_sha256": old,
            "candidate_sha256": new, "patch_class": "typed_blueprint_graph",
            "candidate": deepcopy(candidate)}


def replay(baseline, patch):
    bp.require(bp.digest(baseline) == patch["baseline_sha256"], "STALE_OR_REPLAY")
    candidate = deepcopy(patch["candidate"])
    bp.require(bp.digest(candidate) == patch["candidate_sha256"], "CANDIDATE_TAMPERED")
    return candidate


def rollback(candidate, baseline, patch):
    bp.require(bp.digest(candidate) == patch["candidate_sha256"], "ROLLBACK_TARGET_DRIFT")
    bp.require(bp.digest(baseline) == patch["baseline_sha256"], "ROLLBACK_SOURCE_DRIFT")
    return deepcopy(baseline)


def compare(baseline, patch, cases):
    """Local paired IR execution only; cannot assert external CI provenance."""
    candidate = replay(baseline, patch)
    bp.require(isinstance(cases, list) and 0 < len(cases) <= 256, "CASE_BUDGET")
    rows = []
    for case in cases:
        before = bp.simulate(baseline, case["values"])["output"]
        after = bp.simulate(candidate, case["values"])["output"]
        expected = case["expected"]
        rows.append({"baseline": before, "candidate": after, "expected": expected,
                     "before_pass": before == expected, "after_pass": after == expected})
    losses = sum(r["before_pass"] and not r["after_pass"] for r in rows)
    return {"baseline_sha256": patch["baseline_sha256"],
            "candidate_sha256": patch["candidate_sha256"],
            "baseline_metric": sum(r["before_pass"] for r in rows),
            "candidate_metric": sum(r["after_pass"] for r in rows),
            "direction": "maximize", "metric_name": "paired_ir_case_passes",
            "execution_origin": "local_reference", "retention_losses": losses,
            "rollback_exact": bp.digest(rollback(candidate, baseline, patch)) == bp.digest(baseline),
            "rows": rows, "editor_compiled": False, "production_admission": False}


def review(patch, audit_receipt, metric_receipt, origin="unknown"):
    """Route evidence to the original evaluator; do not self-attest origin or authority."""
    proposal = {k: patch[k] for k in ("baseline_sha256", "candidate_sha256", "patch_class")}
    proposal["origin"] = origin
    result = evaluate(proposal=proposal, audit_receipt=audit_receipt, metric_receipt=metric_receipt)
    # Original evaluator is advisory. A second hard gate blocks production even on PASS.
    return {"original_evaluation": result, "production_admission": False,
            "gs_delta": 0, "native_editor_verified": False,
            "retention_gate": "PASS" if metric_receipt.get("retention_losses") == 0 else "HOLD"}
