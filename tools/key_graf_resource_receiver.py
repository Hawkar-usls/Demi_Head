"""KEY R3.6B.2: exact historical ROWAN result, delivered by original GRAF primitives.
Experimental receiver branch only; never provider execution or production admission.
"""
import hashlib,importlib.util,json,os,pathlib,re,sqlite3,subprocess,sys,tempfile
P=pathlib.Path
SOURCE="5e8ea42d27bb67ccb5bb04a8aee9669c687d417d"
RUN="48614679017"
WINNER="df2816a9c46bd65302d033f2ced687270a3fa9ab"
SEED="df19a77dc46f178f693632d23484d79c92954be6"
BASE="d3f3525497c2ab6407ebd8a137a45eca338f6544"
REPO="Hawkar-usls/Demi_Head"
REF="janus/graf-key-r36b-"+RUN
PATH=P("resource-inbox/key-r36b")/RUN
BLOBS={"seed.json":"282001dc54419b3cd7fcf501e02f43e55fbcc528","claim.json":"8915f50be68743d576490cefa76e57a6237e9626","result.json":"74955ed0d0c493941369acb11a191d5569340200","ack.json":"af75b2a106ffcaca1249c0031491d52bed567dd4"}
GRAF_BLOB="7285013b3f50dfb8f82131a03c2643e5c4ab035c"
def req(b,msg):
    if not b:raise ValueError(msg)
def canonical(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def seal(v):return {**v,"sha256":sha(canonical(v))}
def checked(b):
    v=json.loads(b);req(v["sha256"]==sha(canonical({k:x for k,x in v.items() if k!="sha256"})),"SEAL");return v
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def load_graf():
    p=P("_graf/tools/nimb_distributed_cache_r2.py")
    raw=p.read_bytes()
    req(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==GRAF_BLOB,"GRAF_PIN")
    spec=importlib.util.spec_from_file_location("original_graf_transport",p)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    return m
def sieve():
    a=[True]*4097;a[0]=a[1]=False
    for n in range(2,65):
        if a[n]:
            for k in range(n*n,4097,n):a[k]=False
    p=[n for n,v in enumerate(a) if v]
    return {"prime_count":len(p),"prime_sum":sum(p),"prime_sha256":sha(",".join(map(str,p)).encode())}
def source(g):
    prefix="https://raw.githubusercontent.com/Hawkar-usls/Janus-Demiurge/"+SOURCE+"/key-r36b-exam/"
    raw={n:g.get(prefix+n,65536) for n in BLOBS}
    for n,b in raw.items():req(g.gitblob(b)==BLOBS[n],"SOURCE_BLOB")
    s,c,r,a=(checked(raw[n]) for n in ("seed.json","claim.json","result.json","ack.json"))
    for v in (s,c,r,a):
        req(v["run"]==RUN and type(v["paid_budget"]) is int and v["paid_budget"]==0 and type(v["provider_calls"]) is int and v["provider_calls"]==0 and v["production"] is False,"SCOPE")
    req(s["schema"]=="janus.key.r36b.seed.v1" and s["base"]==BASE and s["capacity"]==1,"SEED")
    req(c["schema"]=="janus.key.r36b.claim.v1" and c["seed"]==SEED and c["seed_sha256"]==s["sha256"] and c["peer"]=="a","CLAIM")
    req(r["schema"]=="janus.key.r36b.result.v1" and a["schema"]=="janus.key.r36b.ack.v1" and r["winner"]==a["winner"]==WINNER and r["claim_sha256"]==a["claim_sha256"]==c["sha256"] and a["result_sha256"]==r["sha256"] and r["payload"]==sieve(),"RESULT_BINDING")
    db=g.get(prefix+"rowan.sqlite",1024*1024)
    req(g.sha(db)==c["db_sha256"],"ROWAN_HASH")
    with tempfile.TemporaryDirectory() as t:
        p=P(t)/"rowan.sqlite";p.write_bytes(db)
        with sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as conn:
            req(conn.execute("SELECT id,remaining,observed,expiry,reset,evidence FROM buckets").fetchall()==[("cpu_exam_slot",0,1,100,100,s["sha256"])],"ROWAN_BUCKET")
            req(conn.execute("SELECT id,costs FROM reservations").fetchall()==[("exam-"+RUN,json.dumps({"cpu_exam_slot":1},sort_keys=True))],"ROWAN_RESERVATION")
    raw["rowan.sqlite"]=db
    receipt=seal({"schema":"janus.graf.key.r36b2.receiver_ack.v1","target_repository":REPO,"source_repository":"Hawkar-usls/Janus-Demiurge","source_commit":SOURCE,"source_run":RUN,"source_result_sha256":r["sha256"],"files":{n:sha(b) for n,b in sorted(raw.items())},"result":r["payload"],"status":"HISTORICAL_CPU_RESULT_VERIFIED","paid_budget":0,"provider_calls":0,"production":False})
    raw["receiver-ack.json"]=canonical(receipt)+b"\n"
    return raw,receipt
def validate(root,raw):
    p=root/PATH
    req(p.is_dir() and not p.is_symlink(),"INBOX")
    req({x.name for x in p.iterdir()}==set(raw),"INBOX_FILES")
    for n,b in raw.items():
        f=p/n;req(f.is_file() and not f.is_symlink() and f.read_bytes()==b,"INBOX_BYTES")
def main():
    req(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REF")=="refs/heads/feature/key-r36b2-graf-delivery" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","WORKFLOW_SCOPE")
    mode=sys.argv[1];root=P("inbox")
    req(mode in ("deliver","verify"),"MODE")
    g=load_graf();raw,receipt=source(g)
    parent=git(root,"rev-parse","HEAD")
    remote=git(root,"ls-remote","--exit-code","origin","refs/heads/"+REF).split()
    req(remote==[parent,"refs/heads/"+REF],"REMOTE_HEAD")
    p=root/PATH
    if mode=="deliver" and not p.exists():
        p.mkdir(parents=True)
        for n,b in raw.items():
            with (p/n).open("xb") as f:f.write(b)
        validate(root,raw)
        paths=[str(PATH/n) for n in sorted(raw)]
        git(root,"add","-f","--",*paths)
        req(set(git(root,"diff","--cached","--name-only").splitlines())==set(paths),"PATH_SCOPE")
        git(root,"-c","user.name=janus-graf-exam","-c","user.email=41898282+github-actions[bot]@users.noreply.github.com","commit","-m","GRAF deliver immutable KEY ROWAN result "+RUN)
        head=git(root,"rev-parse","HEAD")
        req(git(root,"rev-list","--parents","-n","1",head).split()==[head,parent],"PARENT")
        git(root,"push","origin",head+":refs/heads/"+REF)
        req(git(root,"ls-remote","--exit-code","origin","refs/heads/"+REF).split()==[head,"refs/heads/"+REF],"PUBLISH")
        status="DELIVERED"
    else:
        validate(root,raw);head=parent
        status="IDEMPOTENT_NO_WRITE" if mode=="deliver" else "INDEPENDENT_RUNNER_READBACK"
    print("KEY_GRAF_R36B2",json.dumps({"status":status,"target":REPO,"ref":REF,"head":head,"delivery_run":os.environ["GITHUB_RUN_ID"],"source_run":RUN,"ack":receipt},sort_keys=True))
if __name__=="__main__":main()
