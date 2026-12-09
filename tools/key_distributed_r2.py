"""KEY R2 distributed evidence catalog; local cache scope; no dispatch."""
import hashlib,io,json,subprocess,unittest,zipfile
from pathlib import Path
SOURCES=[
{"repo":"Hawkar-usls/Janus-Demiurge","run":48191293085,"sha":"fbd18035cd52913eb4a446dd7aed167e1c6a410e","branch":"research/key-warm-start-r1","artifact":"key-warm-start-r1-receipt"},
{"repo":"Hawkar-usls/-Terminal-for-Janus","run":48191953505,"sha":"a4c98433cea81b3c8731732474fae214477715b3","branch":"research/key-warm-start-r2","artifact":"key-warm-start-r2-receipt"},
{"repo":"Hawkar-usls/The-Voice-of-Janus","run":48191979008,"sha":"ef86213cd5b3e5f670e7daec0874982ea50eade1","branch":"research/key-warm-start-r2","artifact":"key-warm-start-r2-receipt"}]
LIMIT=9_000_000_000
def api(path):
    return subprocess.check_output(["gh","api",path],timeout=45)
def inspect(s):
    r=json.loads(api(f"/repos/{s['repo']}/actions/runs/{s['run']}"))
    if r["head_sha"]!=s["sha"] or r["head_branch"]!=s["branch"]:return {"status":"HOLD_SOURCE_MISMATCH"}
    if r["status"]!="completed" or r["conclusion"]!="success":return {"status":"HOLD_SOURCE_"+r["status"].upper(),"conclusion":r["conclusion"]}
    a=[x for x in json.loads(api(f"/repos/{s['repo']}/actions/runs/{s['run']}/artifacts"))["artifacts"] if x["name"]==s["artifact"] and not x["expired"]]
    if len(a)!=1:return {"status":"HOLD_ARTIFACT"}
    a=a[0];raw=api(f"/repos/{s['repo']}/actions/artifacts/{a['id']}/zip");h=hashlib.sha256(raw).hexdigest()
    if a.get("digest")!="sha256:"+h:return {"status":"HOLD_ARCHIVE_DIGEST"}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist())>2_000_000 or z.testzip() is not None:return {"status":"HOLD_ARCHIVE_INTEGRITY"}
        if z.namelist().count("warm.json")!=1 or z.namelist().count("key-report.json")!=1:return {"status":"HOLD_ARCHIVE_SCHEMA"}
        w=json.loads(z.read("warm.json"));p=json.loads(z.read("key-report.json"))
    if w.get("offline") is not True or hashlib.sha256(json.dumps(w["fingerprint"],sort_keys=True).encode()).hexdigest()!=w.get("sha256"):return {"status":"HOLD_FINGERPRINT"}
    if s["artifact"].endswith("r2-receipt") and any(p.get(k)!=v for k,v in {"repository":s["repo"],"branch":s["branch"],"head_sha":s["sha"],"run_id":s["run"]}.items()):return {"status":"HOLD_REPORT_BINDING"}
    return dict(p,archive_sha256=h,archive_verified=True,artifact_id=a["id"])
def decision(s,req,p,usage):
    if req!=s["repo"]:return "HOLD_CROSS_REPO"
    if type(usage) is not int or usage<0:return "HOLD_QUOTA_UNKNOWN"
    if usage>LIMIT:return "HOLD_QUOTA"
    if p.get("status")!="PASS" or not all(p.get(k) is True for k in ("cache_hit","offline","identical_fingerprint","archive_verified")):return "HOLD_EVIDENCE"
    c,t=p.get("seed_seconds"),p.get("warm_seconds")
    if p.get("seed_cold") is not True or type(c) is not int or type(t) is not int or not 0<t<c:return "HOLD_GAIN"
    return "PREFER_LOCAL_EXACT_PROBE"
class Tests(unittest.TestCase):
    def setUp(self):
        self.s=SOURCES[0];self.p=dict(status="PASS",cache_hit=True,offline=True,identical_fingerprint=True,archive_verified=True,seed_cold=True,seed_seconds=39,warm_seconds=16)
    def test_good(self):self.assertEqual(decision(self.s,self.s["repo"],self.p,2_000_000_000),"PREFER_LOCAL_EXACT_PROBE")
    def test_cross(self):self.assertEqual(decision(self.s,SOURCES[1]["repo"],self.p,0),"HOLD_CROSS_REPO")
    def test_quota_unknown(self):self.assertEqual(decision(self.s,self.s["repo"],self.p,None),"HOLD_QUOTA_UNKNOWN")
    def test_overage(self):self.assertEqual(decision(self.s,self.s["repo"],self.p,LIMIT+1),"HOLD_QUOTA")
    def test_failed(self):self.assertEqual(decision(self.s,self.s["repo"],dict(self.p,status="FAIL"),0),"HOLD_EVIDENCE")
    def test_archive(self):self.assertEqual(decision(self.s,self.s["repo"],dict(self.p,archive_verified=False),0),"HOLD_EVIDENCE")
    def test_no_gain(self):self.assertEqual(decision(self.s,self.s["repo"],dict(self.p,warm_seconds=40),0),"HOLD_GAIN")
    def test_unmeasured(self):self.assertEqual(decision(self.s,self.s["repo"],dict(self.p,seed_cold=False),0),"HOLD_GAIN")
if __name__=="__main__":
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests));assert t.wasSuccessful()
    rows=[]
    for s in SOURCES:
        try:p=inspect(s)
        except Exception as e:p={"status":"HOLD_SOURCE_UNAVAILABLE","error":type(e).__name__}
        try:u=json.loads(api(f"/repos/{s['repo']}/actions/cache/usage"))["active_caches_size_in_bytes"]
        except Exception:u=None
        rows.append(dict(source=s,receipt=p,usage_bytes=u,decision=decision(s,s["repo"],p,u),availability_now="UNKNOWN",dispatch=False))
    out=dict(schema="janus.key.distributed.r2",tests=t.testsRun,rows=rows,scope="same-owner pinned evidence; no live cache hit or scheduling authority; no cross-repository sharing",gs_delta=0,paid_calls=0)
    Path("key-distributed-report.json").write_text(json.dumps(out,indent=2));print("KEY_DISTRIBUTED_RESULT",json.dumps(out),flush=True)
