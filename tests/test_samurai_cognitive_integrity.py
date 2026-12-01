import json
import subprocess
import unittest
from pathlib import Path

class SamuraiCognitiveIntegrityTests(unittest.TestCase):
    def test_reference_exam(self):
        root = Path(__file__).resolve().parents[1]
        p = subprocess.run(["node", "tools/samurai_r2_exam.js"], cwd=root, capture_output=True, text=True, check=True)
        r = json.loads(p.stdout)
        self.assertEqual(r["total"], 250)
        self.assertEqual(r["passed"], 250)
        self.assertEqual(r["failed"], 0)
        self.assertFalse(r["independent_holdout"])
        self.assertFalse(r["native_exam"])
