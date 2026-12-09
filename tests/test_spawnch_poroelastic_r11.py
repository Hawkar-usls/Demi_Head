import math,unittest
from spawnch_poroelastic_r11 import trajectory,relaxation,TIERS,RSS
class PulseTests(unittest.TestCase):
    def test_turnaround(self):
        self.assertEqual([n for _,_,n in trajectory()], [128,512,2048,512,128,512,2048,512,128])
    def test_phase_reversal(self):
        t=trajectory()
        self.assertEqual([p for _,p,n in t if n==TIERS[-1]],["EXPAND","EXPAND"])
        self.assertEqual(t[-1][1],"CONTRACT")
    def test_load_changes_cd(self):
        lo=relaxation(2048,2048,10000,.1,2048,0)
        hi=relaxation(2048,2048,RSS*.8,8,2048,0)
        self.assertGreater(hi["cooldown_seconds"],lo["cooldown_seconds"])
    def test_compression_changes_permeability(self):
        self.assertGreater(relaxation(128,2048,10000,.1,128,0)["permeability_proxy"],relaxation(2048,2048,10000,.1,2048,0)["permeability_proxy"])
    def test_relaxation(self):
        r=relaxation(512,2048,100000,.5,512,.5)
        p=r["pressure_before"]*math.exp(-r["cooldown_seconds"]/r["tau_seconds"])
        self.assertLess(p,r["pressure_before"])
    def test_bounds(self):
        r=relaxation(2048,2048,RSS,1000,2048,1)
        self.assertLessEqual(r["cooldown_seconds"],1.5)
        self.assertGreaterEqual(r["cooldown_seconds"],.05)
    def test_invalid(self):
        with self.assertRaises(ValueError):relaxation(0,2048,1000,1,1,0)
    def test_no_unbounded_cycles(self):
        with self.assertRaises(ValueError):trajectory(cycles=100)
if __name__=="__main__":unittest.main()
