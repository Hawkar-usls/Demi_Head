"""Train a small relational graph network on existing Blueprint reference fixtures.
No production or Unreal claims. Controlled edge swaps are explicitly synthetic interventions.
"""
import argparse
import ast
import hashlib
import json
import os
import random
import sys
import time
from copy import deepcopy
from pathlib import Path

import torch
from torch import nn
import blueprint_head as bp
import blueprint_monkey as mp

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("BeginPlay", "BoolInput", "Branch", "PrintString")
REL = ("then", "value", "true", "false")
SEED = 41


def hash_file(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(p, data):
    p.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


def dataset():
    # Exact fixtures from the already-existing reference implementation.
    # Source files disjoint, but the graph topology family is shared.
    paths = ["tests/test_blueprint_head.py", "tests/test_blueprint_monkey.py"]
    train = []
    for name in paths:
        path = ROOT / name
        for n in ast.walk(ast.parse(path.read_text())):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "compile_intent" and len(n.args) == 1:
                try:
                    intent = ast.literal_eval(n.args[0])
                    graph = bp.compile_intent(intent)
                except (ValueError, TypeError, SyntaxError):
                    continue
                train.append({"source": name, "line": n.lineno, "graph": graph, "source_sha256": hash_file(path)})
    path = ROOT / "examples/blueprint_intent.json"
    held = [{"source": str(path.relative_to(ROOT)), "graph": bp.compile_intent(json.loads(path.read_text())), "source_sha256": hash_file(path)}]
    assert len(train) >= 2
    assert not {bp.digest(x["graph"]) for x in train} & {bp.digest(x["graph"]) for x in held}
    return {"train": train, "held_instance": held, "scope": "REFERENCE_FIXTURES_SAME_TOPOLOGY_CONTROLLED_SWAPS"}


def swapped(graph):
    g = deepcopy(graph)
    branch = [x for x in g["links"] if x["from"][0] == "branch" and x["from"][1] in ("true", "false")]
    assert len(branch) == 2
    branch[0]["to"], branch[1]["to"] = branch[1]["to"], branch[0]["to"]
    bp.validate(g)
    return g


def pairs(items):
    out = []
    for item in items:
        original = item["graph"]
        name = next(n["params"]["name"] for n in original["nodes"] if n["kind"] == "BoolInput")
        for value in (False, True):
            values = {name: value}
            desired = bp.simulate(original, values)["output"]
            altered = swapped(original)
            if bp.simulate(altered, values)["output"] == desired:
                continue
            for candidates in ((original, altered), (altered, original)):
                label = [int(bp.simulate(g, values)["output"] == desired) for g in candidates]
                assert sum(label) == 1
                out.append((candidates, values, desired, label.index(1)))
    return out


def encode(graph, values, target):
    # No node IDs, literal texts, or graph hash passed to model.
    # Target equality is a task-conditioned input, not an execution trace or label.
    nodes = graph["nodes"]
    idx = {n["id"]: i for i, n in enumerate(nodes)}
    x = torch.zeros(len(nodes), 6)
    for i, n in enumerate(nodes):
        x[i, KINDS.index(n["kind"])] = 1
        if n["kind"] == "BoolInput":
            x[i, 4] = float(values[n["params"]["name"]])
        if n["kind"] == "PrintString":
            x[i, 5] = float([n["params"]["text"]] == target)
    adj = torch.zeros(len(REL), len(nodes), len(nodes))
    for e in graph["links"]:
        a, b = e["from"], e["to"]
        adj[REL.index(a[1]), idx[b[0]], idx[a[0]]] = 1
    return x, adj


class GraphNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.input = nn.Linear(6, 16)
        self.self_layers = nn.ModuleList(nn.Linear(16, 16) for _ in range(3))
        self.rel_layers = nn.ModuleList(nn.ModuleList(nn.Linear(16, 16, bias=False) for _ in REL) for _ in range(3))
        self.head = nn.Sequential(nn.Linear(16, 16), nn.Tanh(), nn.Linear(16, 1))

    def forward(self, graph, values, target):
        x, a = encode(graph, values, target)
        h = self.input(x).tanh()
        for own, rel in zip(self.self_layers, self.rel_layers):
            h = (own(h) + sum(layer(a[i] @ h) for i, layer in enumerate(rel))).tanh()
        return self.head(h.mean(0)).squeeze()


def scores(model, row):
    candidates, values, target, _ = row
    return torch.stack([model(g, values, target) for g in candidates])


def assess(model, rows):
    with torch.no_grad():
        flags = [int(scores(model, row).argmax().item() == row[-1]) for row in rows]
    return {"correct": sum(flags), "total": len(rows), "per_case": flags}


def symbolic(rows):
    return sum(int(bp.simulate(row[0][row[-1]], row[1])["output"] == row[2]) for row in rows)


def seed():
    random.seed(SEED)
    torch.manual_seed(SEED)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)


