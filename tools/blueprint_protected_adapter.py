"""R2.4A protected development-only adapter on existing native GOLEM parent.
No independent exam, live SWARM routing, or checkpoint promotion.
"""
import argparse, hashlib, json, os, random, time
from pathlib import Path
import torch
import torch.nn.functional as F
from torch import nn
import blueprint_genetic_cold as cold
import blueprint_engineering_genetic_memory as ref

FAMILIES=("synapse","feedback","selector","paradox")
def groups(split):
    rng=random.Random(2421 if split=="train" else 2422)
    result=[]
    for family in FAMILIES[:3] if split=="train" else FAMILIES:
        for i in range(16 if split=="train" else 8):
            n,m,q=rng.sample(range(100,999),3)
            a,b,c=f"n{n}",f"n{m}",f"n{q}"
            for change in (0,1):
                if family=="synapse":
                    e=[a,b if not change else c]
                    fact=f"nodes {a},{b}; edge {e[0]}->{e[1]}" if split=="train" else f"edge {e[0]}->{e[1]}; available {a},{b}"
                    options=("accept graph","reject graph");target=int(ref.graph_integrity([a,b],[e])!="PASS")
                elif family=="feedback":
                    event=a if change else b
                    fact=f"seen {a}; event {event}; failed true" if split=="train" else f"failure event {event}; prior event {a}"
                    options=("count event","ignore replay")
                    _,s=ref.feedback_event({"seen":{a:True},"streak":1},event,True);target=int(s!="OBSERVED")
                elif family=="selector":
                    score=n/100;loss=m/1000;val=q/1000;swarm=1.5 if change else .5
                    fact=f"score {score:.2f} loss {loss:.3f} val {val:.3f} swarm {swarm}" if split=="train" else f"swarm {swarm}; val {val:.3f}; loss {loss:.3f}; score {score:.2f}"
                    options=("rank model","reject metric");target=int(ref.rank_metrics(score,loss,val,swarm) is None)
                else:
                    ev={a:True,b:bool(change)}
                    fact=f"hypotheses {a}=true; {b}={str(bool(change)).lower()}"
                    options=("choose one","hold decision");target=int(ref.hypothesis_decision([a,b],ev)=="HOLD")
                assert target==change
                for rev in (0,1):
                    opts=options[::-1] if rev else options
                    result.append({"id":f"{split}:{family}:{i}:{change}:{rev}","group":f"{split}:{family}:{i}","family":family,"fact":fact,"options":list(opts),"label":target^rev})
    assert len({(r["fact"],tuple(r["options"])) for r in result})==len(result)
    return result

def feature(base,rows):
    inputs=[f"Task: {r['fact']}\nProposed: {opt}\nAssess:" for r in rows for opt in r["options"]]
    with torch.no_grad():
        z=torch.cat([cold.batch(base,inputs[i:i+16]) for i in range(0,len(inputs),16)])
        return F.layer_norm(z,(z.shape[-1],)).reshape(len(rows),2,-1)

def model(kind,width):
    return nn.Linear(width,1,bias=False) if kind=="linear" else nn.Sequential(nn.Linear(width,16),nn.Tanh(),nn.Linear(16,1,bias=False))
def scores(head,x):
    return head(x).squeeze(-1)
