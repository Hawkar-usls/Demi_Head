"""R2.4C: bounded cross-domain constraint learning, not autonomous causal discovery.
Uses verified R2.3 reference functions as label oracle, explicit constraint schema.
No learned language/core changes or independent exam admission.
"""
import argparse, hashlib, json, os, random, time
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
import blueprint_genetic_cold as cold
import blueprint_protected_adapter as protected
import blueprint_engineering_genetic_memory as ref

FAMILIES=("synapse","selector","feedback","paradox")
MAX=4
def constraint(value,lo=None,hi=None):
    # Raw measurement and declared interval; no truth/violation bit.
    return [float(value),float(lo or 0),float(hi or 0),float(lo is not None),float(hi is not None)]
def build(f,seed,bad,nuisance=False):
    rng=random.Random(seed);a,b,c,d,e=[str(x) for x in rng.sample(range(10000,99999),5)]
    if nuisance:
        a,b,c,d,e=["rename_"+x for x in (a,b,c,d,e)]
    if f=="synapse":
        nodes=[a,b,c]
        variant=seed%2
        edge=[a,b] if not bad else ([a,d] if variant==0 else [a,a])
        if nuisance:nodes.reverse();edge.reverse()
        label=int(ref.graph_integrity(nodes,[edge])!="PASS")
        rules=[constraint(sum(x==edge[0] for x in nodes),1,1),
               constraint(sum(x==edge[1] for x in nodes),1,1),
               constraint(int(edge[0]==edge[1]),0,0)]
    elif f=="selector":
        score=rng.randrange(1,51)/10;loss=rng.randrange(1,51)/10;val=rng.randrange(1,51)/10;swarm=rng.randrange(1,10)/10
        variant=seed%3
        if bad:
            if variant==0:loss=-loss
            elif variant==1:val=-val
            else:swarm+=1.
        # Score is deliberately irrelevant to validity in this finite bounded range.
        if nuisance:score+=2.
        label=int(ref.rank_metrics(score,loss,val,swarm) is None)
        rules=[constraint(loss,0),constraint(val,0),constraint(swarm,0,1)]
    elif f=="feedback":
        seen={a:True,b:False,c:True};event=(a if seed%2 else b) if bad else d
        failed=bool(seed%2)
        if nuisance:seen=dict(reversed(list(seen.items())));failed=not failed
        _,status=ref.feedback_event({"seen":seen,"streak":seed%4},event,failed)
        label=int(status!="OBSERVED")
        rules=[constraint(sum(x==event for x in seen),0,0)]
    elif f=="paradox":
        opts=[a,b,c];ev={a:True,b:False,c:False}
        if bad:
            if seed%2:ev[b]=True
            else:ev[a]=False
        if nuisance:opts.reverse()
        label=int(ref.hypothesis_decision(opts,ev)=="HOLD")
        rules=[constraint(sum(ev.values()),1,1)]
    else:raise ValueError(f)
    if nuisance:rules.reverse()
    assert label==bad
    return rules,label
def rows(split):
    fs=FAMILIES[:2] if split=="train" else FAMILIES
    out=[]
    for f in fs:
        for seed in range(1000,1128) if split=="train" else range(9000,9032):
            for intervention in (0,1):
                for nuisance in (False,True):
                    rules,label=build(f,seed,intervention,nuisance)
                    out.append({"id":f"{split}:{f}:{seed}:{intervention}:{int(nuisance)}","family":f,"group":f"{f}:{seed}","rules":rules,"label":label})
    assert len({r["id"] for r in out})==len(out)
    return out
def encode(rows):
    data=[];mask=[]
    for r in rows:
        n=len(r["rules"]);assert 0<n<=MAX
        data.append(r["rules"]+[[0.]*5]*(MAX-n));mask.append([True]*n+[False]*(MAX-n))
    return torch.tensor(data),torch.tensor(mask,dtype=torch.bool)
class ConstraintNet(nn.Module):
    def __init__(self):
        super().__init__();self.local=nn.Sequential(nn.Linear(5,16),nn.Tanh(),nn.Linear(16,1));self.bias=nn.Parameter(torch.zeros(()))
    def forward(self,x,mask):
        z=self.local(x).squeeze(-1).masked_fill(~mask,-1e6)
        return z.max(dim=1).values+self.bias
def flat_control(x,mask):
    # Explicit symbolic reference, not a learned capability.
    v,lo,hi,haslo,hashi=x.unbind(-1)
    return (((v<lo)&haslo.bool() | (v>hi)&hashi.bool())&mask).any(-1).long()
def evaluate_scores(rows,pred):
    y=torch.tensor([r["label"] for r in rows]);correct=(pred==y).tolist()
    groups=[correct[i:i+4] for i in range(0,len(rows),4)]
    return {"correct":sum(correct),"total":len(rows),"all_four_correct":sum(all(g) for g in groups),"groups":len(groups),
            "nuisance_invariance":sum(int(pred[i]==pred[i+1]) for i in range(0,len(rows),2)),"nuisance_pairs":len(rows)//2,
            "intervention_flip":sum(int(pred[i]!=pred[i+2] and pred[i+1]!=pred[i+3]) for i in range(0,len(rows),4)),
            "families":{f:{"correct":sum(c for r,c in zip(rows,correct) if r["family"]==f),"total":sum(r["family"]==f for r in rows)} for f in sorted({r["family"] for r in rows})},
            "held_family_correct":sum(c for r,c in zip(rows,correct) if r["family"] in FAMILIES[2:]),
            "held_family_total":sum(r["family"] in FAMILIES[2:] for r in rows)}
