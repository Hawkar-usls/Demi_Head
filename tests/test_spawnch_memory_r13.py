import unittest
from spawnch_memory_model_r13 import feature,seed,update,inference,fatigue,admission,CAP
def row(n,seconds,phase="EXPAND",cycle=1):
    return {"active":n,"solver_seconds":seconds,"phase":phase,"cycle":cycle,"rss_kib":30000,"cooldown_seconds":.05,"valid_sat":n}
class MemoryTests(unittest.TestCase):
    def test_gradient(self):
        h=[row(128,.04),row(512,.16)]
        x=feature(512,"EXPAND",h[:1]);w=[0.1]*6
        self.assertLess(abs(inference(update(w,x,512,.16),x,512)-.16),abs(inference(w,x,512)-.16))
    def test_deterministic_seed(self):
        h=[row(128,.04),row(512,.16)]
        self.assertEqual(seed(h),seed(h));self.assertEqual(len(seed(h)),6)
    def test_past_only_features(self):
        h=[row(128,.04),row(512,.16)]
        self.assertNotEqual(feature(512,"EXPAND",h[:1]),feature(512,"CONTRACT",h[:1]))
    def test_no_history(self):
        with self.assertRaises(ValueError):seed([])
    def test_fatigue_alert(self):
        self.assertEqual(fatigue([row(CAP,1),row(CAP,1.2,cycle=2)])["status"],"ALERT_REFERENCE")
    def test_matched_load(self):
        self.assertEqual(fatigue([row(CAP,1),row(128,20)])["status"],"NO_THRESHOLD_BREACH_REFERENCE")
    def test_unknown(self):
        self.assertEqual(fatigue([])["status"],"UNKNOWN")
    def test_reject_regression(self):
        self.assertFalse(admission([2],[1])["reference_gain"])
    def test_gain_is_not_release(self):
        r=admission([1],[2]);self.assertTrue(r["reference_gain"]);self.assertEqual(r["production_admission"],"HOLD")
if __name__=="__main__":unittest.main()
