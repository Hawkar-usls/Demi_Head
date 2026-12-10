import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import blueprint_head as bp
import blueprint_monkey as mp


class BlueprintMonkeyTests(unittest.TestCase):
    def setUp(self):
        self.a = bp.compile_intent({"condition":"ready","if_true":"wait","if_false":"hold"})
        self.b = bp.compile_intent({"condition":"ready","if_true":"start","if_false":"hold"})
        self.p = mp.propose(self.a,self.b,bp.digest(self.a))
        self.cases = [{"values":{"ready":True},"expected":["start"]},
                      {"values":{"ready":False},"expected":["hold"]}]

    def test_replay_and_rollback(self):
        self.assertEqual(mp.replay(self.a,self.p),self.b)
        self.assertEqual(mp.rollback(self.b,self.a,self.p),self.a)

    def test_stale_replay_rejected(self):
        with self.assertRaises(ValueError):
            mp.replay(self.b,self.p)

    def test_tamper(self):
        self.p["candidate"]["nodes"][-1]["params"]["text"]="tampered"
        with self.assertRaises(ValueError):
            mp.replay(self.a,self.p)

    def test_paired_gain(self):
        r=mp.compare(self.a,self.p,self.cases)
        self.assertEqual((r["baseline_metric"],r["candidate_metric"],r["retention_losses"]),(1,2,0))
        self.assertTrue(r["rollback_exact"])
        self.assertFalse(r["editor_compiled"])

    def test_regression_measured(self):
        self.cases[0]["expected"]=["wait"]
        self.assertEqual(mp.compare(self.a,self.p,self.cases)["retention_losses"],1)

    def test_no_false_native_admission(self):
        metric=mp.compare(self.a,self.p,self.cases)
        r=mp.review(self.p,{"status":"PASS_STATIC","source_sha256":bp.digest(self.b)},metric)
        self.assertEqual(r["original_evaluation"]["decision"],"HOLD")
        self.assertFalse(r["production_admission"])

    def test_baseline_unchanged(self):
        digest=bp.digest(self.a)
        mp.compare(self.a,self.p,self.cases)
        self.assertEqual(bp.digest(self.a),digest)

    def test_original_evaluator_invoked(self):
        self.assertEqual(mp.evaluate.__module__,"patch_proposal_evaluator")
