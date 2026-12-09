"""Repository-local cache of immutable public NIMB pairs. Never authoritative."""
import os,sys,json,hashlib,re,pathlib,urllib.request
CATALOG_COMMIT="909123c971ff1c1956bd35e57cb2b12f36d7f41a"
CATALOG_BLOB="4431ead893e9613a036fc0fd39033e1e2e8e63d7"
CATALOG_URL="https://raw.githubusercontent.com/Hawkar-usls/janus-meta-registry/"+CATALOG_COMMIT+"/data/NIMB-DISTRIBUTED-CATALOG-R2.json"
SOURCE="774a233dad12bed45d9035d7ff7fc3d788d01712"
NAMES={"payload-pair.json","first/latest.json","first/latest-receipt.json","final/latest.json","final/latest-receipt.json"}
LIMIT=128*1024*1024
ROOT=pathlib.Path(os.environ["RUNNER_TEMP"])/"nimb-buffer-r2"
def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def gitblob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def get(url,limit):
    with urllib.request.urlopen(url,timeout=40) as f:
        b=f.read(limit+1)
    require(0<len(b)<=limit,"READ_BOUND")
    return b
def catalog():
    b=get(CATALOG_URL,256*1024);require(gitblob(b)==CATALOG_BLOB,"CATALOG_BLOB")
    c=json.loads(b)
    require(c["schema"]=="janus.nimb.distributed.catalog.v2" and c["source"]["commit"]==SOURCE and c["source"]["repository"]=="Hawkar-usls/Janus-Demiurge" and c["source"]["path"]=="research/living_timeline","SOURCE")
    owner,repo=os.environ["GITHUB_REPOSITORY"].split("/")
    require(owner=="Hawkar-usls" and repo in c["repos"],"REPO_SCOPE")
    ids=set(); selected=[]
    for p in c["pairs"]:
        require(re.fullmatch(r"[0-9]{1,20}/[0-9]{1,10}",p["id"]) and p["id"] not in ids,"PAIR_ID");ids.add(p["id"])
        require(p["primary"] in c["repos"] and p["replica"] in c["repos"] and p["primary"]!=p["replica"],"REPLICA")
        require(set(p["files"])==NAMES,"FILES")
        for v in p["files"].values():require(type(v["bytes"]) is int and 0<v["bytes"]<=16000000 and re.fullmatch(r"[0-9a-f]{40}",v["blob"]),"FILE_META")
        require(sum(v["bytes"] for v in p["files"].values())==p["bytes"],"PAIR_BYTES")
        if repo in (p["primary"],p["replica"]):selected.append(p)
    require(len(ids)==38 and selected and sum(p["bytes"] for p in selected)<=LIMIT,"BUNDLE_BOUND")
    key="nimb-r2-linux-"+sha(canonical({"source":SOURCE,"pairs":selected}))
    return repo,selected,key
def run(mode):
    repo,pairs,key=catalog()
    total=sum(p["bytes"] for p in pairs)
    if mode=="plan":
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write(f"key={key}\nbytes={total}\n")
        return
    require(not ROOT.is_symlink(),"ROOT_SYMLINK")
    expected=set(); results=[]
    for p in pairs:
        for name,meta in p["files"].items():
            rel=p["id"]+"/"+name; expected.add(rel); dst=ROOT/rel
            require(not any(q.is_symlink() for q in (dst,*dst.parents) if q==ROOT or ROOT in q.parents),"SYMLINK")
            if mode=="fetch":
                dst.parent.mkdir(parents=True,exist_ok=True)
                raw=get("https://raw.githubusercontent.com/Hawkar-usls/Janus-Demiurge/"+SOURCE+"/research/living_timeline/"+rel,meta["bytes"])
                require(len(raw)==meta["bytes"] and gitblob(raw)==meta["blob"],"SOURCE_BLOB")
                dst.write_bytes(raw)
            require(dst.is_file() and dst.stat().st_size==meta["bytes"],"FILE_SIZE")
            require(gitblob(dst.read_bytes())==meta["blob"],"CACHE_BLOB")
        base=ROOT/p["id"]; manifest=json.loads((base/"payload-pair.json").read_bytes())
        require(manifest["schema"]=="janus.temporal.payload.pair.v1" and set(manifest["files"])==NAMES-{"payload-pair.json"},"PAIR_SCHEMA")
        require(manifest["sha256"]==sha(canonical({k:v for k,v in manifest.items() if k!="sha256"})),"PAIR_SEAL")
        for name,h in manifest["files"].items():require(sha((base/name).read_bytes())==h,"SHA256")
        results.append({"id":p["id"],"sha256":manifest["sha256"],"bytes":p["bytes"],"role":"primary" if repo==p["primary"] else "replica"})
    require({str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() or p.is_symlink()}==expected,"EXTRA_FILES")
    print("NIMB_R2_RECEIPT="+json.dumps({"repo":repo,"key":key,"mode":mode,"pairs":results,"bytes":total,"source":SOURCE,"catalog":CATALOG_COMMIT,"production_admission":False},sort_keys=True),flush=True)
if __name__=="__main__":
    require(len(sys.argv)==2 and sys.argv[1] in ("plan","fetch","verify"),"MODE")
    run(sys.argv[1])
