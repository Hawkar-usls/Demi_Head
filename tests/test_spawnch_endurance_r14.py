import unittest
from spawnch_adaptive_endurance_r14 import decide,verify_body,canon,sha
def pair():
    return dict(candidate_seconds=9,baseline_seconds=10,lost_solutions=0,candidate_false_sat=0,candidate_valid=100,baseline_valid=100,work=100,candidate_peak_rss_kib=105,baseline_peak_rss_kib=100,candidate_relaxed=True)
class EnduranceTests(unittest.TestCase):
    def test_gain(self):self.assertTrue(decide([pair(),pair()])["reference_candidate"])
    def test_no_gain(self):self.assertFalse(decide([pair(),dict(pair(),candidate_seconds=9.6)])["reference_candidate"])
    def test_loss(self):self.assertFalse(decide([pair(),dict(pair(),lost_solutions=1)])["reference_candidate"])
    def test_false_sat(self):self.assertFalse(decide([pair(),dict(pair(),candidate_false_sat=1)])["reference_candidate"])
    def test_memory(self):self.assertFalse(decide([pair(),dict(pair(),candidate_peak_rss_kib=111)])["reference_candidate"])
    def test_relaxation(self):self.assertFalse(decide([pair(),dict(pair(),candidate_relaxed=False)])["reference_candidate"])
    def test_quality(self):self.assertFalse(decide([pair(),dict(pair(),candidate_valid=98,baseline_valid=98)])["reference_candidate"])
    def test_replication(self):
        with self.assertRaises(ValueError):decide([pair()])
    def test_hold(self):self.assertEqual(decide([pair(),pair()])["production_admission"],"HOLD")
    def test_integrity(self):
        d={"n":1};h=sha(canon(d));d["sha"]=h;verify_body(d,"sha",h);d["n"]=2
        with self.assertRaises(ValueError):verify_body(d,"sha",h)
if __name__=="__main__":unittest.main()
