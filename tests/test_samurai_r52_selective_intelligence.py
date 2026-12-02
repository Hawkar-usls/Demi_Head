import json
import subprocess
import sys
import unittest
from pathlib import Path

class SamuraiR52Tests(unittest.TestCase):
    def test_resident_parity(self):
        root = Path(__file__).resolve().parents[1]
        r = json.loads(subprocess.check_output([sys.executable, "tools/samurai_r52_selective_intelligence.py", "--count", "120", "--repeats", "1"], cwd=root))
        self.assertEqual(r["checks"], 374)
        self.assertEqual(len(r["runs"]), 4)
        self.assertEqual(len({x["digest"] for x in r["runs"]}), 1)
        self.assertEqual({x["snapshots"] for x in r["runs"]}, {120})
        self.assertEqual(r["native_admission"], "HOLD")
        self.assertFalse(r["independent"])
        # Shared runner timing is descriptive; no speed-based CI assertion.
