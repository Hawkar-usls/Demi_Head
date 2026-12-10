"""R1.5: diagnostic-driven curriculum, matched fixed control, protected inheritance.
Bounded authored task grammar, not autonomous reading of arbitrary documentation.
"""
import argparse
import ast
import hashlib
import itertools
import json
import os
import random
import sys
import time
from pathlib import Path
import torch
import blueprint_head as bp
import blueprint_visual_learning as vl
import blueprint_visual_autodidact as va
import blueprint_cross_organ as co

FAMILIES=("balanced","left_chain","right_chain")
STEPS=24
BATCH=8
R14_SHA="929640d0682d6fcb49f665cb926ad198b9205269d2cbd30e91870a7cca16534b"
R14_HEAD="726e804196f8beefc6c7fc2e18d1210c08302634"

def spec(family,depth,seed):
    rng=random.Random(seed)
    i=0
    def leaf(): return "accept" if rng.randrange(2) else "reject"
    def build(d):
        nonlocal i
        if d==0:return leaf()
        name=f"p{seed}_{i}";i+=1
        if family=="balanced":return [name,build(d-1),build(d-1)]
        if family=="left_chain":return [name,build(d-1),leaf()]
        return [name,leaf(),build(d-1)]
    # Force both outcomes so every lesson has a meaningful counterexample.
    for _ in range(32):
        i=0;tree=build(depth)
        if "accept" in str(tree) and "reject" in str(tree):return tree
    raise ValueError("empty contrast")

def build_manifest():
    # All splits frozen before optimizer updates. Final depth is unseen in new training.
    return {"scope":"SYNTHETIC_BOUNDED_DISCOVERY_OF_BRANCH_TOPOLOGIES",
            "families":{f:{"development":spec(f,2,101+i),
                           "training":[spec(f,3,201+i*10+j) for j in range(2)],
                           "final":spec(f,4 if f!="balanced" else 3,301+i)}
                        for i,f in enumerate(FAMILIES)},
            "final_topology_disjoint_for_all_families":False,
            "note":"Balanced final shares depth with training but differs in task instance. Chains increase depth."}

def materialize(m):
    return {f:{k:va.rows(v if k=="training" else [v]) for k,v in d.items()} for f,d in m["families"].items()}

def r13_rows(path, mem, critic):
    data=json.loads(path.read_text())
    rows=[]
    for organ,res in data["results"].items():
        for row in res["rows"]:
            v=ast.literal_eval(row["input"])
            if organ=="AUTODIDACT":
                d=isinstance(v,dict)
                c,t=(v.get("correct"),v.get("total")) if d else (None,None)
                ints=type(c) is int and type(t) is int
                vals={"mapping":d,"integer_fields":ints,"bounded":ints and 0<=c<=t,"nonzero":ints and t!=0}
                target=co.outcome(mem.validate_score,v)
            elif organ=="EGO":
                change,obs=v
                valid_sha=isinstance(change,str) and critic.SHA.fullmatch(change) is not None
                valid_obs=isinstance(obs,dict) and not (set(obs)-set(critic.EXAMS))
                valid_items=valid_obs and all(isinstance(x,dict) and x.get("verdict") in ("PASS","FAIL","UNKNOWN") and isinstance(x.get("receipt_sha256"),str) and critic.HEX64.fullmatch(x["receipt_sha256"]) is not None and x.get("change_sha")==change for x in obs.values())
                vals={"sha_format":valid_sha,"known_exams":valid_obs,"bound_items":valid_items}
                target=co.outcome(critic.review,change,obs)
            else:raise ValueError("unknown organ")
            g=co.chain(list(vals));alt=co.mutant(g,row["mutation_branch"])
            label=row["correct_index"]
            candidates=(g,alt) if label==0 else (alt,g)
            assert [bp.digest(x) for x in candidates]==row["graph_sha256"]
            assert bp.simulate(candidates[label],vals)["output"]==target
            rows.append((candidates,vals,target,label))
    assert len(rows)==52
    return rows