def metrics(rows,z):
    assert z.shape==(len(rows),2) and bool(z.isfinite().all())
    pred=z.argmax(-1).tolist();correct=[int(p==r["label"]) for p,r in zip(pred,rows)]
    assert len(rows)%4==0
    per={f:sum(c for r,c in zip(rows,correct) if r["family"]==f) for f in sorted({r["family"] for r in rows})}
    return {"correct":sum(correct),"total":len(rows),"per_family_correct":per,"all_four_correct":sum(all(correct[i:i+4]) for i in range(0,len(rows),4)),"groups":len(rows)//4,"reversal_pairs":sum(pred[i]!=pred[i+1] for i in range(0,len(rows),2)),"pair_count":len(rows)//2,"per_case":dict(zip([r["id"] for r in rows],correct))}

def prepare(native,r23,gnn):
    cold.offline();torch.set_num_threads(2);torch.manual_seed(242);torch.use_deterministic_algorithms(True)
    report=json.loads((r23/"report.json").read_bytes())
    assert report["genetic_memory_sha256"]==cold.sha(r23/"genetic-memory.json")=="b5184aab22e5b7aba1c61c6f55a44c24609423cf4905871b41bf6650206bdbc4"
    packet=json.loads((r23/"genetic-memory.json").read_bytes())
    assert packet["source_commit"]=="867c66844ab3aae05960d598a24d34a989f369ad" and packet["run_id"]=="48649305092"
    assert cold.sha(gnn)==cold.GNN
    parent=native/"janus_model/checkpoints/promoted.pt"
    base=cold.load(native,parent,cold.PIN)
    base.requires_grad_(False);base.eval()
    return parent,base

def train(a):
    parent,base=prepare(a.native,a.r23,a.gnn);a.out.mkdir(exist_ok=False)
    rows=groups("train");x=feature(base,rows);y=torch.tensor([r["label"] for r in rows])
    # Freeze all main model weights and use the same shared scorer for both candidates.
    state={k:v.detach().clone() for k,v in base.state_dict().items()}
    arms={}
    for kind in ("linear","mlp16"):
        torch.manual_seed(242);head=model(kind,x.shape[-1]);opt=torch.optim.AdamW(head.parameters(),lr=.003)
        rng=random.Random(242);start=time.process_time();losses=[]
        for _ in range(120):
            # Sample whole counterfactual groups, not individual positions.
            idx=[j for i in rng.sample(range(len(rows)//4),8) for j in range(4*i,4*i+4)]
            loss=F.cross_entropy(scores(head,x[idx]),y[idx]);assert bool(loss.isfinite())
            opt.zero_grad();loss.backward();opt.step();losses.append(float(loss.detach()))
        head.eval();p=a.out/(kind+".pt");torch.save(head.state_dict(),p)
        with torch.no_grad():m=metrics(rows,scores(head,x))
        arms[kind]={"sha256":cold.sha(p),"parameters":sum(v.numel() for v in head.parameters()),"steps":120,"cpu_seconds":time.process_time()-start,"loss_first":losses[0],"loss_last":losses[-1],"train_correct":m["correct"],"train_total":m["total"]}
    assert all(torch.equal(v,state[k]) for k,v in base.state_dict().items()) and cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    cold.dump(a.out/"manifest.json",{"schema":"janus.r24a.development.train.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],"parent_sha256":cold.PIN,"gnn_sha256":cold.GNN,"train_rows":len(rows),"train_sha256":hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),"arms":arms,"production":False,"training_admission":False})
    print("R24A_TRAIN",json.dumps(arms,sort_keys=True))

def evaluate(a):
    parent,base=prepare(a.native,a.r23,a.gnn);a.out.mkdir(exist_ok=False)
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    assert manifest["source_commit"]==os.environ["SOURCE_HEAD"] and manifest["run_id"]==os.environ["GITHUB_RUN_ID"]
    assert manifest["parent_sha256"]==cold.PIN and manifest["gnn_sha256"]==cold.GNN
    rows=groups("development");train_rows=groups("train")
    assert not {r["fact"] for r in rows}&{r["fact"] for r in train_rows}
    x=feature(base,rows)
    prompts=[f"Repair decision: {r['fact']}\nA: {r['options'][0]}\nB: {r['options'][1]}\nChoice:" for r in rows]
    with torch.no_grad():
        original=torch.cat([cold.batch(base,prompts[i:i+16])[:,[65,66]] for i in range(0,len(rows),16)])
        anchor=cold.anchor(base,a.native)
        before=metrics(rows,original);result={"frozen":before,"constant_a":metrics(rows,torch.tensor([[1.,0.]]*len(rows))),"constant_b":metrics(rows,torch.tensor([[0.,1.]]*len(rows))),"symbolic_oracle":len(rows)}
        for kind in ("linear","mlp16"):
            p=a.pack/(kind+".pt");assert cold.sha(p)==manifest["arms"][kind]["sha256"]
            head=model(kind,x.shape[-1]);head.load_state_dict(torch.load(p,map_location="cpu",weights_only=True),strict=True);head.eval()
            z=scores(head,x);r=metrics(rows,z)
            r["prior_correct_lost"]=sum(v and not r["per_case"][k] for k,v in before["per_case"].items())
            r["gain"]=r["correct"]-before["correct"];result[kind]=r
        restored=torch.cat([cold.batch(base,prompts[i:i+16])[:,[65,66]] for i in range(0,len(rows),16)])
        assert torch.equal(original,restored) and cold.anchor(base,a.native)==anchor
    assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    report={"schema":"janus.r24a.development.cold.v1","source_commit":manifest["source_commit"],"run_id":manifest["run_id"],"scores":result,"anchor_nll":anchor,"disabled_adapter_anchor_delta":0,"base_logits_unchanged":True,"checkpoint_unchanged":True,"optimizer_updates_cold":0,"teacher_calls":0,"gs_delta":0,"decision":"HOLD_INDEPENDENT_EXAM_AND_NATIVE_ROUTING","production":False,"scope":"same-author reference-generated development tasks, not independent exam; no SWARM runtime or NIMB promotion"}
    cold.dump(a.out/"report.json",report)
    print("R24A_DEVELOPMENT",json.dumps({k:({x:y for x,y in v.items() if x!="per_case"} if isinstance(v,dict) else v) for k,v in result.items()},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","evaluate"])
    for k in ("native","r23","gnn","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--pack",type=Path);a=p.parse_args()
    (train if a.mode=="train" else evaluate)(a)
