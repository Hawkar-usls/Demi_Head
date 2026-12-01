import json
import subprocess
import unittest
from pathlib import Path

class SamuraiAdaptiveWisdomTests(unittest.TestCase):
    def test_reference_exam(self):
        root = Path(__file__).resolve().parents[1]
        p = subprocess.run(["node", "tools/samurai_r3_exam.js"], cwd=root, capture_output=True, text=True, check=True)
        r = json.loads(p.stdout)
        self.assertEqual((r["total"], r["passed"], r["failed"]), (110, 110, 0))
        self.assertFalse(r["independent"])
        self.assertFalse(r["native"])
