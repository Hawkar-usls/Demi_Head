"""R2.4D frozen cross-domain transfer into original Blueprint, INDUS and proposal evaluator.
Authored bounded fixtures, not production failures, independent exam or patch admission.
No optimizer. The R2.4C candidate is read-only and remains rejected.
"""
import argparse, copy, hashlib, json, os, random
from pathlib import Path
import torch
import blueprint_causal_constraint_adapter as prior
import blueprint_genetic_cold as cold
import blueprint_head as bp
from blueprint_engineering_genetic_memory import indus, monkey

PARENT="7e7aa77dd5a6b2beb0848b01f179d02f2b1dd2457817898f9cf50bd94cd8fdac"
SHUFFLED="59dd62fa0a4f3427afa255102a60d6bb68e51c99cc0df4337155e0118fa0f67a"
FAMILIES=("blueprint_input_cardinality","indus_request_contract","patch_evaluator_binding")
def cases():
    rows=[]
    for f in FAMILIES:
        for seed in range(32000,32032):
            variant=seed%2
            for bad in (0,1):
                for nuisance in (0,1):
                    rng=random.Random(seed)
                    a=hashlib.sha256(f"source:{seed}:{nuisance}".encode()).hexdigest()
                    b=hashlib.sha256(f"failure:{seed}:{nuisance}".encode()).hexdigest()
                    if f==FAMILIES[0]:
                        g=bp.compile_intent({"condition":f"ready_{seed}_{nuisance}","if_true":"review","if_false":"hold"})
                        if bad:
                            if variant:g["links"].append(copy.deepcopy(g["links"][1]))
                            else:g["links"].pop(1)
                        if nuisance:
                            g["nodes"].reverse();g["links"].reverse()
                        try:bp.validate(g);label=0
                        except ValueError:label=1
                        rules=[prior.constraint(sum(x["to"]==["branch","condition"] for x in g["links"]),1,1),
                               prior.constraint(sum(x["to"]==["branch","exec"] for x in g["links"]),1,1)]
                    elif f==FAMILIES[1]:
                        source=a[:-1] if bad and variant==0 else a
                        reason="" if bad and variant==1 else ("  evidence  " if nuisance else "evidence")
                        req=indus.build(module_key=f"module_{seed}_{nuisance}",source_sha256=source,failure_receipt_sha256=b,reason=reason)
                        label=int(req["status"]!="REPAIR_CANDIDATE")
                        rules=[prior.constraint(len(source),64,64),prior.constraint(len(b),64,64),
                               prior.constraint(len(reason.split()),1)]
                    else:
                        before=rng.randrange(0,4)
                        after=before+(0 if bad and variant==0 else rng.randrange(1,4))
                        audit_source=a if bad and variant==1 else b
                        if nuisance:before+=1;after+=1
                        p={"origin":"janus","baseline_sha256":a,"candidate_sha256":b,"patch_class":"bounded_fixture"}
                        audit={"status":"PASS_STATIC","source_sha256":audit_source}
                        metric={"candidate_sha256":b,"baseline_sha256":a,"execution_origin":"ci_test","direction":"maximize",
                                "baseline_metric":before,"candidate_metric":after,"metric_name":"fixture"}
                        evaluated=monkey.evaluate(proposal=p,audit_receipt=audit,metric_receipt=metric)
                        label=int(evaluated["decision"]!="ELIGIBLE_FOR_HUMAN_REVIEW")
                        # Integer improvement is a raw difference, exact hash equality a primitive.
                        rules=[prior.constraint(after-before,1),prior.constraint(int(audit_source==b),1,1),
                               prior.constraint(int(a==b),0,0)]
                    assert label==bad
                    if nuisance:rules.reverse()
                    rows.append({"id":f"{f}:{seed}:{bad}:{nuisance}","family":f,"group":f"{f}:{seed}","rules":rules,"label":label})
    assert len({r["id"] for r in rows})==len(rows)
    return rows
def measure(rows,pred):
    r=prior.evaluate_scores(rows,pred)
    # These are novel domains, not R2.4C's old held families.
    r.pop("held_family_correct",None);r.pop("held_family_total",None)
    r["false_accept"]=sum(int(p==0 and row["label"]==1) for p,row in zip(pred.tolist(),rows))
    r["false_reject"]=sum(int(p==1 and row["label"]==0) for p,row in zip(pred.tolist(),rows))
    return r
def main(a):
    parent,base=prior.prep(a);a.out.mkdir(exist_ok=False)
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    assert manifest["run_id"]=="48672356483" and manifest["source_commit"]=="2a6f4a02c9f78442d406b538d06e948a743c22fd"
    assert manifest["parent_sha256"]==cold.PIN and manifest["gnn_sha256"]==cold.GNN
    rows=cases();x,mask=prior.encode(rows)
    with torch.no_grad():
        anchor=cold.anchor(base,a.native);original=cold.batch(base,["Engineering review."])
        result={"symbolic":measure(rows,prior.flat_control(x,mask)),
                "constant_accept":measure(rows,torch.zeros(len(rows),dtype=torch.long)),
                "constant_hold":measure(rows,torch.ones(len(rows),dtype=torch.long))}
        assert result["symbolic"]["correct"]==len(rows)
        torch.manual_seed(244);m=prior.ConstraintNet();result["untrained"]=measure(rows,(m(x,mask)>0).long())
        for name,sha in (("causal",PARENT),("shuffled",SHUFFLED)):
            p=a.pack/(name+".pt")
            assert manifest["arms"][name]["sha256"]==cold.sha(p)==sha
            m=prior.ConstraintNet();m.load_state_dict(torch.load(p,map_location="cpu",weights_only=True),strict=True);m.eval()
            result[name]=measure(rows,(m(x,mask)>0).long())
            if name=="causal":
                z=x.clone();z[:,:,0]=0
                result["measurement_removed"]=measure(rows,(m(z,mask)>0).long())
        assert torch.equal(original,cold.batch(base,["Engineering review."])) and cold.anchor(base,a.native)==anchor
    assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    report={"schema":"janus.r24d.frozen_transfer.v1","run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["SOURCE_HEAD"],
            "parent_run":48672356483,"candidate_sha256":PARENT,"controls":result,"fixtures":len(rows),
            "fixtures_sha256":prior.digest(rows),"optimizer_updates":0,"teacher_calls":0,"base_unchanged":True,
            "gs_delta":0,"decision":"HOLD_NO_INDEPENDENT_ADMISSION","scope":"authored fixtures executed on original interfaces, explicit constraint extraction; no actual repair, no autonomous causal discovery or production promotion"}
    cold.dump(a.out/"report.json",report);print("R24D_TRANSFER",json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("native","r23","gnn","pack","out"):p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())
