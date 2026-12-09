import unittest
from spawnch_elastic_r12 import next_peak,predict,CAP,RSS
class ElasticTests(unittest.TestCase):
    def test_growth(self):self.assertEqual(next_peak(2048,1,.05,10000,.0004,80),(3072,"EXPAND"))
    def test_ceiling(self):self.assertEqual(next_peak(CAP,1,.05,10000,.0004,80),(CAP,"HOLD_EXAM_CAP"))
    def test_pressure(self):self.assertEqual(next_peak(2048,1,.09,10000,.0004,80),(1024,"CONTRACT_LIMIT"))
    def test_quality(self):self.assertEqual(next_peak(2048,.98,.05,10000,.0004,80),(1024,"CONTRACT_LIMIT"))
    def test_rss(self):self.assertEqual(next_peak(2048,1,.05,RSS*.7,.0004,80),(1024,"CONTRACT_LIMIT"))
    def test_rate(self):self.assertEqual(next_peak(2048,1,.05,10000,.002,80),(1024,"CONTRACT_LIMIT"))
    def test_time(self):self.assertEqual(next_peak(2048,1,.05,10000,.0004,1),(2048,"HOLD_TIME"))
    def test_invalid(self):
        with self.assertRaises(ValueError):next_peak(CAP+1,1,.05,10000,.0004,80)
    def test_forecast(self):
        h=[{"active":100,"solver_seconds":.04},{"active":200,"solver_seconds":.08}]
        r=predict(300,h);self.assertAlmostEqual(r["predicted_solver_seconds"],.12)
    def test_forecast_requires_history(self):
        with self.assertRaises(ValueError):predict(100,[])
if __name__=="__main__":unittest.main()
