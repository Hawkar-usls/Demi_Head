"""Bounded document-index curriculum and protected graph skill acquisition.
The authored lesson templates are not learned natural language understanding.
"""
import argparse
import hashlib
import itertools
import json
import os
import random
import sys
import time
from copy import deepcopy
from pathlib import Path
import torch
import blueprint_head as bp
import blueprint_monkey as mp
import blueprint_visual_learning as vl
import blueprint_cross_organ as co

REGISTRY_BLOB="c463dd18e8c4abd98dabe04b0d216325894d4dee"
PRIOR_HEAD="0a4dd767c4233f7addc52c92d40801e5135f4a89"
STEPS=24

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def gitblob(path):
    raw=path.read_bytes()
    return hashlib.sha1(("blob %d"%len(raw)).encode()+b"\0"+raw).hexdigest()
def write(path,obj): path.write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n")

def make_tree(spec):
    nodes=[{"id":"start","kind":"BeginPlay","params":{}}]
    links=[]
    def add(i,k,**p): nodes.append({"id":i,"kind":k,"params":p})
    def connect(a,p,b,q): links.append({"from":[a,p],"to":[b,q]})
    def emit(tree,path):
        i="n"+path
        if isinstance(tree,str):
            add(i,"PrintString",text=tree)
        else:
            name,t,f=tree
            add(i,"Branch")
            v="v"+path
            add(v,"BoolInput",name=name)
            connect(v,"value",i,"condition")
            connect(i,"true",emit(t,path+"t"),"exec")
            connect(i,"false",emit(f,path+"f"),"exec")
        return i
    connect("start","then",emit(spec,"r"),"exec")
    g={"schema":bp.SCHEMA,"nodes":nodes,"links":links}
    bp.validate(g)
    return g

def interpret(spec,values):
    while not isinstance(spec,str):
        spec=spec[1] if values[spec[0]] else spec[2]
    return [spec]

def compile_lesson(spec):
    g=make_tree(spec)
    names=sorted({n["params"]["name"] for n in g["nodes"] if n["kind"]=="BoolInput"})
    rows=[]
    for bits in itertools.product((False,True),repeat=len(names)):
        vals=dict(zip(names,bits))
        expected=interpret(spec,vals)
        assert bp.simulate(g,vals)["output"]==expected
        for n in g["nodes"]:
            if n["kind"]!="Branch": continue
            bad=deepcopy(g)
            edges=[e for e in bad["links"] if e["from"][0]==n["id"] and e["from"][1] in ("true","false")]
            edges[0]["to"],edges[1]["to"]=edges[1]["to"],edges[0]["to"]
            if bp.simulate(bad,vals)["output"]==expected: continue
            patch=mp.propose(bad,g,bp.digest(bad))
            assert mp.replay(bad,patch)==g and mp.rollback(g,bad,patch)==bad
            rows.extend([((bad,g),vals,expected,1),((g,bad),vals,expected,0)])
    return rows

def curriculum(catalog):
    assert gitblob(catalog)==REGISTRY_BLOB,"CATALOG_DRIFT"
    index=json.loads(catalog.read_text())
    assert index["schema"]=="janus.blueprint.version_library.v1"
    tutorial=next(x for x in index["tutorials"] if x["name"]=="Blueprint Fundamentals")
    # Machine-compiled templates authored from indexed topic, not raw documentation.
    train=[["a",["b","accept","reject"],["c","reject","accept"]],
           ["a",["b","reject","accept"],["c","accept","reject"]]]
    hold=[["q",["r",["s","accept","reject"],"reject"],["t","reject",["u","accept","reject"]]],
          ["x","reject",["y",["z","accept","reject"],["w","reject","accept"]]]]
    return {"catalog_blob":REGISTRY_BLOB,"lesson_source":tutorial["url"],
            "scope":"AUTHORED_CURRICULUM_FROM_INDEX__SYNTHETIC_GRAPH_TASKS",
            "train":train,"holdout":hold,"holdout_shape_unseen_in_train":True}

def rows(specs):
    return [row for spec in specs for row in compile_lesson(spec)]

def unique_subset(rows,n,seed):
    return random.Random(seed).sample(rows,min(n,len(rows)))

def load(path):
    m=vl.GraphNet()
    m.load_state_dict(torch.load(path,weights_only=True))
    return m

def evaluate(m,old,new):
    return {"retention":vl.assess(m,old),"novel":vl.assess(m,new)}

def lost(before,after):
    return sum(a and not b for a,b in zip(before["per_case"],after["per_case"]))

