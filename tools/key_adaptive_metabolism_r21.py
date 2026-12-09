"""KEY R2.1: demand forecast + budget-constrained retention advice, never deletion."""
import json, math, unittest, urllib.parse
from pathlib import Path
from key_distributed_r2 import SOURCES, inspect, api, LIMIT
KEYS=[
"janus-key-v1b-Linux-X64-3.11.18-a661b3ae869e1eb916c66d50a7eae14e0136d9f78217ebc669e67a51258bfb36",
"janus-key-v2-Linux-X64-3.11.18-0bb16ed91ea8e803b903ac33fce5585c8021c0de7efc298a1863396096a07c7d",
"janus-key-v2-Linux-X64-3.11.18-0bb16ed91ea8e803b903ac33fce5585c8021c0de7efc298a1863396096a07c7d"]
HORIZON=7
def forecast(days):
    # Complete days of genuine, deduplicated, matching-profile workloads, not benchmark jobs.
    if not isinstance(days,list) or len(days)<7:return None
    if any(type(d) is not dict or type(d.get("requests")) is not int or type(d.get("hits")) is not int or not 0<=d["hits"]<=d["requests"] for d in days):return None
    days=days[-14:];n=sum(d["requests"] for d in days);h=sum(d["hits"] for d in days)
    if n==0:return dict(requests=0.0,hit_probability=0.0,days=len(days))
    # Recency weighting; conservative smoothed hit probability.
    weights=[.85**(len(days)-1-i) for i in range(len(days))]
    return dict(requests=HORIZON*sum(w*d["requests"] for w,d in zip(weights,days))/sum(weights),hit_probability=(h+1)/(n+2),days=len(days))
def value(receipt,size,days,existing=True,miss_probe_seconds=2):
    if receipt.get("status")!="PASS" or not all(receipt.get(k) is True for k in ("cache_hit","offline","identical_fingerprint","archive_verified")):return {"decision":"HOLD_EVIDENCE"}
    c,w,s=(receipt.get(k) for k in ("seed_seconds","warm_seconds","save_seconds"))
    if any(type(x) is not int for x in (c,w,s,size)) or not (c>w>0 and s>=0 and size>0):return {"decision":"HOLD_METROLOGY"}
    f=forecast(days)
    if f is None:return {"decision":"HOLD_DEMAND_UNKNOWN","break_even_hits_new":math.floor(s/(c-w))+1,"saved_seconds_per_hit":c-w,"size_bytes":size}
    n,p=f["requests"],f["hit_probability"]
    # Existing cache write cost is sunk. For a new cache include creation cost.
    net=n*(p*(c-w)-(1-p)*miss_probe_seconds)-(0 if existing else s)
    return dict(decision="KEEP_CANDIDATE" if net>0 else "REVIEW_NO_ECONOMIC_GAIN",forecast=f,expected_net_seconds=net,seconds_per_gb=net/(size/1e9),size_bytes=size,existing=existing)
def allocate(candidates,usage,limit=LIMIT):
    # Enumerate exact subsets, never borrow capacity across repositories.
    # Existing candidates are already included in usage; protect unrelated caches.
    if type(usage) is not int or usage<0 or usage>limit or len(candidates)>16:return {"decision":"HOLD_QUOTA"}
    if any(v.get("decision")!="KEEP_CANDIDATE" or type(v.get("size_bytes")) is not int or v["size_bytes"]<=0 or not math.isfinite(v.get("expected_net_seconds",float("nan"))) for v in candidates):return {"decision":"HOLD_CANDIDATE"}
    existing=sum(v["size_bytes"] for v in candidates if v["existing"])
    if existing>usage:return {"decision":"HOLD_ACCOUNTING"}
    # Advisory only: all existing caches occupy quota until independently authorized deletion.
    free=limit-usage;best=(-1,())
    for mask in range(1<<len(candidates)):
        subset=tuple(i for i,v in enumerate(candidates) if mask>>i&1)
        cost=sum(candidates[i]["size_bytes"] for i in subset if not candidates[i]["existing"])
        if cost<=free:
            gain=sum(candidates[i]["expected_net_seconds"] for i in subset)
            if gain>best[0]:best=(gain,subset)
    return dict(decision="ADVISORY_ONLY",selected=list(best[1]),expected_net_seconds=best[0],free_bytes=free,delete=False,dispatch=False)
def inventory(source,key):
    path=f"/repos/{source['repo']}/actions/caches?"+urllib.parse.urlencode({"key":key,"ref":"refs/heads/"+source["branch"],"per_page":100})
    res=json.loads(api(path))
    matches=[x for x in res["actions_caches"] if x["key"]==key and x["ref"]=="refs/heads/"+source["branch"]]
    if len(matches)!=1:return None
    x=matches[0]
    return {k:x.get(k) for k in ("id","key","ref","size_in_bytes","created_at","last_accessed_at","version")}
