"""DEMI HEAD x KEY: read-only warm environment routing. No execution authority."""
import json, hashlib, math, re, subprocess, io, zipfile, unittest, sys
from pathlib import Path

OWNER="Hawkar-usls"
SOURCE=OWNER+"/Janus-Demiurge"
RUN=48191293085
SHA="fbd18035cd52913eb4a446dd7aed167e1c6a410e"
PROFILE="key-r1b-cpu-py311-torch251-transformers4483-peft0132-accelerate121-qwen05"
BRANCH="research/key-warm-start-r1"
ART="key-warm-start-r1-receipt"
HEX=re.compile(r"[0-9a-f]{64}")
def route(request, receipt=None):
    base={"schema":"janus.demihead.key_route.v1","requested":request,"authority":False,"dispatch":False,"gs_delta":0,"paid_calls":0}
    if request.get("repository")!=SOURCE or request.get("profile")!=PROFILE or request.get("branch")!=BRANCH:
        return dict(base,decision="COLD_OR_LOCAL_PROBE",reason="CACHE_SCOPE_OR_PROFILE_MISMATCH")
    if not receipt or receipt.get("run")!=RUN or receipt.get("head_sha")!=SHA or receipt.get("status")!="PASS":
        return dict(base,decision="HOLD",reason="NO_VERIFIED_WARM_RECEIPT")
    if not all(receipt.get(k) is True for k in ("cache_hit","offline","identical_fingerprint","archive_verified")):
        return dict(base,decision="HOLD",reason="INCOMPLETE_RECEIPT")
    if not isinstance(receipt.get("archive_sha256"),str) or not HEX.fullmatch(receipt["archive_sha256"]):
        return dict(base,decision="HOLD",reason="MISSING_ARCHIVE_DIGEST")
    cold,warm=receipt.get("seed_seconds"),receipt.get("warm_seconds")
    if receipt.get("seed_cold") is not True or type(cold) is not int or type(warm) is not int or not 0<warm<cold:
        return dict(base,decision="LOCAL_PROBE",reason="NO_MEASURED_SPEED_ADVANTAGE")
    return dict(base,decision="PREFER_LOCAL_WARM_PROBE",reason="VERIFIED_HISTORICAL_ADVANTAGE",historical_saved_seconds=cold-warm,receipt_sha256=receipt["archive_sha256"],availability_now="UNKNOWN",requires_exact_cache_hit=True,cold_fallback_requires_budget=True)
def api(path):
    return subprocess.check_output(["gh","api",path],timeout=45)
def read_live():
    run=json.loads(api(f"/repos/{SOURCE}/actions/runs/{RUN}"))
    if run["head_sha"]!=SHA or run["head_branch"]!=BRANCH:
        return {"status":"HOLD_SOURCE_MISMATCH"}
    if run["status"]!="completed" or run["conclusion"]!="success":
        return {"status":"HOLD_SOURCE_"+run["status"].upper(),"conclusion":run["conclusion"]}
    arts=json.loads(api(f"/repos/{SOURCE}/actions/runs/{RUN}/artifacts"))["artifacts"]
    a=[x for x in arts if x["name"]==ART and x["expired"] is False]
    if len(a)!=1:return {"status":"HOLD_ARTIFACT_MISSING"}
    a=a[0];raw=api(f"/repos/{SOURCE}/actions/artifacts/{a['id']}/zip")
    digest=hashlib.sha256(raw).hexdigest()
    if a.get("digest")!="sha256:"+digest:return {"status":"HOLD_ARCHIVE_DIGEST_MISMATCH"}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist())>2_000_000 or z.testzip() is not None:return {"status":"HOLD_ARCHIVE_INTEGRITY"}
        if z.namelist().count("key-report.json")!=1 or z.namelist().count("warm.json")!=1:return {"status":"HOLD_ARCHIVE_SCHEMA"}
        r=json.loads(z.read("key-report.json"));w=json.loads(z.read("warm.json"))
    if w.get("offline") is not True or hashlib.sha256(json.dumps(w["fingerprint"],sort_keys=True).encode()).hexdigest()!=w.get("sha256"):
        return {"status":"HOLD_WARM_FINGERPRINT"}
    return dict(r,run=RUN,head_sha=SHA,archive_verified=True,archive_sha256=digest,artifact_id=a["id"])
class Tests(unittest.TestCase):
    def req(self):return dict(repository=SOURCE,branch=BRANCH,profile=PROFILE)
    def good(self):return dict(run=RUN,head_sha=SHA,status="PASS",cache_hit=True,offline=True,identical_fingerprint=True,archive_verified=True,archive_sha256="a"*64,seed_cold=True,seed_seconds=120,warm_seconds=20)
    def test_unknown(self):self.assertEqual(route(self.req())["decision"],"HOLD")
    def test_valid(self):
        r=route(self.req(),self.good());self.assertEqual(r["decision"],"PREFER_LOCAL_WARM_PROBE");self.assertEqual(r["historical_saved_seconds"],100);self.assertFalse(r["dispatch"])
    def test_repo_isolation(self):self.assertEqual(route(dict(self.req(),repository=OWNER+"/Demi_Head"),self.good())["decision"],"COLD_OR_LOCAL_PROBE")
    def test_branch_isolation(self):self.assertEqual(route(dict(self.req(),branch="main"),self.good())["decision"],"COLD_OR_LOCAL_PROBE")
    def test_profile_drift(self):self.assertEqual(route(dict(self.req(),profile="other"),self.good())["decision"],"COLD_OR_LOCAL_PROBE")
    def test_false_hit(self):self.assertEqual(route(self.req(),dict(self.good(),cache_hit=False))["decision"],"HOLD")
    def test_wrong_sha(self):self.assertEqual(route(self.req(),dict(self.good(),head_sha="0"*40))["decision"],"HOLD")
    def test_no_gain(self):self.assertEqual(route(self.req(),dict(self.good(),warm_seconds=121))["decision"],"LOCAL_PROBE")
    def test_archive(self):self.assertEqual(route(self.req(),dict(self.good(),archive_verified=False))["decision"],"HOLD")
    def test_availability_unknown(self):self.assertEqual(route(self.req(),self.good())["availability_now"],"UNKNOWN")
if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests);tests=unittest.TextTestRunner(verbosity=2).run(suite)
    assert tests.wasSuccessful()
    try:receipt=read_live()
    except Exception as e:receipt={"status":"HOLD_SOURCE_UNAVAILABLE","error":type(e).__name__}
    result={"tests":{"passed":tests.testsRun,"total":tests.testsRun},"source":receipt,"routing":route(dict(repository=SOURCE,profile=PROFILE,branch=BRANCH),receipt),"scope":"Same-owner read-only evidence; no actual cache access in DemiHead, no dispatch, no current availability proof, no paid calls."}
    Path("key-demihead-report.json").write_text(json.dumps(result,indent=2))
    print("KEY_DEMIHEAD_RESULT",json.dumps(result),flush=True)
