import json
import subprocess
import unittest
from pathlib import Path

class SamuraiExperientialIntelligenceTests(unittest.TestCase):
    def test_core_exam(self):
        root = Path(__file__).resolve().parents[1]
        p = subprocess.run(["node", "tools/samurai_r4_exam.js"], cwd=root, capture_output=True, text=True, check=True)
        r = json.loads(p.stdout)
        self.assertEqual((r["total"], r["passed"], r["failed"]), (71, 71, 0))
        self.assertEqual(r["metrics"]["matching_queries"], r["metrics"]["queries"])
        self.assertFalse(r["native"])

    def test_local_journal_and_r3_oracle(self):
        root = Path(__file__).resolve().parents[1]
        subprocess.run(["node", "tools/samurai_r4_storage_exam.js"], cwd=root, check=True)
