"""R1.6: measured checkpoint audit, lossless archive, paired RSS re-exam.
The original R1.5 workload and 5% admission threshold remain unchanged.
No production modification or autonomous deployment."""
import argparse, collections, json, math, pathlib, subprocess, sys, time, zlib
from spawnch_rubicon_adaptation_r15 import N, STAGES, canon, sha, require, parent_state, verify_body, gate
PARENT_RUN=48286009978
PARENT_REPORT="4b04f6aec7acbd6bd5ee746e0e8d5bf93f0bca326884bbdbdd1131d52c9f6d24"
PARENT_MANIFEST="7e15844a707778cfa8e62c2b6d08359e3b8286d85a698d20785391ecd48ae812"
EARLIER_MANIFEST="679f7bec04ce18229eb1ab9217b3d9e4a1a001b34e2aa74f19b67b1c89bbb641"
def audit(root,expected,ids=None):
    parked,identities=parent_state(root,expected,ids)
    fields=collections.Counter();total=0
    for p,h in parked.values():
        raw=p.read_bytes();require(sha(raw)==h,"source hash");d=json.loads(raw);total+=len(raw)
        for k,v in d.items():
            if k=="fields":
                for name,value in v.items():fields["fields."+name]+=len(canon(value))
            else:fields[k]+=len(canon(v))
    return {"agents":len(identities),"raw_bytes":total,"value_bytes_by_field":dict(fields)},identities
def archive(root,expected,output):
    parked,ids=parent_state(root,expected);output.mkdir()
    t=time.monotonic();compressed=raw_total=0;rows=[]
    for i,(p,h) in sorted(parked.items()):
        raw=p.read_bytes();require(sha(raw)==h,"checkpoint")
        blob=zlib.compress(raw,level=6);target=output/f"{i}.zlib";target.write_bytes(blob)
        compressed+=len(blob);raw_total+=len(raw)
        rows.append({"index":i,"id":ids[i],"raw_sha256":h,"compressed_sha256":sha(blob),"raw_size":len(raw)})
    write_seconds=time.monotonic()-t;t=time.monotonic()
    for r in rows:
        blob=(output/f'{r["index"]}.zlib').read_bytes()
        require(sha(blob)==r["compressed_sha256"],"compressed hash")
        raw=zlib.decompress(blob)
        require(len(raw)==r["raw_size"] and sha(raw)==r["raw_sha256"],"lossless restore")
        require(raw==parked[r["index"]][0].read_bytes(),"byte equality")
    manifest={"schema":"janus.spawnch.lossless.archive.r16","parent_manifest":expected,"rows":rows}
    (output/"manifest.json").write_bytes(canon(manifest))
    return {"verified":len(rows),"raw_bytes":raw_total,"compressed_payload_bytes":compressed,
       "archive_bytes":compressed+(output/"manifest.json").stat().st_size,"compression_seconds":write_seconds,
       "restore_seconds":time.monotonic()-t,"manifest_sha256":sha(canon(manifest)),"scope":"disk storage only; RSS gain not established"}
