"""R2.2: actual historical defect expression replay and original REX/INDUS gates.
No arbitrary historical code execution, no teacher calls, no new weights.
"""
from __future__ import annotations
import argparse,ast,asyncio,hashlib,json,os,socket,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"probes"))
import indus_repair_candidate as indus
import patch_proposal_evaluator as monkey

R19="f12ba1a335850119a54aff833c308b0185b44257"
R21="961d0bc1b6bbfe12c507de1f82227ca220b16442"
PARENT="929640d0682d6fcb49f665cb926ad198b9205269d2cbd30e91870a7cca16534b"
REX="a7df8f1cb787a6760c9c77c06f49dbd4485e8d6e"
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def read(p):return json.loads(p.read_bytes())
def write(p,x):p.write_bytes(canonical(x)+b"\n")
def expr(path,expected):
    tree=ast.parse(path.read_bytes())
    expected=ast.dump(ast.parse(expected,mode="eval").body,include_attributes=False)
    matches=[n for n in ast.walk(tree) if isinstance(n,ast.expr) and ast.dump(n,include_attributes=False)==expected]
    assert len(matches)==1,(str(path),len(matches))
    return compile(ast.Expression(matches[0]),"<pinned-expression>","eval")
def evaluate(code,scope):
    try:return {"value":eval(code,{"__builtins__":{"sum":sum,"set":set,"sorted":sorted}},scope)}
    except (KeyError,TypeError) as e:return {"exception":type(e).__name__}
