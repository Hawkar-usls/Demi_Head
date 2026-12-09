import json,pathlib,subprocess,unittest
from spawnch_rubicon_adaptation_r15 import gate,N,STAGES
ROOT=pathlib.Path(__file__).resolve().parents[1]
def arm():
    n=sum(STAGES)
    return dict(work=n,outcomes=[1]*n,valid=n,false_sat=0,uuid_retention=N,rows=[{"pressure_after":.04}],seconds=10,peak_rss_kib=100000)
def request():
    return dict(schema="janus.spawnch.optimization.request.r15",cycle=1,evidence_sha256="a"*64,peak_rss_kib=95000,rss_checks=0,tried=[],production_admission="HOLD",authority_delta=0)
def compile_request(r):
    p=subprocess.run(["node",str(ROOT/"tools/rubicon_spawnch_r15.cjs")],input=json.dumps(r),text=True,capture_output=True,check=True)
    return json.loads(p.stdout)
class LoopTests(unittest.TestCase):
    def test_actual_rubicon_queue(self):
        r=compile_request(request());self.assertEqual(r["status"],"REVIEW_QUEUE_ONLY");self.assertEqual(r["queue"][0]["template"],"GC_AFTER_CONTRACTION")
    def test_next_template(self):
        r=compile_request(dict(request(),cycle=2,tried=["GC_AFTER_CONTRACTION"],rss_checks=100))
        self.assertEqual(r["queue"][0]["template"],"REUSE_RSS_HANDLE")
    def test_no_authority(self):self.assertEqual(compile_request(dict(request(),authority_delta=1))["status"],"HOLD")
    def test_no_unknown_template(self):self.assertEqual(compile_request(dict(request(),tried=["shell"]))["status"],"HOLD")
    def test_gain(self):self.assertTrue(gate(arm(),dict(arm(),seconds=9))["accepted_reference"])
    def test_no_gain(self):self.assertFalse(gate(arm(),arm())["accepted_reference"])
    def test_memory_gain(self):self.assertTrue(gate(arm(),dict(arm(),peak_rss_kib=90000))["accepted_reference"])
    def test_regression(self):
        c=dict(arm(),seconds=8);c["outcomes"][0]=0;c["valid"]-=1
        self.assertFalse(gate(arm(),c)["accepted_reference"])
    def test_pressure(self):self.assertFalse(gate(arm(),dict(arm(),seconds=8,rows=[{"pressure_after":.1}]))["accepted_reference"])
    def test_no_release(self):self.assertEqual(gate(arm(),dict(arm(),seconds=8))["production_admission"],"HOLD")
if __name__=="__main__":unittest.main()
