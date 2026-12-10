"""R2.3 engineering genetic memory: source-pinned catalog and pure repair references.
Historical source stays in owner's library; cloud runs test authored bounded references.
No full module restoration, training, provider calls or admission.
"""
from __future__ import annotations
import argparse,ast,asyncio,hashlib,json,math,os,re,socket,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"probes"))
import indus_repair_candidate as indus
import patch_proposal_evaluator as monkey
CAT_BLOB="3df0e4243d26ad2953ab8d488059f7a773bd76ff"
PARENT="929640d0682d6fcb49f665cb926ad198b9205269d2cbd30e91870a7cca16534b"
LOCAL_REPORT_SHA="9a811246b0b49dd76b7a14b92d72be5429a9db4235e162c539c15401692e56d2"
# Observations from source-specific local replay; not assertions that cloud ran those original files.
FOCUS={
 "mod_synapse.py":{"sha":"b564efed1e101b4d167d9f75682f69677dd121fa6ade066d997fc554fd28946f","issue":"truncated Unicode escape at line 20","local_before":1,"local_after":2,"local_total":2,"candidate_sha":"dd73a5e05d4b4f601aa30ee75b74f1aad02fc4a80d3e628129df85ff9f9c4832","scope":"single syntax repair; graph behavior still open"},
 "mod_paradox.py":{"sha":"add4466e0ce7715364d2317b05ba91d1737412b0486f63228df528d55504c5b8","issue":"unquoted header and malformed Python syntax","local_before":0,"local_after":1,"local_total":1,"candidate_sha":"de8852f8f9f79a230233decad342b66fa82aabbc5b7fd8d6e6563dbed36d39f0","scope":"existing historical fixed variant; no new source repair attribution"},
 "mod_training_feedback_loop.py":{"sha":"d9e5d7fa51cd468def6bbedf52209d757fcb0c8ec28744f83e9038340e951245","issue":"same persisted error counted at every tick; missing event identity increments streak","local_before":0,"local_after":2,"local_total":2,"fragment_sha":"536632f92789425887194a4982090e22dc3eb4bb93bd5066f7adb305e62e263f","scope":"local original method with mock core; event dedup reference"},
 "mod_complexity_tutor.py":{"sha":"ecd5dd14e963e4dfd946fee5e95ff343cc392c97ef9c4cca79c2ce775999db19","issue":"regex flags P = NP not proved as problematic assertion","local_before":1,"local_after":2,"local_total":2,"fragment_sha":"8505fbacf6521c6bc9831337f6d9326fa2d298ab3a218ab9b013f41455ae1b46","scope":"local original method; conservative abstention is not proof verification"},
 "mod_model_selector.py":{"sha":"cc8cb6f6772139ae202688e2c23531940db1900bb6eeb976d3fa84e70d31f873","issue":"nonfinite score accepted into model ranking","local_before":1,"local_after":5,"local_total":5,"fragment_sha":"ae009f53a43e30c09c72ee52f750a000be5e089c31f2d449606a86ba408d3cbc","scope":"local original normalization; finite typed metric guard"}
}
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def put(p,x):p.write_bytes(canon(x)+b"\n")
def graph_integrity(nodes,edges):
    """Observation only, no invented semantic edges or mutation."""
    if not isinstance(nodes,list) or not isinstance(edges,list):return "UNKNOWN"
    if any(not isinstance(n,str) or not n for n in nodes):return "UNKNOWN"
    if len(set(nodes))!=len(nodes):return "HOLD"
    pairs=set()
    for e in edges:
        if not isinstance(e,(tuple,list)) or len(e)!=2 or any(not isinstance(n,str) for n in e):return "UNKNOWN"
        a,b=e
        if a not in nodes or b not in nodes or a==b:return "HOLD"
        k=tuple(sorted(e))
        if k in pairs:return "HOLD"
        pairs.add(k)
    return "PASS"
def hypothesis_decision(options,evidence):
    if not isinstance(options,list) or not options or not isinstance(evidence,dict):return "UNKNOWN"
    if any(not isinstance(k,str) or not k for k in options) or len(set(options))!=len(options):return "UNKNOWN"
    if set(evidence)!=set(options) or any(type(v) is not bool for v in evidence.values()):return "HOLD"
    selected=[k for k in options if evidence[k]]
    return selected[0] if len(selected)==1 else "HOLD"
