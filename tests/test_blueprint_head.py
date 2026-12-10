import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import blueprint_head as bp


class BlueprintHeadTests(unittest.TestCase):
    def setUp(self):
        self.graph = bp.compile_intent({"condition": "ready", "if_true": "go", "if_false": "hold"})

    def test_true(self):
        self.assertEqual(bp.simulate(self.graph, {"ready": True})["output"], ["go"])

    def test_false(self):
        self.assertEqual(bp.simulate(self.graph, {"ready": False})["output"], ["hold"])

    def test_trace_and_claim_ceiling(self):
        r = bp.simulate(self.graph, {"ready": True})
        self.assertEqual(r["trace"], ["start", "branch", "yes"])
        self.assertFalse(r["editor_compiled"])
        self.assertFalse(r["external_effect"])

    def test_inspect(self):
        self.assertEqual(bp.inspect(self.graph)["sha256"], bp.digest(copy.deepcopy(self.graph)))

    def test_type_mismatch(self):
        self.graph["links"][1]["from"] = ["start", "then"]
        with self.assertRaises(ValueError):
            bp.validate(self.graph)

    def test_missing_link(self):
        self.graph["links"].pop()
        with self.assertRaises(ValueError):
            bp.validate(self.graph)

    def test_duplicate(self):
        self.graph["nodes"].append(copy.deepcopy(self.graph["nodes"][0]))
        with self.assertRaises(ValueError):
            bp.validate(self.graph)

    def test_unknown_node(self):
        self.graph["nodes"][0]["kind"] = "ExecutePython"
        with self.assertRaises(ValueError):
            bp.validate(self.graph)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            bp.simulate(self.graph, {"ready": 1})

    def test_no_implicit_intent(self):
        with self.assertRaises(ValueError):
            bp.compile_intent({"instruction": "do something"})

    def test_multiple_sources(self):
        self.graph["links"].append(copy.deepcopy(self.graph["links"][1]))
        with self.assertRaises(ValueError):
            bp.validate(self.graph)

    def test_unreachable_node(self):
        self.graph["nodes"].append({"id": "unused", "kind": "BoolInput", "params": {"name": "x"}})
        with self.assertRaises(ValueError):
            bp.validate(self.graph)
