import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


def load_cold():
    torch = types.ModuleType("torch")
    torch.no_grad = lambda: lambda function: function
    torch.nn = types.ModuleType("torch.nn")
    torch.nn.functional = types.ModuleType("torch.nn.functional")
    modules = {"torch": torch, "torch.nn": torch.nn, "torch.nn.functional": torch.nn.functional}
    spec = importlib.util.spec_from_file_location(
        "blueprint_genetic_cold", Path(__file__).resolve().parents[1] / "tools/blueprint_genetic_cold.py"
    )
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


cold = load_cold()


class DevelopmentDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"id": "family:1:0", "group": "development", "prompt": "fact\nA: yes\nB: no\nChoice:", "label": 0},
            {"id": "family:1:1", "group": "development", "prompt": "fact\nA: no\nB: yes\nChoice:", "label": 1},
        ]

    def test_paired_statistics_and_raw_scores(self):
        result = cold.development_diagnostics(self.rows, [[3, 1], [1, 4]])
        self.assertEqual(result["confusion_label_by_prediction"], [[1, 0], [0, 1]])
        self.assertEqual(result["both_correct_pairs"], 1)
        self.assertEqual(result["reversal_equivariant_pairs"], 1)
        self.assertEqual(result["cases"][1]["margin_a_minus_b"], -3)
        self.assertEqual(result["admission"], "HOLD")

    def test_constant_prediction_and_ties_are_not_equivariance(self):
        result = cold.development_diagnostics(self.rows, [[1, 1], [2, 1]])
        self.assertEqual(result["predicted_a"], 2)
        self.assertEqual(result["pairs_with_ties"], 1)
        self.assertEqual(result["reversal_equivariant_pairs"], 0)
        self.assertEqual(result["both_correct_pairs"], 0)

    def test_rejects_non_development_and_malformed_pairs(self):
        for rows, scores in (
            ([dict(self.rows[0], group="held_instance"), self.rows[1]], [[1, 0], [0, 1]]),
            ([self.rows[0]], [[1, 0]]),
            ([self.rows[0], self.rows[0]], [[1, 0], [0, 1]]),
            ([self.rows[0], dict(self.rows[1], label=0)], [[1, 0], [0, 1]]),
            ([self.rows[0], dict(self.rows[1], prompt="other\nA: no\nB: yes\nChoice:")], [[1, 0], [0, 1]]),
            (self.rows, [[float("nan"), 0], [0, 1]]),
            (self.rows, [[1, 0]]),
        ):
            with self.subTest(rows=rows, scores=scores), self.assertRaises(ValueError):
                cold.development_diagnostics(rows, scores)


if __name__ == "__main__":
    unittest.main()