def feedback_event(state,event_id,failed):
    if not isinstance(event_id,str) or not event_id or type(failed) is not bool:return state,"UNKNOWN"
    seen=state["seen"]
    if event_id in seen:return state,"REPLAY" if seen[event_id]==failed else "HOLD_CONFLICT"
    return {"seen":{**seen,event_id:failed},"streak":state["streak"]+1 if failed else max(0,state["streak"]-1)},"OBSERVED"
def rank_metrics(score,loss,val,swarm):
    if any(type(x) not in (int,float) or not math.isfinite(x) for x in (score,loss,val,swarm)):return None
    if loss<0 or val<0 or not 0<=swarm<=1:return None
    result=score-loss*.65-val*.35+swarm*.25
    return result if math.isfinite(result) else None
def claim_status(text):
    # This reference has no proof checker; no text earns verified proof status.
    return "UNVERIFIED" if isinstance(text,str) and text.strip() else "UNKNOWN"
def controls():
    checks={}
    def test(k,vals):
        assert all(vals),k
        checks[k]={"correct":sum(vals),"total":len(vals)}
    test("mod_synapse.py",[graph_integrity(["CORE","a"],[["CORE","a"]])=="PASS",graph_integrity(["CORE","a"],[["a","missing"]])=="HOLD",graph_integrity(["a","a"],[])=="HOLD",graph_integrity(["a","b"],[["a","b"],["b","a"]])=="HOLD",graph_integrity([],None)=="UNKNOWN"])
    test("mod_paradox.py",[hypothesis_decision(["a","b"],{})=="HOLD",hypothesis_decision(["a","b"],{"a":True,"b":True})=="HOLD",hypothesis_decision(["a","b"],{"a":False,"b":True})=="b",hypothesis_decision(["a","b"],{"a":True,"b":False})=="a",hypothesis_decision(["a","a"],{})=="UNKNOWN"])
    state={"seen":{},"streak":0};a,s=feedback_event(state,"x",True);b,t=feedback_event(a,"x",True);c,u=feedback_event(a,"x",False);d,v=feedback_event(a,None,True);e,w=feedback_event(a,"y",False)
    test("mod_training_feedback_loop.py",[s=="OBSERVED" and a["streak"]==1,t=="REPLAY" and b==a,u=="HOLD_CONFLICT" and c==a,v=="UNKNOWN" and d==a,w=="OBSERVED" and e["streak"]==0,state=={"seen":{},"streak":0}])
    test("mod_model_selector.py",[rank_metrics(x,1.,1.,.5) is None for x in ("nan",float("nan"),float("inf"),True,None)]+[rank_metrics(2.,1.,1.,float("nan")) is None,rank_metrics(2.,1.,float("inf"),.5) is None,rank_metrics(2.,1.,1.,1.1) is None,math.isclose(rank_metrics(2.,1.,1.,.5),1.125)])
    test("mod_complexity_tutor.py",[claim_status(x)=="UNVERIFIED" for x in ("P = NP не доказано","P=NP proved","SAT NP-complete","BQP equals NP")]+[claim_status("")=="UNKNOWN"])
    return checks
