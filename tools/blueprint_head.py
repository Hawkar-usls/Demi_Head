"""Bounded Blueprint-inspired graph IR. No Unreal Editor or external effects."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "janus.demihead.blueprint.ir.v1"
# Each entry: input pins, output pins. Exact types; no implicit coercion.
PINS = {
    "BeginPlay": ({}, {"then": "exec"}),
    "BoolInput": ({}, {"value": "bool"}),
    "Branch": ({"exec": "exec", "condition": "bool"},
               {"true": "exec", "false": "exec"}),
    "PrintString": ({"exec": "exec"}, {}),
}
MAX_NODES = 128


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(graph):
    require(isinstance(graph, dict) and set(graph) == {"schema", "nodes", "links"}
            and graph["schema"] == SCHEMA, "invalid graph envelope")
    nodes, links = graph["nodes"], graph["links"]
    require(isinstance(nodes, list) and 0 < len(nodes) <= MAX_NODES
            and isinstance(links, list) and len(links) <= 256, "graph budget")
    by_id = {}
    for node in nodes:
        require(isinstance(node, dict) and set(node) == {"id", "kind", "params"},
                "invalid node")
        ident, kind, params = node["id"], node["kind"], node["params"]
        require(isinstance(ident, str) and 0 < len(ident) <= 64
                and ident not in by_id, "invalid or duplicate id")
        require(isinstance(kind, str) and kind in PINS and isinstance(params, dict),
                "unsupported node")
        if kind == "PrintString":
            require(set(params) == {"text"} and isinstance(params["text"], str)
                    and len(params["text"]) <= 1024, "invalid text")
        elif kind == "BoolInput":
            require(set(params) == {"name"} and isinstance(params["name"], str)
                    and 0 < len(params["name"]) <= 64, "invalid input")
        else:
            require(not params, "unexpected parameters")
        by_id[ident] = node
    entries = [i for i, n in by_id.items() if n["kind"] == "BeginPlay"]
    require(len(entries) == 1, "exactly one entry required")
    incoming, outgoing = {}, {}
    for link in links:
        require(isinstance(link, dict) and set(link) == {"from", "to"}, "invalid link")
        a, b = link["from"], link["to"]
        require(all(isinstance(p, list) and len(p) == 2
                    and all(isinstance(x, str) for x in p) for p in (a, b)), "invalid endpoint")
        require(a[0] in by_id and b[0] in by_id, "unknown node")
        src = PINS[by_id[a[0]]["kind"]][1].get(a[1])
        dst = PINS[by_id[b[0]]["kind"]][0].get(b[1])
        require(src is not None and src == dst, "pin direction or type mismatch")
        a, b = tuple(a), tuple(b)
        require(b not in incoming, "multiple input sources")
        require(src != "exec" or a not in outgoing, "ambiguous execution fan-out")
        incoming[b] = a
        if src == "exec":
            outgoing[a] = b
    for ident, node in by_id.items():
        ins, outs = PINS[node["kind"]]
        require(all((ident, pin) in incoming for pin in ins), "unconnected required input")
        require(all((ident, pin) in outgoing for pin, typ in outs.items()
                    if typ == "exec"), "unconnected execution output")
        if node["kind"] == "BoolInput":
            require((ident, "value") in incoming.values(), "unused data node")
    seen, active = set(), set()

    def visit(ident):
        require(ident not in active, "execution cycle")
        if ident in seen:
            return
        active.add(ident)
        for (source, _), (dest, _) in outgoing.items():
            if source == ident:
                visit(dest)
        active.remove(ident)
        seen.add(ident)

    visit(entries[0])
    require(seen == {i for i, n in by_id.items() if n["kind"] != "BoolInput"},
            "unreachable execution node")
    return by_id, entries[0], incoming, outgoing


def digest(graph):
    validate(graph)
    # Stable content identity, not a signature or proof of execution.
    return hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def compile_intent(intent):
    """Compile a structured conditional-print request; not free-text NL inference."""
    require(isinstance(intent, dict) and set(intent) == {"condition", "if_true", "if_false"},
            "unsupported intent")
    def node(i, kind, **params):
        return {"id": i, "kind": kind, "params": params}
    def link(a, ap, b, bp):
        return {"from": [a, ap], "to": [b, bp]}
    graph = {"schema": SCHEMA, "nodes": [
        node("start", "BeginPlay"), node("input", "BoolInput", name=intent["condition"]),
        node("branch", "Branch"), node("yes", "PrintString", text=intent["if_true"]),
        node("no", "PrintString", text=intent["if_false"])],
        "links": [link("start", "then", "branch", "exec"),
                  link("input", "value", "branch", "condition"),
                  link("branch", "true", "yes", "exec"),
                  link("branch", "false", "no", "exec")]}
    validate(graph)
    return graph


def inspect(graph):
    nodes, entry, incoming, outgoing = validate(graph)
    return {"schema": SCHEMA, "entry": entry,
            "nodes": list(nodes.values()), "links": graph["links"],
            "sha256": digest(graph), "editor_compiled": False}


def simulate(graph, values):
    nodes, current, incoming, outgoing = validate(graph)
    names = {n["params"]["name"] for n in nodes.values() if n["kind"] == "BoolInput"}
    require(isinstance(values, dict) and set(values) == names
            and all(type(v) is bool for v in values.values()), "invalid runtime inputs")
    trace, output = [], []
    while True:
        trace.append(current)
        n = nodes[current]
        if n["kind"] == "PrintString":
            output.append(n["params"]["text"])
            break
        if n["kind"] == "BeginPlay":
            port = "then"
        else:
            source, _ = incoming[(current, "condition")]
            port = "true" if values[nodes[source]["params"]["name"]] else "false"
        current = outgoing[(current, port)][0]
    return {"graph_sha256": digest(graph), "trace": trace, "output": output,
            "runtime": "LOCAL_IR_SIMULATOR", "editor_compiled": False,
            "external_effect": False, "authority_delta": 0}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["compile", "inspect", "simulate"])
    p.add_argument("json_file", type=Path)
    p.add_argument("--values", default="{}")
    args = p.parse_args()
    data = json.loads(args.json_file.read_text(encoding="utf-8"))
    if args.action == "compile":
        result = compile_intent(data)
    elif args.action == "inspect":
        result = inspect(data)
    else:
        result = simulate(data, json.loads(args.values))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
