import unittest
from spawnch_r1 import calibration,profile,digest,SCHEMA
def row(n,valid=None,status="PASS",false=0):
    return {"population":n,"completed":n,"valid_sat":n if valid is None else valid,"false_sat":false,"status":status}
def prev(n):
    p={"schema":SCHEMA,"profile":profile(),"calibration":{"verified_population":n}}
    p["receipt_sha256"]=digest(p);return p
class SpawnchTests(unittest.TestCase):
    def test_bound(self):
        r=calibration([row(128),row(512)])
        self.assertEqual(r["suggested_population"],256)
        self.assertFalse(r["hardware_limit_reached"])
        self.assertFalse(r["automatic_budget_change"])
    def test_quality_failure(self):
        self.assertEqual(calibration([row(128),row(512,511),row(2048)])["verified_population"],128)
    def test_false_sat(self):
        self.assertEqual(calibration([row(128,false=1)])["suggested_population"],0)
    def test_guard(self):
        self.assertEqual(calibration([row(128,status="TIME_GUARD")])["verified_population"],0)
    def test_regression(self):
        r=calibration([row(128)],prev(512))
        self.assertTrue(r["regression"])
        self.assertEqual(r["suggested_population"],64)
    def test_no_auto_raise(self):
        self.assertEqual(calibration([row(128),row(512)],prev(128))["suggested_population"],64)
    def test_tamper(self):
        p=prev(128);p["calibration"]["verified_population"]=1
        self.assertIsNone(calibration([row(128)],p)["previous_comparable_population"])
    def test_different_profile(self):
        p=prev(128);p["profile"]["cpu_count"]=-1;p["receipt_sha256"]=digest({k:v for k,v in p.items() if k!="receipt_sha256"})
        self.assertIsNone(calibration([row(128)],p)["regression"])
if __name__=="__main__":unittest.main()
