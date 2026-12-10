"""R1.6: source-backed Boolean macro discovery using original organ APIs.
Known finite operator hypotheses; no arbitrary new primitive synthesis or UE runtime.
"""
import argparse
import hashlib
import itertools
import json
import os
import sys
from pathlib import Path
import torch
import blueprint_head as bp
import blueprint_monkey as mp
import blueprint_visual_learning as vl
import blueprint_visual_autodidact as va
import blueprint_visual_discovery as vd

SOURCE="https://dev.epicgames.com/documentation/en-us/unreal-engine/BlueprintAPI/Math/Boolean"
# Independently authored semantics of documented Boolean operators, not copied documentation.
OPS={"AND":lambda a,b:a and b,"OR":lambda a,b:a or b,"XOR":lambda a,b:a!=b,
     "NAND":lambda a,b:not(a and b),"NOR":lambda a,b:not(a or b),
     "NOT_A":lambda a,b:not a}
CASES=list(itertools.product((False,True),repeat=2))
PINS={"akinator":"e401f66a2ecece8def6aabf021720d0fa326706e","beetle":"490ff71eab4c59cb6eeb98aef431c43f08ecf4c2","tachyon":"6e9ae702d1ab56a5e3c4b95f2112203b147ea827"}
R15_HEAD="41f88fe025500db1eaf37c510649ec70bd899d92"
def hash_obj(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def imports(a):
    for p in (a.akinator,a.beetle,a.tachyon):sys.path.insert(0,str(p.resolve()))
    import akinator_universal as ak
    import beetle_runtime_consumer as beetle
    from tachyon_engine import TachyonEngine
    return ak,beetle,TachyonEngine

def discover(ak,beetle,TachyonEngine):
    known=set(bp.PINS)
    hypotheses=[k for k in OPS if k not in known]
    batch=hash_obj(hypotheses)[:20]
    items=[{"schema":"janus.beetle.repo_memory_item.v1","target_repository":beetle.REPOSITORY,
           "epistemic_status":"DISCOVERY_INBOX__UNVERIFIED__NO_PROOF_AUTHORITY",
           "url":SOURCE,"title":"Blueprint Boolean operators","candidate_id":"boolean-macros",
           "context_id":"BLUEPRINT_R16","direction_id":"visual_logic","score":1}]
    packet={"schema":"janus.beetle.repo_memory_batch.v1","target_repository":beetle.REPOSITORY,
            "batch_id":batch,"claim_ceiling":beetle.CLAIM_CEILING,"items":items}
    entry={"batch_id":batch,"sequence":1,"sha256":beetle.digest(beetle.canonical_bytes(packet))}
    triage=beetle.triage(packet,entry,va.sha(Path(beetle.__file__)))
    assert len(triage["research_routes"])==1 and not triage["capabilities"]["is_direct_gradient_signal"]
    questions=[ak.Question(str(i),"boolean",frozenset(k for k in hypotheses if OPS[k](*case)),1) for i,case in enumerate(CASES)]
    engine=TachyonEngine.__new__(TachyonEngine)
    engine.trained=False;engine.model=None
    assert engine.predict_outcome({}) is None
    macros={}
    for hidden in hypotheses:
        inquiry=ak.Inquiry(hypotheses,4,"MONKEY_PATCHER",["boolean"])
        while len(inquiry.remaining)>1:
            event=inquiry.propose(questions)
            assert event is not None
            idx=int(event["payload"]["question"])
            answer=OPS[hidden](*CASES[idx])
            receipt={"index":idx,"answer":answer,"source":SOURCE,"kind":"LOCAL_BOOLEAN_ORACLE"}
            inquiry.observe(answer,receipt,lambda q,b,r:r["index"]==int(q.id) and r["answer"]==b and b==OPS[hidden](*CASES[int(q.id)]))
        result=inquiry.result()
        assert result["remaining"]==[hidden]
        # Compose a macro by lowering the inferred truth table to the existing typed graph grammar.
        label=lambda x:"accept" if x else "reject"
        op=OPS[result["remaining"][0]]
        spec=["a",["b",label(op(True,True)),label(op(True,False))],
                   ["b",label(op(False,True)),label(op(False,False))]]
        graph=va.make_tree(spec)
        checks=[]
        for x,y in CASES:
            vals={"a":x,"b":y};expected=[label(OPS[hidden](x,y))]
            assert bp.simulate(graph,vals)["output"]==expected
            checks.append({"values":vals,"expected":expected})
        macros[hidden]={"inquiry":result,"spec":spec,"graph":graph,"checks":checks}
    return {"source":SOURCE,"known_ir_nodes":sorted(known),"beetle":triage,
            "tachyon":{"prediction":None,"status":"HOLD_NO_DOMAIN_TRAINED_WEIGHTS"},
            "macros":macros}

def run(a):
    vl.seed()
    ak,beetle,engine=imports(a)
    discovery=discover(ak,beetle,engine)
    protect,replay,mem=vd.setup(a)
    prev=json.loads((a.r15/"report.json").read_text())
    assert prev["source_commit"]==R15_HEAD and prev["verdict"]["decision"]=="HOLD_PARENT_RETAINED"
    assert va.sha(a.r15/"selected.pt")==prev["selected_sha256"]==vd.R14_SHA
    parent=va.load(a.r15/"selected.pt")
    # Train on AND/OR/NAND/NOR, hold out XOR and NOT_A as distinct truth tables.
    # No neural model is involved in macro compilation. Neural task is repair ranking only.
    train=va.rows([discovery["macros"][k]["spec"] for k in ("AND","OR","NAND","NOR")])
    held=va.rows([discovery["macros"][k]["spec"] for k in ("XOR","NOT_A")])
    assert train and held
    # Prior R1.5 final cohort is protected as well, with parent R1.4 retained.
    bank=vd.materialize(vd.build_manifest())
    protect["r15"]=sum([bank[f]["final"] for f in vd.FAMILIES],[])
    dev=vl.assess(parent,train)
    # Only training-side observations govern the update budget; held operations are not read until after training.
    forecast={"status":"TACHYON_ABSTAIN","predicted_gain":None,"development_errors":dev["total"]-dev["correct"]}
    a.out.mkdir(parents=True,exist_ok=True)
    va.write(a.out/"precommit.json",{"forecast":forecast,"parent_sha256":vd.R14_SHA,"training_ops":["AND","OR","NAND","NOR"],"held_ops":["XOR","NOT_A"],"steps":12 if forecast["development_errors"]>0 else 0,"discovery_sha256":hash_obj(discovery)})
    model=va.load(a.r15/"selected.pt")
    opt=torch.optim.AdamW(model.parameters(),lr=0.001)
    # If no open error exists, abstain from unnecessary updates.
    steps=12 if forecast["development_errors"]>0 else 0
    for i in range(steps):
        batch=va.unique_subset(train,8,i)+va.unique_subset(replay,4,100+i)
        opt.zero_grad()
        loss=torch.stack([torch.nn.functional.cross_entropy(vl.scores(model,r).unsqueeze(0),torch.tensor([r[-1]])) for r in batch]).mean()
        loss.backward();opt.step()
    torch.save(model.state_dict(),a.out/"candidate.pt")
    before={"protected":vd.score(parent,protect),"novel":vl.assess(parent,held)}
    after={"protected":vd.score(model,protect),"novel":vl.assess(model,held)}
    losses=vd.losses(before["protected"],after["protected"])
    gain=after["novel"]["correct"]-before["novel"]["correct"]
    admitted=steps>0 and gain>0 and not any(losses.values()) and va.lost(before["novel"],after["novel"])==0
    (a.out/"selected.pt").write_bytes((a.out/"candidate.pt" if admitted else a.r15/"selected.pt").read_bytes())
    report={"schema":"janus.blueprint.generative_curiosity.r16.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],
            "scope":"SOURCE_INDEXED_BOOLEAN_MACRO_COMPOSITION_AND_NEURAL_REPAIR_SHADOW",
            "pins":PINS,"discovery_sha256":hash_obj(discovery),"precommit_sha256":va.sha(a.out/"precommit.json"),
            "parent_sha256":vd.R14_SHA,"candidate_sha256":va.sha(a.out/"candidate.pt"),"selected_sha256":va.sha(a.out/"selected.pt"),
            "before":before,"after":after,"steps":steps,"gain":gain,"retention_losses":losses,
            "decision":"SHADOW_CONFIRMED" if admitted else "HOLD_PARENT_RETAINED","forecast":forecast,
            "native_editor":False,"production_admission":False,"gs_delta":0}
    va.write(a.out/"discovery.json",discovery);va.write(a.out/"report.json",report)
    print("R16",json.dumps({"macros":len(discovery["macros"]),"truth_checks":sum(len(m["checks"]) for m in discovery["macros"].values()),"before":before["novel"]["correct"],"after":after["novel"]["correct"],"total":after["novel"]["total"],"decision":report["decision"],"steps":steps,"retention_losses":losses,"forecast":forecast},sort_keys=True))

def verify(a):
    vl.seed()
    ak,beetle,engine=imports(a)
    d=discover(ak,beetle,engine)
    r=json.loads((a.out/"report.json").read_text())
    assert d==json.loads((a.out/"discovery.json").read_text()) and hash_obj(d)==r["discovery_sha256"]
    assert va.sha(a.out/"precommit.json")==r["precommit_sha256"]
    assert va.sha(a.out/"candidate.pt")==r["candidate_sha256"]
    protect,replay,mem=vd.setup(a)
    bank=vd.materialize(vd.build_manifest())
    protect["r15"]=sum([bank[f]["final"] for f in vd.FAMILIES],[])
    held=va.rows([d["macros"][k]["spec"] for k in ("XOR","NOT_A")])
    b=va.load(a.r15/"selected.pt");c=va.load(a.out/"candidate.pt")
    before={"protected":vd.score(b,protect),"novel":vl.assess(b,held)}
    after={"protected":vd.score(c,protect),"novel":vl.assess(c,held)}
    assert before==r["before"] and after==r["after"]
    losses=vd.losses(before["protected"],after["protected"])
    gain=after["novel"]["correct"]-before["novel"]["correct"]
    admitted=r["steps"]>0 and gain>0 and not any(losses.values()) and va.lost(before["novel"],after["novel"])==0
    assert losses==r["retention_losses"] and gain==r["gain"]
    assert r["decision"]==("SHADOW_CONFIRMED" if admitted else "HOLD_PARENT_RETAINED")
    assert va.sha(a.out/"selected.pt")==r["selected_sha256"]==(r["candidate_sha256"] if admitted else vd.R14_SHA)
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":r["source_commit"],"path":"report.json","blob":mem.gitblob((a.out/"report.json").read_bytes())},
         "run":r["run_id"],"scope":r["scope"],"method":"BOOLEAN_MACRO_REPAIR","skill":"truth_table_graph_composition","model_family":"GNN16",
         "parent":vd.R14_SHA,"candidate":r["candidate_sha256"],"measurements":{"class_deltas":mem.paired_metrics({"novel":before["novel"]},{"novel":after["novel"]}),"retention_losses":losses},
         "cost":mem.costs(gradient_evaluations=r["steps"],optimizer_updates=r["steps"]),
         "decision":"SHADOW_CONFIRMED" if admitted else "HOLD","decision_reason":"bounded Boolean macro grammar; no native editor"}
    journal,added=mem.append([],raw);assert added and mem.verify_chain(journal)
    va.write(a.out/"journal.json",journal)
    va.write(a.out/"verification.json",{"replayed":True,"decision":r["decision"],"gs_delta":0})
    print("R16_REPLAY",r["decision"])

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","verify"])
    for k in ("prior","r12","r13","r15","catalog","journal","ego","akinator","beetle","tachyon","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();(run if a.mode=="train" else verify)(a)
