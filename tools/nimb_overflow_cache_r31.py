"""Read append-only spill pointers and assign two repo-local cache replicas.
No writes to Git, no promotion, no provider calls. Cache never sole authority.
"""
import os,sys,re,json,hashlib,pathlib,urllib.request
OWNER="Hawkar-usls"
SOURCE=OWNER+"/Janus-Demiurge"
CAT="909123c971ff1c1956bd35e57cb2b12f36d7f41a"
CAT_BLOB="4431ead893e9613a036fc0fd39033e1e2e8e63d7"
NAMES={"payload-pair.json","first/latest.json","first/latest-receipt.json","final/latest.json","final/latest-receipt.json"}
ROOT=pathlib.Path(os.environ["RUNNER_TEMP"])/"nimb-overflow-r31"
def req(v,msg):
    if not v:raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def blob(x):return hashlib.sha1(b"blob "+str(len(x)).encode()+b"\0"+x).hexdigest()
def get(url,limit,auth=False):
    h={"User-Agent":"JANUS-NIMB-R31"}
    if auth:
        req(url.startswith("https://api.github.com/"),"HOST");h["Authorization"]="Bearer "+os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=40) as f:b=f.read(limit+1)
    req(0<len(b)<=limit,"READ_BOUND");return b
def api(path):return json.loads(get("https://api.github.com/"+path,16000000,True))
def raw(repo,commit,path,limit):return get("https://raw.githubusercontent.com/"+repo+"/"+commit+"/"+path,limit)
def plan():
    b=raw(OWNER+"/janus-meta-registry",CAT,"data/NIMB-DISTRIBUTED-CATALOG-R2.json",256*1024);req(blob(b)==CAT_BLOB,"CATALOG")
    repos=json.loads(b)["repos"];owner,repo=os.environ["GITHUB_REPOSITORY"].split("/");req(owner==OWNER and repo in repos,"REPO_SCOPE")
    head=os.environ.get("NIMB_SOURCE_SHA") or api("repos/"+SOURCE+"/git/ref/heads/janus/living-timeline-v1")["object"]["sha"]
    req(re.fullmatch("[0-9a-f]{40}",head),"HEAD")
    tree=api("repos/"+SOURCE+"/git/trees/"+head+"?recursive=1");req(tree["truncated"] is False,"TREE")
    ix={x["path"]:x for x in tree["tree"]};selected=[]
    pointers=[p for p in ix if re.fullmatch(r"research/living_timeline/[0-9]{1,20}/[0-9]{1,10}/payload-location.json",p)]
    req(len(pointers)<=64,"POINTER_BOUND")
    for p in sorted(pointers):
        run,attempt=p.split("/")[-3:-1]; i=int(run)%len(repos); primary,replica=repos[i],repos[(i+14)%len(repos)]
        if repo not in (primary,replica):continue
        b=raw(SOURCE,head,p,4096);req(blob(b)==ix[p]["sha"],"POINTER_BLOB");v=json.loads(b)
        req(v["schema"]=="janus.nimb.payload.location.v1" and v["run"]==run and v["attempt"]==attempt and v["cache_authority"] is False and v["storage"]=="GIT_DURABLE_OVERFLOW","POINTER_SCHEMA")
        req(v["sha256"]==sha(canon({k:x for k,x in v.items() if k!="sha256"})),"POINTER_SEAL")
        base="research/nimb_overflow/r1/"+run+"/"+attempt;req(v["path"]==base,"POINTER_PATH")
        files={}
        for n in sorted(NAMES):
            f=ix[base+"/"+n];req(f["type"]=="blob" and f["mode"]=="100644" and 0<f["size"]<=16000000,"FILE_META")
            files[n]={"blob":f["sha"],"bytes":f["size"]}
        selected.append({"id":run+"/"+attempt,"base":base,"pair":v["pair_sha256"],"files":files,"role":"primary" if repo==primary else "replica"})
    total=sum(f["bytes"] for p in selected for f in p["files"].values());req(total<=128*1024*1024,"BUNDLE")
    key="nimb-overflow-r31-linux-"+sha(canon(selected))
    return repo,head,selected,total,key
def main(mode):
    repo,head,pairs,total,key=plan()
    if mode=="plan":
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write(f"source={head}\nkey={key}\nbytes={total}\ncount={len(pairs)}\n")
        print("NIMB_R31_ASSIGNMENT="+json.dumps({"repo":repo,"source":head,"count":len(pairs),"bytes":total,"key":key},sort_keys=True))
        return
    req(pairs and not ROOT.is_symlink(),"EMPTY_OR_SYMLINK");expected=set()
    for p in pairs:
        base=ROOT/p["id"]
        for n,f in p["files"].items():
            rel=p["id"]+"/"+n;expected.add(rel);dst=ROOT/rel
            req(not any(q.is_symlink() for q in (dst,*dst.parents) if q==ROOT or ROOT in q.parents),"SYMLINK")
            if mode=="fetch":
                dst.parent.mkdir(parents=True,exist_ok=True);b=raw(SOURCE,head,p["base"]+"/"+n,f["bytes"])
                req(len(b)==f["bytes"] and blob(b)==f["blob"],"SOURCE_BLOB");dst.write_bytes(b)
            req(dst.is_file() and dst.stat().st_size==f["bytes"] and blob(dst.read_bytes())==f["blob"],"FILE_BINDING")
        m=json.loads((base/"payload-pair.json").read_bytes())
        req(m["schema"]=="janus.temporal.payload.pair.v1" and set(m["files"])==NAMES-{"payload-pair.json"} and m["sha256"]==p["pair"]==sha(canon({k:v for k,v in m.items() if k!="sha256"})),"PAIR_SEAL")
        for n,h in m["files"].items():req(sha((base/n).read_bytes())==h,"SHA256")
    req({str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() or p.is_symlink()}==expected,"EXTRA_FILES")
    print("NIMB_R31_CACHE_RECEIPT="+json.dumps({"repo":repo,"source":head,"key":key,"mode":mode,"bytes":total,"pairs":[{"id":p["id"],"pair":p["pair"],"role":p["role"]} for p in pairs],"production_admission":False},sort_keys=True))
if __name__=="__main__":
    req(len(sys.argv)==2 and sys.argv[1] in ("plan","fetch","verify"),"MODE");main(sys.argv[1])