def predict(train,observations):
    # Train mixture on earlier data, then freeze for the held-out sequence.
    # No future observations in any prediction.
    def estimates(n,history):
        rates=[r["solver_seconds"]/r["active"] for r in history[-4:]]
        ewma=rates[0]
        for x in rates[1:]:ewma=.55*ewma+.45*x
        return n*rates[-1],n*ewma
    require(len(train)>2,"training history")
    weights=[i/10 for i in range(11)]
    w=min(weights,key=lambda w:sum(abs(w*estimates(r["active"],train[:i])[0]+(1-w)*estimates(r["active"],train[:i])[1]-r["solver_seconds"]) for i,r in enumerate(train) if i))
    history=list(train);rows=[]
    for r in observations:
        a,b=estimates(r["active"],history);p=w*a+(1-w)*b
        rows.append({"target":r["active"],"prediction":p,"last":a,"ewma":b,"actual":r["solver_seconds"]})
        history.append(r)
    errs={k:sum(abs(r[k]-r["actual"]) for r in rows)/len(rows) for k in ("prediction","last","ewma")}
    return {"frozen_weight":w,"mae_seconds":errs,"observations":len(rows),"accepted_reference":errs["prediction"]<min(errs["last"],errs["ewma"]),"scope":"local historical replay, not native TACHYON or prospective runtime control"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--parent",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
    parent=a.parent.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    r=json.loads((parent/"rubicon-adaptation-report.json").read_bytes());verify_body(r,"receipt_sha256",PARENT_REPORT)
    require(r["final_manifest"]==PARENT_MANIFEST and r["final_selected_path"]=="cycle-2-baseline","parent")
    head=r["parent_report"]
    for e in r["cycles"]:
        require(e["previous_sha256"]==head,"journal chain");verify_body(e,"sha256",e["sha256"]);head=e["sha256"]
    require(head==r["journal_head"],"journal head")
    before=parent/"cycle-1-baseline";base=parent/"cycle-2-baseline"
    earlier,ids=audit(before,EARLIER_MANIFEST);later,_=audit(base,PARENT_MANIFEST,ids)
    growth=sorted([{"field":k,"before_bytes":earlier["value_bytes_by_field"].get(k,0),"after_bytes":v,"delta_bytes":v-earlier["value_bytes_by_field"].get(k,0)} for k,v in later["value_bytes_by_field"].items()],key=lambda x:-x["delta_bytes"])
    measurement={"schema":"janus.spawnch.memory.audit.r16","parent_report":PARENT_REPORT,"before":earlier,"after":later,"growth":growth,"authority_delta":0}
    measurement["sha256"]=sha(canon(measurement));(out/"memory-audit.json").write_bytes(canon(measurement))
    print("SPAWNCH_R16_MEMORY",json.dumps({"before":earlier["raw_bytes"],"after":later["raw_bytes"],"top_growth":growth[:5]}),flush=True)
    # Existing RUBICON queue receives a measured storage issue; no executable input.
    req={"schema":"janus.spawnch.storage.request.r16","evidence_sha256":measurement["sha256"],"raw_bytes":later["raw_bytes"],"authority_delta":0}
    q=subprocess.run(["node",str(pathlib.Path(__file__).with_name("rubicon_storage_r16.cjs"))],input=canon(req),capture_output=True,check=True,timeout=10)
    proposal=json.loads(q.stdout);require(proposal["status"]=="REVIEW_QUEUE_ONLY" and proposal["source_evidence_sha256"]==measurement["sha256"] and proposal["queue"][0]["template"]=="LOSSLESS_ZLIB_CHECKPOINT","RUBICON storage route")
    store=archive(base,PARENT_MANIFEST,out/"lossless-archive")
    store["reference_gain"]=store["verified"]==N and store["archive_bytes"]<.95*store["raw_bytes"]
    pairs=[];arms=[]
    script=pathlib.Path(__file__).with_name("spawnch_rubicon_adaptation_r15.py")
    for pair,order in enumerate((("baseline","candidate"),("candidate","baseline")),21):
        d={}
        for mode in order:
            dest=out/f"pair-{pair}-{mode}"
            subprocess.run([sys.executable,str(script),"--source",str(a.source.resolve()),"--parent",str(base),"--out",str(dest),"--mode",mode,"--pair",str(pair),"--manifest",PARENT_MANIFEST,"--templates",json.dumps(["REUSE_RSS_HANDLE"] if mode=="candidate" else [])],check=True,timeout=65)
            v=json.loads((dest/"arm.json").read_bytes());verify_body(v,"receipt_sha256",v["receipt_sha256"])
            require(v["parent_manifest"]==PARENT_MANIFEST,"paired parent")
            parent_state(dest,v["manifest_sha256"],ids);d[mode]=v
        b,c=d["baseline"],d["candidate"];g=gate(b,c)
        pairs.append({"pair":pair,"gate":g,"baseline_seconds":b["seconds"],"candidate_seconds":c["seconds"],"baseline_rss_kib":b["peak_rss_kib"],"candidate_rss_kib":c["peak_rss_kib"],"baseline_valid":b["valid"],"candidate_valid":c["valid"],"work":b["work"],"candidate_manifest":c["manifest_sha256"],"baseline_manifest":b["manifest_sha256"]})
        arms.append(d)
    admitted=all(x["gate"]["accepted_reference"] and x["gate"]["speed_gain"] for x in pairs)
    old=json.loads((before/"arm.json").read_bytes());last=json.loads((base/"arm.json").read_bytes())
    forecast=predict(old["rows"]+last["rows"],arms[-1]["baseline"]["rows"])
    winner="candidate" if admitted else "baseline"
    result={"status":"PASS_CONTINUOUS_REFERENCE_EXAM","parent_run":PARENT_RUN,"parent_report":PARENT_REPORT,
      "memory_audit_sha256":measurement["sha256"],"rubicon_proposal":proposal,"archive":store,"pairs":pairs,
      "rss_reference_admission":admitted,"next_parent_path":"pair-22-"+winner,
      "next_parent_manifest":arms[-1][winner]["manifest_sha256"],"population":N,"births":0,"attempts":4*sum(STAGES),
      "forecast":forecast,"production_admission":"HOLD","durable_nimb":False,"automatic_merge":False,"p_vs_np":"OPEN","gs_delta":0}
    result["receipt_sha256"]=sha(canon(result));(out/"continuous-report.json").write_bytes(canon(result))
    print("SPAWNCH_R16_RESULT",json.dumps(result),flush=True)
if __name__=="__main__":main()