def main(a):
    assert {n for _,n in socket.if_nameindex()}=={"lo"}
    assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","COPILOT_TOKEN","OPENAI_API_KEY"))
    sys.path.insert(0,str(a.rex/"tools"));sys.path.insert(0,str(a.journal))
    import demiurge_rex as rex
    import janus_autodidact_method_memory as mem
    raw=a.catalog.read_bytes();catalog=json.loads(raw);assert catalog["summary"]["distinct_filename_labels"]==105
    assert mem.gitblob(raw)==a.catalog_blob
    r22=json.loads((a.r22/"report.json").read_bytes());assert r22["source_commit"]=="41228280dda8312586ab3db216d0b60145fb6fe3" and str(r22["run_id"])=="48644116525"
    assert all(x["after_pass"] and not x["before_pass"] for x in r22["cases"]) and len(r22["cases"])==2
    policy=json.loads((a.rex/"rex/policy.json").read_bytes())
    a.out.mkdir(exist_ok=False);results=controls();ledger=[];tasks=[]
    for row in catalog["modules"]:
        name=row["filename"];ev=row["evidence"];focus=FOCUS.get(name)
        task={"id":sha(canon([name,ev])),"filename":name,"evidence":ev,"current_runtime":"UNVERIFIED","training_admission":False,"next":row["next"],"status":"HOLD_SOURCE_OR_BEHAVIOR_EXAM"}
        if focus:
            assert any(e.get("sha256")==focus["sha"] for e in ev)
            observed={"schema":"janus.r23.local_replay_index.v1","local_report_sha256":LOCAL_REPORT_SHA,"module":name,**focus}
            need=indus.build(module_key=name,source_sha256=focus["sha"],failure_receipt_sha256=sha(canon(observed)),reason=focus["issue"],target_path=name)
            assert need["status"]=="REPAIR_CANDIDATE" and not any(need["authority"].values())
            spec={"schema":rex.SPEC_SCHEMA,"module_id":"r23_"+name.removesuffix(".py"),"version":"1.0.0","purpose":"Project source-bound engineering repair review identity","template":"json_projection","config":{"keys":["module_key","source_sha256","failure_receipt_sha256","repair_candidate_sha256"],"constants":{"status":"REVIEW_ONLY"}}}
            rex.validate_spec(policy,spec);code=rex.render(spec);assert not rex.audit_ast(ast.parse(code))
            scope={"__builtins__":{"isinstance":isinstance,"dict":dict,"TypeError":TypeError}}
            exec(compile(code,"<rex-projection>","exec"),scope);projection=asyncio.run(scope["run"](need))
            assert projection["projection"]["repair_candidate_sha256"]==need["repair_candidate_sha256"]
            # Do not substitute reference tests for full source patch evidence.
            review=monkey.evaluate(proposal={"origin":"historical_development","baseline_sha256":focus["sha"],"candidate_sha256":focus.get("candidate_sha"),"patch_class":"development_reference"},audit_receipt={"status":"HOLD_NO_FULL_SOURCE_AUDIT"},metric_receipt={"execution_origin":"local_reference","direction":"maximize","baseline_metric":focus["local_before"],"candidate_metric":focus["local_after"],"metric_name":"development_only"})
            assert review["decision"]=="HOLD" and not any(review["authority"].values())
            task.update(status="DEVELOPMENT_REFERENCE_ONLY",local_observation=observed,indus=need,rex_projection=projection,rex_source_sha256=sha(code.encode()),monkey=review,reference_tests=results[name])
        tasks.append(task)
    assert len(tasks)==105 and len({t["id"] for t in tasks})==105 and sum(t["status"]=="DEVELOPMENT_REFERENCE_ONLY" for t in tasks)==5
    packet={"schema":"janus.golem.engineering_genetic_memory.candidate.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],"catalog_commit":CAT_BLOB,"catalog_blob":a.catalog_blob,"parent_sha256":PARENT,"tasks":tasks,"teacher_status":"HOLD_NO_VERIFIED_COPILOT_PACKET","admission":False,"native_golem_training":False,"optimizer_updates":0}
    put(a.out/"genetic-memory.json",packet)
    metrics={"reference_tests":results,"local_before":sum(f["local_before"] for f in FOCUS.values()),"local_after":sum(f["local_after"] for f in FOCUS.values()),"local_total":sum(f["local_total"] for f in FOCUS.values()),"source_bound_tasks":105,"focus_tasks":5}
    record={"source":{"repository":"Hawkar-usls/Demi_Head","commit":packet["source_commit"],"path":"genetic-memory.json","blob":mem.gitblob((a.out/"genetic-memory.json").read_bytes())},"run":packet["run_id"],"scope":"HISTORICAL_MOD_CATALOG_AND_AUTHORED_REFERENCE_TESTS","method":"INDUS_REX_MONKEY_CANDIDATE","skill":"engineering_genetic_memory","model_family":"NO_WEIGHT_UPDATE","parent":PARENT,"candidate":PARENT,"measurements":metrics,"cost":mem.costs(optimizer_updates=0),"decision":"HOLD","decision_reason":"known development examples, not full source or new neural skill"}
    ledger,added=mem.append(ledger,record);assert added and mem.verify_chain(ledger)
    put(a.out/"journal.json",ledger)
    report={"schema":"janus.r23.report.v1","metrics":metrics,"scope":"local exact-source observations indexed, cloud reference tests only; no raw legacy module execution","genetic_memory_sha256":sha((a.out/"genetic-memory.json").read_bytes()),"production":False,"gs_delta":0,"teacher_calls":0,"optimizer_updates":0,"decision":"HOLD_FULL_SOURCE_AND_NEURAL_EXAM"}
    put(a.out/"report.json",report);print("R23",json.dumps(report,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("catalog","rex","journal","r22","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--catalog-blob",required=True)
    main(p.parse_args())
