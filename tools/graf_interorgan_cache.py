"""GRAF: actual public Demiurge generation, received in Demi_Head local NIMB-style cache."""
import hashlib,json,os,pathlib,sys,time,urllib.request
from tools.nimb_distributed_cache_r2 import gitblob,get,require
SOURCE="Hawkar-usls/Janus-Demiurge"
REF="36dcfb8267f925c8090ba5051be8c6574a2ffc8e"
FILES={
 "state.json":("demiurge/conductor/state/JANUS_CONDUCTOR_STATE.json","e46984619487e56bb0ba586ac2545a5d88e04c7a"),
 "receipt.json":("demiurge/conductor/runs/demiurge-20261210T071826Z-d5f2fd5e.json","c60368d2765970fd467a6ff89697a01779de4302"),
 "model.json":("janus_model/state/JANUS_MODEL_STATE.json","3a723d6c1759ec87f44783eb2d7e1c2bad3d37d6")}
ROOT=pathlib.Path(os.environ["RUNNER_TEMP"])/"graf-packet-r1"
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def main():
 mode=sys.argv[1]
 require(os.environ["GITHUB_REPOSITORY"]=="Hawkar-usls/Demi_Head","RECEIVER")
 require(mode in ("fetch","verify"),"MODE")
 start=time.perf_counter_ns()
 require(not ROOT.is_symlink(),"CACHE_ROOT")
 ROOT.mkdir(exist_ok=True)
 docs={}
 total=0
 for name,(rel,blob) in FILES.items():
    p=ROOT/name
    require(not p.is_symlink(),"CACHE_SYMLINK")
    if mode=="fetch":
        raw=get("https://raw.githubusercontent.com/"+SOURCE+"/"+REF+"/"+rel,2*1024*1024)
        require(gitblob(raw)==blob,"SOURCE_BLOB")
        p.write_bytes(raw)
    require(p.is_file() and 0<p.stat().st_size<=2*1024*1024,"PACKET_FILE")
    raw=p.read_bytes();require(gitblob(raw)==blob,"CACHE_BLOB");total+=len(raw)
    docs[name]=json.loads(raw)
 require(set(x.name for x in ROOT.iterdir())==set(FILES),"CACHE_CONTENT")
 s=docs["state.json"];r=docs["receipt.json"];m=docs["model.json"]
 require(s["last_receipt_sha256"]==sha(canonical(r)) and s["last_cycle_id"]==r["cycle_id"] and r["repository"]==SOURCE,"CAUSAL_BINDING")
 require(s["last_final_phase"]==r["final_phase"]=="COMPLETE" and s["authority_delta"]==r["authority_delta"]==0,"RECEIPT_AUTHORITY")
 require([x["phase"] for x in r["child_runs"]]==["SENSE","THINK","VERIFY","REMEMBER"] and all(x["conclusion"]=="success" for x in r["child_runs"]),"PHASES")
 require(r["native_checkpoint_sha256"]==m["checkpoint_sha256"],"CHECKPOINT_REFERENCE")
 # The payload is a metadata packet, not the neural weights, and remains historical.
 receipt={"schema":"janus.graf.interorgan.cache.r1","source":SOURCE,"receiver":os.environ["GITHUB_REPOSITORY"],"source_commit":REF,"cycle":r["cycle_id"],"packet_sha256":sha(canonical(docs)),"bytes":total,"mode":mode,"operation_ns":time.perf_counter_ns()-start,"checkpoint_reference":m["checkpoint_sha256"],"historical_only":True,"weights_transferred":False,"production_admitted":False,"authority_delta":0,"paid_calls":0}
 print("GRAF_INTERORGAN_CACHE="+json.dumps(receipt,sort_keys=True))
if __name__=="__main__":main()
