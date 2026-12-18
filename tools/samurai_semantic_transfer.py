"""SAMURAI R1 — read-only cultural-to-engineering reference adapter.
No network, execution authority, native model update, or scientific claim.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "fixtures/samurai/Самурай.json"
BLOB = "ce493919116cc1ffe2cba69d6859d9190c4a5790"
COMMIT = "835c23f7952bbd68f1db98ad0b1a4602f71f4300"
CLASS = "ARCHIVAL_CULTURAL_PHILOSOPHICAL_INTERPRETATION"
ROUTES = {
    "J01": "Memory Cortex", "J02": "Смотрящий / IO",
    "J03": "AURA", "J04": "AUTODIDACT", "J05": "RETINA / SNAP!",
    "J06": "I0 / CHRONOS", "J07": "Meta Registry",
}
CHECKS = {
    "J01": ("preserve_alternatives", "preserve_history"),
    "J02": ("check_common_cause", "distinguish_observation"),
    "J03": ("allow_revision", "require_counterexample_review"),
    "J04": ("retain_limitations", "novel_case_exam"),
    "J05": ("collapse_declared_roots", "require_independent_verification"),
    "J06": ("risk_review", "reversibility_review"),
    "J07": ("preserve_provenance", "preserve_negative_results"),
}

def load_corpus(path: Path = SOURCE) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 200_000:
        raise ValueError("SOURCE_FILE_HOLD")
    data = path.read_bytes()
    git_blob = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\x00" + data).hexdigest()
    if git_blob != BLOB:
        raise ValueError("SOURCE_PIN_HOLD")
    obj = json.loads(data)
    if obj.get("id") != "SAMURAI" or obj.get("classification") != CLASS:
        raise ValueError("SOURCE_CLASS_HOLD")
    entries = obj["janus_optional_analogies"]["entries"]
    if len(entries) != len(ROUTES) or {x["id"]: x["target"] for x in entries} != ROUTES:
        raise ValueError("ROUTE_SET_HOLD")
    if set(obj["languages"]) != {"ru", "en"}:
        raise ValueError("LANGUAGE_HOLD")
    return obj

def propose(case: dict, path: Path = SOURCE) -> dict:
    """Typed case fields are caller assertions, never authenticated evidence."""
    corpus = load_corpus(path)
    allowed = {"route", "observations", "high_risk", "reversible", "counterexample", "conflict", "novel_exam", "explicit_request"}
    if not isinstance(case, dict) or set(case) - allowed or case.get("route") not in ROUTES:
        raise ValueError("CASE_SCHEMA_HOLD")
    for k in allowed - {"route", "observations"}:
        if k in case and type(case[k]) is not bool:
            raise ValueError("CASE_BOOLEAN_HOLD")
    obs = case.get("observations", [])
    if not isinstance(obs, list) or len(obs) > 100:
        raise ValueError("OBSERVATIONS_HOLD")
    seen, roots = set(), set()
    for item in obs:
        if not isinstance(item, dict) or set(item) != {"id", "declared_root"}:
            raise ValueError("OBSERVATION_SCHEMA_HOLD")
        ident, root = item["id"], item["declared_root"]
        if not isinstance(ident, str) or not ident.strip() or ident in seen or len(ident) > 256:
            raise ValueError("OBSERVATION_ID_HOLD")
        if root is not None and (not isinstance(root, str) or not root.strip() or len(root) > 256):
            raise ValueError("ROOT_HOLD")
        seen.add(ident)
        if root is not None:
            roots.add(root)
    route = case["route"]
    entry = next(x for x in corpus["janus_optional_analogies"]["entries"] if x["id"] == route)
    checks = list(CHECKS[route])
    holds = ["ROOT_INDEPENDENCE_UNAUTHENTICATED", "NATIVE_EXAM_PENDING"]
    if case.get("conflict", False):
        holds.append("PRESERVE_CONFLICT")
    if case.get("counterexample", False):
        holds.append("REVIEW_BELIEF_BEFORE_REVISION")
    if route == "J04" and not case.get("novel_exam", False):
        holds.append("NOVEL_EXAM_REQUIRED")
    # Missing risk or reversibility fields are not safe defaults.
    if case.get("high_risk") is not False or case.get("reversible") is not True:
        holds.append("RISK_OR_REVERSIBILITY_REVIEW")
    if not case.get("explicit_request", False):
        holds.append("PREDICTED_INTENT_NOT_AUTHORIZATION")
    return {
        "schema": "janus.demihead.samurai_proposal.v1",
        "status": "ADVISORY_ONLY",
        "route": route,
        "organ": ROUTES[route],
        "principle": {"ru": entry["ru"], "en": entry["en"]},
        "exam": entry["test"],
        "source": {"repository": "Hawkar-usls/janus-meta-registry",
                   "commit": COMMIT, "path": "data/Самурай.json", "blob_sha1": BLOB,
                   "classification": CLASS},
        "required_checks": checks,
        "holds": holds,
        "observation_ids": sorted(seen),
        "declared_roots": sorted(roots),
        "declared_root_count": len(roots),
        "unknown_root_count": sum(x["declared_root"] is None for x in obs),
        "verified_independent_root_count": 0,
        "effect_boundary": {"authority_delta": 0, "automatic_effect": False,
                            "active_memory_write": False, "weight_update": False,
                            "scientific_authority": False},
    }

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, help="Local JSON case; output is stdout only")
    parser.add_argument("--corpus", type=Path, default=SOURCE)
    args = parser.parse_args()
    print(json.dumps(propose(json.loads(args.case.read_text(encoding="utf-8")), args.corpus),
                     ensure_ascii=False, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
