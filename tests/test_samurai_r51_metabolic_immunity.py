import json
import subprocess
import sys
import unittest
from pathlib import Path

class SamuraiR51Tests(unittest.TestCase):
    def test_local_reference_protocol(self):
        root = Path(__file__).resolve().parents[1]
        r = json.loads(subprocess.check_output(
            [sys.executable, "tools/samurai_r51_metabolic_immunity.py"], cwd=root))
        self.assertEqual(r["checks"], 125)
        self.assertEqual(len(r["runs"]), 12)
        self.assertEqual({x["count"] for x in r["runs"]}, {3750})
        self.assertEqual(len({x["digest"] for x in r["runs"]}), 1)
        self.assertTrue(all(x["policy_loaded"] for x in r["runs"] if x["mode"] == "reuse"))
        self.assertEqual(r["native_admission"], "HOLD")
        self.assertFalse(r["independent_holdout"])
        # No performance gate on a shared CI runner.
