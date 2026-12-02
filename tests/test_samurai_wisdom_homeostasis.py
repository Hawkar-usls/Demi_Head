import json
import subprocess
import unittest
from pathlib import Path

class SamuraiWisdomHomeostasisTests(unittest.TestCase):
    def test_checks(self):
        root = Path(__file__).resolve().parents[1]
        d = json.loads(subprocess.check_output(["node","tools/samurai_wisdom_homeostasis.js","checks"],cwd=root))
        self.assertEqual((d["passed"],d["failed"]),(17,0))
        self.assertEqual(d["native_admission"],"HOLD")

    def test_strategies_match(self):
        root = Path(__file__).resolve().parents[1]
        results = [json.loads(subprocess.check_output(["node","tools/samurai_wisdom_homeostasis.js",m],cwd=root))
                   for m in ("scan","ram","disk","adaptive")]
        self.assertEqual(len({d["digest"] for d in results}),1)
        self.assertEqual({d["queries"] for d in results},{5840})
        self.assertTrue(all(d["lifecycle_cpu_us"] > 0 for d in results))
        # No performance threshold: timing is noisy and R5 did not demonstrate gain.