def digest(rows):return hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
def prep(a):
    parent,base=protected.prepare(a.native,a.r23,a.gnn)
    return parent,base
def train(a):
    parent,base=prep(a);train=rows("train");x,mask=encode(train);y=torch.tensor([r["label"] for r in train],dtype=torch.float32)
    assert torch.equal(flat_control(x,mask),y.long())
    assert set(r["family"] for r in train)==set(FAMILIES[:2])
    a.out.mkdir(exist_ok=False);arms={}
    # Same initialization, identical batches. One arm uses intentionally group-shuffled labels.
    for arm in ("causal","shuffled"):
        torch.manual_seed(244);model=ConstraintNet();opt=torch.optim.AdamW(model.parameters(),lr=.006)
        rng=random.Random(244);target=y.clone()
        if arm=="shuffled":
            flips=random.Random(245)
            for i in range(0,len(train),4):
                if flips.random()<.5:target[i:i+4]=1-target[i:i+4]
        initial=[p.detach().clone() for p in model.parameters()];losses=[];start=time.process_time()
        for step in range(160):
            idx=[j for i in rng.sample(range(len(train)//4),16) for j in range(i*4,i*4+4)]
            loss=F.binary_cross_entropy_with_logits(model(x[idx],mask[idx]),target[idx])
            assert bool(loss.isfinite());opt.zero_grad();loss.backward();opt.step();losses.append(float(loss.detach()))
        p=a.out/(arm+".pt");torch.save(model.state_dict(),p)
        changed=sum(int((v!=old).sum()) for v,old in zip(model.parameters(),initial));assert changed>0
        with torch.no_grad():m=evaluate_scores(train,(model(x,mask)>0).long())
        arms[arm]={"sha256":cold.sha(p),"parameters":sum(v.numel() for v in model.parameters()),"changed":changed,"steps":160,"cpu_seconds":time.process_time()-start,"train_correct_true_labels":m["correct"],"loss_first":losses[0],"loss_last":losses[-1]}
    assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    cold.dump(a.out/"manifest.json",{"schema":"janus.r24c.train.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],"parent_sha256":cold.PIN,"gnn_sha256":cold.GNN,"train_hash":digest(train),"train_rows":len(train),"arms":arms,"admission":False})
    print("R24C_TRAIN",json.dumps(arms,sort_keys=True))
def evaluate(a):
    parent,base=prep(a);a.out.mkdir(exist_ok=False);dev=rows("development");train=rows("train");x,mask=encode(dev)
    assert not {r["group"] for r in train}&{r["group"] for r in dev}
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    assert manifest["source_commit"]==os.environ["SOURCE_HEAD"] and manifest["run_id"]==os.environ["GITHUB_RUN_ID"]
    assert manifest["train_hash"]==digest(train) and manifest["parent_sha256"]==cold.PIN and manifest["gnn_sha256"]==cold.GNN
    with torch.no_grad():
        anchor=cold.anchor(base,a.native);original=cold.batch(base,["Engineering review."])
        result={"constant_accept":evaluate_scores(dev,torch.zeros(len(dev),dtype=torch.long)),
                "symbolic":evaluate_scores(dev,flat_control(x,mask))}
        assert result["symbolic"]["correct"]==len(dev)
        torch.manual_seed(244);m=ConstraintNet();result["untrained"]=evaluate_scores(dev,(m(x,mask)>0).long())
        for name in ("causal","shuffled"):
            p=a.pack/(name+".pt");assert cold.sha(p)==manifest["arms"][name]["sha256"]
            m=ConstraintNet();m.load_state_dict(torch.load(p,map_location="cpu",weights_only=True),strict=True);m.eval()
            result[name]=evaluate_scores(dev,(m(x,mask)>0).long())
            if name=="causal":
                # Remove the observed measurement, keep declared constraints and masks.
                ablation=x.clone();ablation[:,:,0]=0
                result["measurement_removed"]=evaluate_scores(dev,(m(ablation,mask)>0).long())
        assert torch.equal(original,cold.batch(base,["Engineering review."])) and cold.anchor(base,a.native)==anchor
    assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    report={"schema":"janus.r24c.development.cold.v1","source_commit":manifest["source_commit"],"run_id":manifest["run_id"],"scores":result,"held_families":["feedback","paradox"],"core_unchanged":True,"anchor_delta":0,"optimizer_updates_cold":0,"teacher_calls":0,"gs_delta":0,"decision":"HOLD_INDEPENDENT_EXAM_AND_NATIVE_ROUTING","production":False,"scope":"explicit constraint schema + trained shared local scorer and fixed max aggregation; authored counterfactuals, not causal discovery or autonomous repair"}
    cold.dump(a.out/"report.json",report);print("R24C_DEVELOPMENT",json.dumps(result,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","evaluate"])
    for k in ("native","r23","gnn","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--pack",type=Path);a=p.parse_args();(train if a.mode=="train" else evaluate)(a)