def setup(a):
    vl.seed()
    sys.path.insert(0,str(a.journal.resolve()))
    sys.path.insert(0,str(a.ego.resolve()))
    import janus_autodidact_method_memory as mem
    import critic
    r=json.loads((a.prior/"report.json").read_text())
    assert r["source_commit"]==R14_HEAD and r["decision"]=="SHADOW_CONFIRMED"
    assert va.sha(a.prior/"selected.pt")==r["selected_sha256"]==R14_SHA
    r12=json.loads((a.r12/"report.json").read_text())
    assert va.sha(a.r12/"candidate.pt")==r12["candidate_sha256"]
    catalog=va.curriculum(a.catalog)
    protect={"r12":vl.pairs(vl.dataset()["held_instance"]),
             "r13":r13_rows(a.r13/"cross_organ.json",mem,critic),
             "r14":va.rows(catalog["holdout"])}
    replay=vl.pairs(vl.dataset()["train"])+va.rows(catalog["train"])
    return protect,replay,mem

def score(m,groups):
    return {k:vl.assess(m,v) for k,v in groups.items()}

def diagnostic(m,rows):
    if not rows:raise ValueError("empty development set")
    with torch.no_grad():
        margins=[]
        errors=0
        for row in rows:
            s=vl.scores(m,row)
            errors+=int(s.argmax().item()!=row[-1])
            margins.append(float((s[0]-s[1]).abs()))
    return {"error_rate":errors/len(rows),"mean_abs_margin":sum(margins)/len(margins),"total":len(rows)}

def fit(a,bank,replay,adaptive):
    model=va.load(a.prior/"selected.pt")
    opt=torch.optim.AdamW(model.parameters(),lr=0.002)
    trace=[]
    for step in range(STEPS):
        diagnostics={f:diagnostic(model,bank[f]["development"]) for f in FAMILIES}
        chosen=max(FAMILIES,key=lambda f:(diagnostics[f]["error_rate"],-diagnostics[f]["mean_abs_margin"])) if adaptive else FAMILIES[step%len(FAMILIES)]
        # Same optimizer steps and batch size; both arms pay identical diagnostic work.
        rng=random.Random(1000+step)
        batch=rng.choices(bank[chosen]["training"],k=BATCH)+rng.choices(replay,k=4)
        opt.zero_grad()
        loss=torch.stack([torch.nn.functional.cross_entropy(vl.scores(model,row).unsqueeze(0),torch.tensor([row[-1]])) for row in batch]).mean()
        loss.backward();opt.step()
        trace.append({"step":step,"chosen":chosen,"diagnostics":diagnostics,"loss":float(loss.detach())})
    return model,trace

def assess_all(m,protect,bank):
    return {"protected":score(m,protect),"final":score(m,{f:bank[f]["final"] for f in FAMILIES})}

def losses(b,c):
    return {k:va.lost(b[k],c[k]) for k in b}

def total(d):return sum(v["correct"] for v in d.values())

def decision(base,adaptive,fixed,reference):
    old=losses(base["protected"],adaptive["protected"])
    inherited=losses(reference["protected"],adaptive["protected"])
    gain=total(adaptive["final"])-total(base["final"])
    benefit=total(adaptive["final"])-total(fixed["final"])
    ok=gain>0 and benefit>0 and not any(old.values()) and not any(inherited.values()) and not any(losses(base["final"],adaptive["final"]).values())
    return {"decision":"SHADOW_CONFIRMED" if ok else "HOLD_PARENT_RETAINED","gain":gain,"advantage_over_fixed":benefit,"retention_losses":old,"r12_reference_losses":inherited}