def main(a):
    assert set(n for _,n in socket.if_nameindex())=={"lo"}, "NETWORK_ISOLATION_REQUIRED"
    assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","COPILOT_TOKEN","OPENAI_API_KEY"))
    sys.path.insert(0,str(a.rex/"tools"))
    sys.path.insert(0,str(a.journal))
    import demiurge_rex as rex
    import janus_autodidact_method_memory as mem
    prior=read(a.r19/"settlement.json")
    cold=read(a.r21/"report.json")
    assert prior["source_commit"]==R19 and str(prior["run_id"])=="48639035945"
    assert cold["source_commit"]==R21 and str(cold["run_id"])=="48642256057"
    assert cold["candidate_sha256"]==PARENT and cold["losses"]["r15"]==30
    assert len(prior["results"])==12
    a.out.mkdir(exist_ok=False)
    rows=[]
    # This expression was the actual KeyError in run 48633762535.
    old=a.old19/"tools/blueprint_causal_curiosity.py";new=a.new19/"tools/blueprint_causal_curiosity.py"
    old_expr='sum(x["cpu_seconds"] for x in results)'
    new_expr='sum(x["trial"]["cpu_seconds"] for x in results)'
    results=prior["results"]
    cpu=prior["metrics"]["all_trial_cpu_seconds"]
    before=evaluate(expr(old,old_expr),{"results":results})
    after=evaluate(expr(new,new_expr),{"results":results})
    assert before=={"exception":"KeyError"} and after=={"value":cpu}
    # Exact historical failing and fixed expressions, tested in actual network namespace.
    old21=a.old21/"tools/blueprint_heritable_intelligence.py";new21=a.new21/"tools/blueprint_heritable_intelligence.py"
    before21=evaluate(expr(old21,'set(os.listdir("/sys/class/net")) <= {"lo"}'),{"os":os})
    after21=evaluate(expr(new21,'sorted(name for _,name in socket.if_nameindex())'),{"socket":socket})
    assert after21=={"value":["lo"]}
    cases=[("nested_cpu_receipt",old,new,old_expr,new_expr,before,after,True,sha((a.r19/"settlement.json").read_bytes()),"Historical run 48633762535 KeyError; exact nested trial data from fixed run"),
           ("namespace_observer",old21,new21,'set(os.listdir("/sys/class/net")) <= {"lo"}','sorted(name for _,name in socket.if_nameindex())',before21,after21,True,sha((a.r21/"report.json").read_bytes()),"Historical run 48640921960 isolation check assertion; current namespace replay may or may not reproduce old failure")]
    policy=read(a.rex/"rex/policy.json")
    for name,oldfile,newfile,oe,ne,b,c,expected,receipt,reason in cases:
        base=sha(oldfile.read_bytes());cand=sha(newfile.read_bytes())
        failure={"schema":"janus.r22.historical_failure_observation.v1","run_id":48633762535 if name=="nested_cpu_receipt" else 48640921960,"job_id":149466085173 if name=="nested_cpu_receipt" else 149491997965,"log_line":"2026-12-10T20:01:35.0916430Z KeyError: 'cpu_seconds'" if name=="nested_cpu_receipt" else "2026-12-10T20:36:44.7437731Z AssertionError: NETWORK_NAMESPACE_REQUIRED","replay_receipt_sha256":receipt,"scope":"recorded log excerpt, not original complete log archive"}
        need=indus.build(module_key=name,source_sha256=base,failure_receipt_sha256=sha(canonical(failure)),reason=reason,target_path=oldfile.name)
        assert need["status"]=="REPAIR_CANDIDATE" and not any(need["authority"].values())
        # Explicit operator-authored desire, not autonomous need discovery.
        desire={"schema":"janus.rex.desires.v1","authority":{"authority_delta":0},"requests":[{"desire_id":"r22-"+name,"status":"REQUESTED","module_id":"r22_"+name,"template":"json_projection","purpose":"Project immutable repair candidate identity for review","config":{"keys":["module_key","source_sha256","failure_receipt_sha256","repair_candidate_sha256"],"constants":{"status":"REVIEW_ONLY"}},"nexus":{"request_autorun":False}}]}
        root=a.out/name;root.mkdir()
        write(root/"desire.json",desire)
        subprocess.run([sys.executable,str(a.rex/"tools/demiurge_rex_director.py"),"--desires",str(root/"desire.json"),"--policy",str(a.rex/"rex/policy.json"),"--nexus-policy",str(a.rex/"rex/nexus_policy.json"),"--out-dir",str(root/"specs")],check=True,timeout=10,env={"PATH":"/usr/bin:/bin","PYTHONDONTWRITEBYTECODE":"1"})
        spec=read(root/"specs"/("r22_"+name+".json"))
        rex.validate_spec(policy,spec)
        source=rex.render(spec);errors=rex.audit_ast(ast.parse(source));assert not errors
        # Only deterministic source from the pinned allowlisted template is executed.
        scope={"__builtins__":{"isinstance":isinstance,"dict":dict,"TypeError":TypeError}}
        exec(compile(source,"<rex-projection>","exec"),scope)
        projection=asyncio.run(scope["run"](need))
        assert projection["projection"]["repair_candidate_sha256"]==need["repair_candidate_sha256"]
        assert projection["authority_delta"]==0
        (root/"candidate.py").write_text(source)
        # Full historical files were NOT audited/executed as patches: do not claim PASS_STATIC.
        passed_before=(b=={"value":True}) if name=="namespace_observer" else b=={"value":cpu}
        passed_after=(c=={"value":["lo"]}) if name=="namespace_observer" else c=={"value":cpu}
        review=monkey.evaluate(proposal={"origin":"historical_repair","baseline_sha256":base,"candidate_sha256":cand,"patch_class":"bounded_source_expression_replay"},audit_receipt={"status":"EXPRESSION_ONLY_NOT_FULL_SOURCE_AUDIT","source_sha256":cand},metric_receipt={"baseline_sha256":base,"candidate_sha256":cand,"execution_origin":"ci_test","direction":"maximize","baseline_metric":int(passed_before),"candidate_metric":int(passed_after),"metric_name":"historical_expression_replay"})
        assert review["decision"]=="HOLD" and not any(review["authority"].values())
        rows.append({"family":name,"baseline_sha256":base,"candidate_sha256":cand,"before_expression":oe,"after_expression":ne,"before":b,"after":c,"before_pass":passed_before,"after_pass":passed_after,"failure_observation":failure,"indus":need,"rex_projection_sha256":sha(source.encode()),"rex_projection":projection,"monkey":review,"lesson_origin":"PINNED_HISTORICAL_REPAIR_NOT_COPILOT","training_admission":False})
    # Explicitly not GOLEM R17.1's equality-task schema; requires engineering-specific native admission.
    packet={"schema":"janus.golem.engineering_curriculum_candidate.v1","scope":"two historical expression replays, correlated known fixes, not blind final test","rows":rows,"teacher_status":"HOLD_NO_VERIFIED_COPILOT_TEACHER_PACKET","golem_teacher_reference":"46a5d13e6d2b23fbddd0c2756acf4dfad371bd94","native_golem_training":False,"trainable_weights_updated":False,"training_admission":False,"parent_sha256":PARENT}
    write(a.out/"curriculum-candidate.json",packet)
    report={"schema":"janus.blueprint.ancestral.r22.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],"rex_pin":REX,"r21_manifest_sha256":cold["manifest_sha256"],"r21_losses":cold["losses"],"cases":rows,"curriculum_sha256":sha((a.out/"curriculum-candidate.json").read_bytes()),"network_interfaces":["lo"],"paid_calls":0,"teacher_calls":0,"optimizer_updates":0,"gs_delta":0,"production":False,"decision":"HISTORICAL_REPLAY_AND_REVIEW_ONLY"}
    write(a.out/"report.json",report)
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":report["source_commit"],"path":"report.json","blob":mem.gitblob((a.out/"report.json").read_bytes())},"run":report["run_id"],"scope":"PINNED_HISTORICAL_EXPRESSIONS","method":"REX_INDUS_MONKEY_REPLAY","skill":"engineering_repair_evidence","model_family":"NO_WEIGHT_UPDATE","parent":PARENT,"candidate":PARENT,"measurements":{"paired":{x["family"]:[x["before_pass"],x["after_pass"]] for x in rows}},"cost":mem.costs(optimizer_updates=0),"decision":"HOLD","decision_reason":"known historical fixes, not autonomous patch or independent neural training"}
    journal,added=mem.append([],raw);assert added and mem.verify_chain(journal)
    write(a.out/"journal.json",journal)
    print("R22_REPLAY",json.dumps({"cases":{x["family"]:[x["before_pass"],x["after_pass"]] for x in rows},"indus":len(rows),"rex":len(rows),"monkey":"HOLD","teacher":"HOLD","weights_changed":False},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("old19","new19","old21","new21","r19","r21","rex","journal","out"):p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())
