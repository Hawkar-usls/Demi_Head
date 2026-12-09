"""NIMB R3 append-only allocation proposal, using current GitHub evidence; no cache deletion."""
import json, hashlib, os, re, datetime, pathlib, urllib.request
from urllib.error import HTTPError
OUT=pathlib.Path("nimb-circulation-r3");OUT.mkdir(exist_ok=True)
CAT="909123c971ff1c1956bd35e57cb2b12f36d7f41a"
SOURCE="Hawkar-usls/Janus-Demiurge"
NAMES=("payload-pair.json","first/latest.json","first/latest-receipt.json","final/latest.json","final/latest-receipt.json")
CAP=128*1024*1024
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return hashlib.sha256(canon(x)).hexdigest()
def req(v,msg):
    if not v:raise ValueError(msg)
def read(url,limit=15_000_000,auth=False):
    h={"User-Agent":"JANUS-NIMB-R3"}
    if auth:
        req(url.startswith("https://api.github.com/"),"HOST")
        h.update(Authorization="Bearer "+os.environ["GH_TOKEN"],Accept="application/vnd.github+json")
    with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=20) as f:raw=f.read(limit+1)
    req(0<len(raw)<=limit,"RESPONSE_BOUND");return raw
def api(path):return json.loads(read("https://api.github.com/"+path,auth=True))
def allocate(old,discovered,quota):
    pairs=[dict(x) for x in old["pairs"]]; used={r:0 for r in old["repos"]}
    for p in pairs:
        for r in (p["primary"],p["replica"]):used[r]+=p["bytes"]
    byid={p["id"]:p for p in discovered}
    req(len(byid)==len(discovered),"DUPLICATE")
    for p in pairs:
        req(p["id"] in byid and all(byid[p["id"]][k]==p[k] for k in ("files","bytes")),"HISTORICAL_MUTATION_OR_MISSING")
    pending=[];new=[]
    known={p["id"] for p in pairs}
    for p in sorted(discovered,key=lambda x:tuple(map(int,x["id"].split("/")))):
        if p["id"] in known:continue
        # Unknown budget cannot grant placement. Two different repositories, stable old assignments.
        choices=sorted((r for r in used if quota.get(r) is not None and used[r]+p["bytes"]<=CAP and quota[r]+used[r]+p["bytes"]+1048576<=9_000_000_000),key=lambda r:(used[r],quota[r],r))
        if len(choices)<2:pending.append({"id":p["id"],"reason":"INSUFFICIENT_CONFIRMED_FREE_CAPACITY"});continue
        a,b=choices[:2];item={**p,"primary":a,"replica":b};pairs.append(item);new.append(item)
        used[a]+=p["bytes"];used[b]+=p["bytes"]
    return pairs,new,pending,used
def selftest(old,discovered):
    fake={**discovered[0],"id":"99999999999/1"}
    req(fake["id"] not in {p["id"] for p in discovered},"FIXTURE_COLLISION")
    q=dict.fromkeys(old["repos"],0)
    a,n,p,_=allocate(old,discovered+[fake],q)
    req(len(n)==1 and not p and n[0]["primary"]!=n[0]["replica"],"SYNTHETIC_ASSIGNMENT")
    req(a[:len(old["pairs"])]==old["pairs"],"PRESERVE")
    _,n,p,_=allocate(old,discovered+[fake],{})
    req(not n and p[-1]["id"]==fake["id"],"UNKNOWN_BUDGET")
    try:allocate(old,discovered[1:],q)
    except ValueError:pass
    else:raise ValueError("DELETION_ACCEPTED")
def main():
    raw=read("https://raw.githubusercontent.com/Hawkar-usls/janus-meta-registry/"+CAT+"/data/NIMB-DISTRIBUTED-CATALOG-R2.json",256*1024)
    req(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="4431ead893e9613a036fc0fd39033e1e2e8e63d7","CATALOG_PIN")
    old=json.loads(raw)
    remaining=api("rate_limit")["resources"]["core"]["remaining"];req(remaining>=80,"HOLD_API_BUDGET")
    head=api("repos/"+SOURCE+"/git/ref/heads/janus/living-timeline-v1")["object"]["sha"];req(re.fullmatch("[0-9a-f]{40}",head),"HEAD")
    tree=api("repos/"+SOURCE+"/git/trees/"+head+"?recursive=1");req(tree["truncated"] is False,"TREE_TRUNCATED")
    ix={x["path"]:x for x in tree["tree"]};found=[]
    for path in sorted(ix):
        m=re.fullmatch(r"research/living_timeline/([0-9]{1,20}/[0-9]{1,10})/payload-pair.json",path)
        if not m:continue
        base=path.rsplit("/",1)[0];files={}
        for name in NAMES:
            f=ix[base+"/"+name];req(f["type"]=="blob" and f["mode"]=="100644" and 0<f["size"]<=16000000,"FILE_META")
            files[name]={"blob":f["sha"],"bytes":f["size"]}
        found.append({"id":m[1],"files":files,"bytes":sum(x["bytes"] for x in files.values())})
    req(len(found)<=256,"CATALOG_BOUND")
    # Observe actual cache usage. Missing permission is UNKNOWN, not zero.
    quota={};errors={}
    for repo in old["repos"]:
        try:
            v=api("repos/Hawkar-usls/"+repo+"/actions/cache/usage")["active_caches_size_in_bytes"]
            req(type(v) is int and v>=0,"QUOTA");quota[repo]=v
        except (OSError,ValueError,KeyError) as e:errors[repo]=type(e).__name__
    pairs,new,pending,used=allocate(old,found,quota);selftest(old,found)
    body={"schema":"janus.nimb.circulation.plan.v3","parent_catalog":CAT,"source_commit":head,"observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"pairs":pairs,"new_assignments":new,"pending":pending,"observed_quota":quota,"quota_unknown":errors,"assigned_bytes":used,"production_admission":False,"cache_placement_authority":False,"gs_delta":0}
    report={"status":"NEW_ASSIGNMENTS_PROPOSED" if new else "NO_NEW_DURABLE_PAIRS" if len(found)==len(old["pairs"]) else "HOLD_CAPACITY","existing":len(old["pairs"]),"discovered":len(found),"new_assignments":len(new),"pending":len(pending),"quota_observed":len(quota),"quota_unknown":len(errors),"synthetic_guards":"3/3","plan_sha256":digest(body),"source_commit":head,"remaining_before":remaining,"remaining_after":api("rate_limit")["resources"]["core"]["remaining"],"paid_calls":0,"gs_delta":0}
    (OUT/"catalog-plan.json").write_bytes(canon(body)+b"\n");(OUT/"report.json").write_bytes(canon(report)+b"\n");print("NIMB_R3_PLAN="+json.dumps(report,sort_keys=True))
if __name__=="__main__":main()