class Tests(unittest.TestCase):
    def setUp(self):
        self.p=dict(status="PASS",cache_hit=True,offline=True,identical_fingerprint=True,archive_verified=True,seed_seconds=39,warm_seconds=16,save_seconds=6)
    def days(self,n,h):return [dict(requests=n,hits=h) for _ in range(7)]
    def test_unknown(self):self.assertEqual(value(self.p,10**9,[])["decision"],"HOLD_DEMAND_UNKNOWN")
    def test_zero(self):self.assertEqual(value(self.p,10**9,self.days(0,0))["decision"],"REVIEW_NO_ECONOMIC_GAIN")
    def test_hot(self):self.assertEqual(value(self.p,10**9,self.days(10,9))["decision"],"KEEP_CANDIDATE")
    def test_bad_hit(self):self.assertEqual(value(self.p,10**9,self.days(10,0))["decision"],"REVIEW_NO_ECONOMIC_GAIN")
    def test_invalid(self):self.assertIsNone(forecast(self.days(1,2)))
    def test_unverified(self):self.assertEqual(value(dict(self.p,archive_verified=False),10**9,self.days(10,9))["decision"],"HOLD_EVIDENCE")
    def test_quota(self):self.assertEqual(allocate([],LIMIT+1)["decision"],"HOLD_QUOTA")
    def test_unknown_quota(self):self.assertEqual(allocate([],None)["decision"],"HOLD_QUOTA")
    def test_no_double_count(self):
        v=value(self.p,10**9,self.days(10,9));r=allocate([v],LIMIT);self.assertEqual(r["selected"],[0]);self.assertFalse(r["delete"])
    def test_knapsack(self):
        a=dict(value(self.p,2*10**9,self.days(10,9),False),expected_net_seconds=100)
        b=dict(value(self.p,10**9,self.days(10,9),False),expected_net_seconds=70)
        r=allocate([a,b],LIMIT-10**9);self.assertEqual(r["selected"],[1])
    def test_sunk_cost(self):
        self.assertAlmostEqual(value(self.p,10**9,self.days(1,1))["expected_net_seconds"]-value(self.p,10**9,self.days(1,1),False)["expected_net_seconds"],6)
    def test_no_evict_for_new(self):
        a=value(self.p,10**9,self.days(10,9));b=value(self.p,10**9,self.days(10,9),False);self.assertEqual(allocate([a,b],LIMIT)["selected"],[0])
def synthetic_backtest():
    # Transparent stress cases, not live observations or proof of learned TACHYON weights.
    traces={"hot":([8]*14,[7]*14),"cold":([0]*14,[0]*14),"growing":([1]*7+[6]*7,[1]*7+[5]*7),"cooling":([6]*7+[0]*7,[5]*7+[0]*7)}
    results=[]
    for name,(n,h) in traces.items():
        train=[dict(requests=a,hits=b) for a,b in zip(n[:7],h[:7])]
        f=forecast(train);actual=sum(n[7:]);baseline=sum(n[:7])
        results.append(dict(trace=name,predicted_requests=f["requests"],actual_requests=actual,abs_error=abs(f["requests"]-actual),last_week_baseline_error=abs(baseline-actual)))
    return results
if __name__=="__main__":
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests));assert t.wasSuccessful()
    rows=[]
    for source,key in zip(SOURCES,KEYS):
        try:p=inspect(source)
        except Exception as e:p={"status":"HOLD_SOURCE_UNAVAILABLE","error":type(e).__name__}
        try:u=json.loads(api(f"/repos/{source['repo']}/actions/cache/usage"))["active_caches_size_in_bytes"];entry=inventory(source,key)
        except Exception:u=None;entry=None
        # Pilot hits are deliberately excluded from production demand. No collector
        # has yet proven seven complete days of workload-level hit/miss telemetry.
        v=value(p,entry["size_in_bytes"],[]) if entry else {"decision":"HOLD_CACHE_INVENTORY"}
        if type(u) is not int or u>LIMIT:v=dict(v,quota_gate="HOLD")
        else:v=dict(v,quota_gate="PASS")
        rows.append(dict(source=source,receipt=p,inventory=entry,usage_bytes=u,assessment=v,demand_days_verified=0,availability_on_next_runner="UNKNOWN",dispatch=False,delete=False))
    out=dict(schema="janus.key.adaptive_metabolism.r21",tests=t.testsRun,rows=rows,synthetic_backtest=synthetic_backtest(),horizon_days=HORIZON,role_bindings={"KEY":"evidence and cache metrology","DEMI_HEAD":"read-only advisory","TACHYON":"local demand forecast prototype, original predictor not invoked","ROWAN":"local quota policy, original module not invoked"},scope="no proven production demand, no live dispatch, no deletion, no paid API, no model training",gs_delta=0)
    Path("key-metabolism-report.json").write_text(json.dumps(out,indent=2));print("KEY_METABOLISM_RESULT",json.dumps(out),flush=True)