def train(a):
    vl.seed()
    start=time.monotonic()
    a.out.mkdir(parents=True,exist_ok=True)
    prior=json.loads((a.prior/"report.json").read_text())
    assert prior["source_commit"]==PRIOR_HEAD
    assert sha(a.prior/"candidate.pt")==prior["candidate_sha256"]
    manifest=curriculum(a.catalog)
    write(a.out/"curriculum.json",manifest)
    tr=rows(manifest["train"]); held=rows(manifest["holdout"])
    assert tr and held
    old=vl.pairs(vl.dataset()["held_instance"])
    # Separate legacy training replay from legacy retention exam.
    replay=vl.pairs(vl.dataset()["train"])
    model=load(a.prior/"candidate.pt")
    before=evaluate(model,old,held)
    opt=torch.optim.AdamW(model.parameters(),lr=0.003)
    for i in range(STEPS):
        batch=unique_subset(tr,12,i)+unique_subset(replay,4,100+i)
        opt.zero_grad()
        loss=torch.stack([torch.nn.functional.cross_entropy(vl.scores(model,r).unsqueeze(0),torch.tensor([r[-1]])) for r in batch]).mean()
        loss.backward()
        opt.step()
    torch.save(model.state_dict(),a.out/"candidate.pt")
    after=evaluate(model,old,held)
    parent=load(a.prior/"candidate.pt")
    delta=sum(int((v!=parent.state_dict()[k]).sum()) for k,v in model.state_dict().items())
    losses=lost(before["retention"],after["retention"])
    gain=after["novel"]["correct"]-before["novel"]["correct"]
    # Any negative outcome retains parent. No adaptive use of held-out labels during training.
    admitted=delta>0 and gain>0 and losses==0 and lost(before["novel"],after["novel"])==0
    selected=a.out/"selected.pt"
    selected.write_bytes((a.out/"candidate.pt" if admitted else a.prior/"candidate.pt").read_bytes())
    assert admitted or sha(selected)==prior["candidate_sha256"]
    report={"schema":"janus.blueprint.visual_autodidact.r14.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],
            "scope":manifest["scope"],"curriculum_sha256":sha(a.out/"curriculum.json"),
            "parent_sha256":prior["candidate_sha256"],"candidate_sha256":sha(a.out/"candidate.pt"),"selected_sha256":sha(selected),
            "steps":STEPS,"changed_parameters":delta,"train_rows":len(tr),"before":before,"after":after,
            "retention_losses":losses,"novel_gain":gain,"symbolic_novel_correct":len(held),
            "decision":"SHADOW_CONFIRMED" if admitted else "HOLD_PARENT_RETAINED",
            "wall_seconds":time.monotonic()-start,"full_r13_retention_verified":False,
            "native_editor":False,"production_admission":False,"gs_delta":0}
    write(a.out/"report.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("before","after")},sort_keys=True))

def verify(a):
    vl.seed()
    r=json.loads((a.out/"report.json").read_text())
    manifest=curriculum(a.catalog)
    assert manifest==json.loads((a.out/"curriculum.json").read_text())
    assert sha(a.out/"curriculum.json")==r["curriculum_sha256"]
    assert sha(a.prior/"candidate.pt")==r["parent_sha256"]
    assert sha(a.out/"candidate.pt")==r["candidate_sha256"]
    assert sha(a.out/"selected.pt")==r["selected_sha256"]
    old=vl.pairs(vl.dataset()["held_instance"]); held=rows(manifest["holdout"])
    b=evaluate(load(a.prior/"candidate.pt"),old,held)
    c=evaluate(load(a.out/"candidate.pt"),old,held)
    assert b==r["before"] and c==r["after"]
    admitted=r["changed_parameters"]>0 and c["novel"]["correct"]>b["novel"]["correct"] and lost(b["retention"],c["retention"])==0 and lost(b["novel"],c["novel"])==0
    assert r["decision"]==("SHADOW_CONFIRMED" if admitted else "HOLD_PARENT_RETAINED")
    assert r["selected_sha256"]==(r["candidate_sha256"] if admitted else r["parent_sha256"])
    sys.path.insert(0,str(a.journal.resolve()))
    import janus_autodidact_method_memory as mem
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":r["source_commit"],"blob":mem.gitblob((a.out/"report.json").read_bytes()),"path":"report.json"},
         "run":r["run_id"],"scope":r["scope"],"method":"PROTECTED_REPLAY_ADAMW","skill":"branch_composition","model_family":"GNN16",
         "parent":r["parent_sha256"],"candidate":r["candidate_sha256"],"measurements":{"class_deltas":mem.paired_metrics(b,c),"retention_losses":r["retention_losses"]},
         "cost":mem.costs(wall_seconds=r["wall_seconds"],gradient_evaluations=STEPS,optimizer_updates=STEPS),
         "decision":"SHADOW_CONFIRMED" if admitted else "HOLD","decision_reason":"bounded synthetic graph families only"}
    journal,added=mem.append([],raw)
    assert added and mem.verify_chain(journal) and not mem.append(journal,raw)[1]
    write(a.out/"journal.json",journal)
    write(a.out/"verification.json",{"replayed":True,"selected_sha256":r["selected_sha256"],"decision":r["decision"],"journal_head":mem.verify_chain(journal),"gs_delta":0})
    print("R14_REPLAY",r["decision"],"novel",b["novel"]["correct"],c["novel"]["correct"],"of",c["novel"]["total"])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["train","verify"])
    for name in ("prior","catalog","out","journal"):
        p.add_argument("--"+name,type=Path,required=name!="journal")
    a=p.parse_args()
    (train if a.mode=="train" else verify)(a)