def train(a):
    start=time.monotonic()
    protect,replay,mem=setup(a)
    a.out.mkdir(parents=True,exist_ok=True)
    manifest=build_manifest();va.write(a.out/"manifest.json",manifest)
    bank=materialize(manifest)
    base=assess_all(va.load(a.prior/"selected.pt"),protect,bank)
    reference=assess_all(va.load(a.r12/"candidate.pt"),protect,bank)
    reports={}
    for name,adaptive in (("fixed",False),("adaptive",True)):
        model,trace=fit(a,bank,replay,adaptive)
        torch.save(model.state_dict(),a.out/(name+".pt"))
        reports[name]=assess_all(model,protect,bank)
        va.write(a.out/(name+"_trace.json"),trace)
    verdict=decision(base,reports["adaptive"],reports["fixed"],reference)
    chosen=a.out/"adaptive.pt" if verdict["decision"]=="SHADOW_CONFIRMED" else a.prior/"selected.pt"
    (a.out/"selected.pt").write_bytes(chosen.read_bytes())
    result={"schema":"janus.blueprint.discovery.r15.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],
            "scope":manifest["scope"],"manifest_sha256":va.sha(a.out/"manifest.json"),"parent_sha256":R14_SHA,
            "fixed_sha256":va.sha(a.out/"fixed.pt"),"adaptive_sha256":va.sha(a.out/"adaptive.pt"),"selected_sha256":va.sha(a.out/"selected.pt"),
            "steps_per_arm":STEPS,"batch_per_arm":BATCH+4,"wall_seconds":time.monotonic()-start,
            "base":base,"reference_r12":reference,"arms":reports,"verdict":verdict,
            "native_editor":False,"production_admission":False,"gs_delta":0}
    va.write(a.out/"report.json",result)
    print("R15",json.dumps({"verdict":verdict,"base":total(base["final"]),"adaptive":total(reports["adaptive"]["final"]),"fixed":total(reports["fixed"]["final"]),"total":sum(x["total"] for x in base["final"].values()),"selected_sha256":result["selected_sha256"]},sort_keys=True))

def verify(a):
    protect,replay,mem=setup(a)
    r=json.loads((a.out/"report.json").read_text())
    manifest=build_manifest()
    assert manifest==json.loads((a.out/"manifest.json").read_text()) and va.sha(a.out/"manifest.json")==r["manifest_sha256"]
    bank=materialize(manifest)
    base=assess_all(va.load(a.prior/"selected.pt"),protect,bank)
    reference=assess_all(va.load(a.r12/"candidate.pt"),protect,bank)
    assert base==r["base"] and reference==r["reference_r12"]
    for name in ("adaptive","fixed"):
        p=a.out/(name+".pt")
        assert va.sha(p)==r[name+"_sha256"] and assess_all(va.load(p),protect,bank)==r["arms"][name]
        trace=json.loads((a.out/(name+"_trace.json")).read_text())
        assert len(trace)==STEPS
        for i,row in enumerate(trace):
            d=row["diagnostics"]
            assert row["chosen"]==(max(FAMILIES,key=lambda f:(d[f]["error_rate"],-d[f]["mean_abs_margin"])) if name=="adaptive" else FAMILIES[i%len(FAMILIES)])
    v=decision(base,r["arms"]["adaptive"],r["arms"]["fixed"],reference)
    assert v==r["verdict"]
    assert va.sha(a.out/"selected.pt")==r["selected_sha256"]==(r["adaptive_sha256"] if v["decision"]=="SHADOW_CONFIRMED" else R14_SHA)
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":r["source_commit"],"path":"report.json","blob":mem.gitblob((a.out/"report.json").read_bytes())},
         "run":r["run_id"],"scope":r["scope"],"method":"DIAGNOSTIC_CURRICULUM_VS_FIXED","skill":"branch_topology_discovery","model_family":"GNN16",
         "parent":R14_SHA,"candidate":r["adaptive_sha256"],"measurements":{"class_deltas":mem.paired_metrics(base["final"],r["arms"]["adaptive"]["final"]),"verdict":v},
         "cost":mem.costs(wall_seconds=r["wall_seconds"],gradient_evaluations=2*STEPS,optimizer_updates=2*STEPS),
         "decision":"SHADOW_CONFIRMED" if v["decision"]=="SHADOW_CONFIRMED" else "HOLD","decision_reason":"bounded development-driven curriculum"}
    journal,added=mem.append([],raw)
    assert added and mem.verify_chain(journal) and not mem.append(journal,raw)[1]
    va.write(a.out/"journal.json",journal)
    va.write(a.out/"verification.json",{"replayed_metrics":True,"selection_policy_recounted":True,"training_trace_independently_reexecuted":False,"verdict":v,"gs_delta":0})
    print("R15_REPLAY",json.dumps(v,sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["train","verify"])
    for key in ("prior","r12","r13","catalog","journal","ego","out"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    (train if a.mode=="train" else verify)(a)