def train(out):
    seed()
    start = time.monotonic()
    out.mkdir(parents=True, exist_ok=True)
    manifest = dataset()
    write(out / "manifest.json", manifest)
    training = pairs(manifest["train"])
    held = pairs(manifest["held_instance"])
    assert training and held
    model = GraphNet()
    torch.save(model.state_dict(), out / "parent.pt")
    before = assess(model, held)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.015)
    losses = []
    for _ in range(120):
        optimizer.zero_grad()
        loss = torch.stack([nn.functional.cross_entropy(scores(model, row).unsqueeze(0), torch.tensor([row[-1]])) for row in training]).mean()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
    torch.save(model.state_dict(), out / "candidate.pt")
    after = assess(model, held)
    training_result = assess(model, training)
    old = sum(a and not b for a, b in zip(before["per_case"], after["per_case"]))
    report = {"schema": "janus.blueprint.visual_learning.r12.v1", "seed": SEED,
              "source_commit": os.environ.get("GITHUB_SHA"), "run_id": os.environ.get("GITHUB_RUN_ID"),
              "parent_sha256": hash_file(out / "parent.pt"), "candidate_sha256": hash_file(out / "candidate.pt"),
              "manifest_sha256": hash_file(out / "manifest.json"), "parameter_count": sum(p.numel() for p in model.parameters()),
              "changed_parameters": sum(int((v != torch.load(out / "parent.pt", weights_only=True)[k]).sum()) for k,v in model.state_dict().items()),
              "optimizer_steps": 120, "loss_first": losses[0], "loss_last": losses[-1],
              "train": training_result, "held_before": before, "held_after": after,
              "symbolic_held_correct": symbolic(held), "held_parent_correct_lost": old,
              "wall_seconds": time.monotonic() - start,
              "scope": manifest["scope"], "family_disjoint": False, "native_editor_verified": False,
              "live_organ_transfer_verified": False, "prior_native_neural_retention_verified": False,
              "production_admission": False, "gs_delta": 0}
    assert report["changed_parameters"] > 0
    write(out / "report.json", report)


def verify(out, journal_path):
    seed()
    report = json.loads((out / "report.json").read_text())
    for f, k in (("parent.pt", "parent_sha256"), ("candidate.pt", "candidate_sha256"), ("manifest.json", "manifest_sha256")):
        assert hash_file(out / f) == report[k]
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest == dataset()
    rows = pairs(manifest["held_instance"])
    model = GraphNet()
    model.load_state_dict(torch.load(out / "parent.pt", weights_only=True))
    before = assess(model, rows)
    model.load_state_dict(torch.load(out / "candidate.pt", weights_only=True))
    after = assess(model, rows)
    assert before == report["held_before"] and after == report["held_after"]
    assert symbolic(rows) == report["symbolic_held_correct"]
    sys.path.insert(0, str(journal_path.resolve()))
    import janus_autodidact_method_memory as memory
    raw = {"source": {"repository": "Hawkar-usls/Demi_Head", "commit": report["source_commit"], "path": "report.json", "blob": memory.gitblob((out / "report.json").read_bytes())},
           "run": str(report["run_id"]), "scope": report["scope"], "method": "RELATIONAL_GRAPH_NET_ADAMW",
           "skill": "conditional_graph_repair_ranking", "model_family": "GNN16",
           "parent": report["parent_sha256"], "candidate": report["candidate_sha256"],
           "measurements": {"class_deltas": memory.paired_metrics({"held":before},{"held":after}),
                            "symbolic_correct": report["symbolic_held_correct"], "parent_correct_lost": report["held_parent_correct_lost"]},
           "cost": memory.costs(wall_seconds=report["wall_seconds"], gradient_evaluations=120, optimizer_updates=120),
           "decision": "HOLD", "decision_reason": "same topology instance test only; no native or independent organ transfer"}
    journal, added = memory.append([], raw)
    assert added and memory.verify_chain(journal)
    assert memory.append(journal, raw)[1] is False
    write(out / "autodidact_journal.json", journal)
    write(out / "verification.json", {"reloaded_exact_scores": True, "journal_head": memory.verify_chain(journal), "scientific_admission": "HOLD", "gs_delta": 0})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["train", "verify"])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--journal-path", type=Path)
    a = p.parse_args()
    if a.mode == "train":
        train(a.out)
    else:
        verify(a.out, a.journal_path)
