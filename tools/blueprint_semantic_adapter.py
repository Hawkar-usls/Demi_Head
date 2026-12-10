"""R2.4B relational engineering representation. Development only, no admission."""
import argparse, hashlib, json, os, random, time
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
import blueprint_genetic_cold as cold
import blueprint_protected_adapter as old
import blueprint_engineering_genetic_memory as ref

FAMILIES=("synapse","feedback","selector","paradox")
def dataset(split):
    rng=random.Random(24301 if split=="train" else 24302)
    rows=[]
    for f in FAMILIES:
        for i in range(32 if split=="train" else 12):
            a,b,c,d=[f"n{v}" for v in rng.sample(range(10000,99999),4)]
            variant=i%2 if split=="train" else i%3
            # Numeric counterfactuals share the same original values; change only one causal field.
            numeric=(rng.randint(1,99)/10,rng.randint(1,99)/100,rng.randint(1,99)/100,rng.randint(1,9)/10)
            high_swarm=1.1+rng.randint(1,9)/10
            for bad in (0,1):
                ids=[a,b,c,d];values=[0.,0.,0.,0.]
                if f=="synapse":
                    e=[a,b] if not bad else ([a,c] if variant==0 else [a,a] if variant==1 else [c,b])
                    ids=[a,b,*e]
                    fact=f"nodes {a},{b}; edge {e[0]}->{e[1]}"
                    opts=("accept graph","reject graph")
                    label=int(ref.graph_integrity([a,b],[e])!="PASS")
                elif f=="feedback":
                    event=c if not bad else (a if variant==0 else b)
                    failure=bool(variant%2)
                    seen={a:True,b:False}
                    ids=[a,b,event,d];values=[1.,0.,float(failure),0.]
                    fact=f"seen {a}=1,{b}=0; event {event} failed={int(failure)}"
                    opts=("count event","ignore replay")
                    _,s=ref.feedback_event({"seen":seen,"streak":1},event,failure)
                    label=int(s!="OBSERVED")
                elif f=="selector":
                    score,loss,val,swarm=numeric
                    if bad:
                        if variant==0:swarm=high_swarm
                        elif variant==1:loss=-loss
                        else:swarm=-swarm
                    values=[score,loss,val,swarm]
                    fact=f"score {score:.1f}; loss {loss:.2f}; val {val:.2f}; swarm {swarm:.2f}"
                    opts=("rank model","reject metric")
                    label=int(ref.rank_metrics(*values) is None)
                else:
                    ev=[True,False] if not bad else ([True,True] if variant==0 else [False,False])
                    if not bad and i%2:ev=ev[::-1]
                    ids=[a,b,c,d];values=[float(v) for v in ev]+[0.,0.]
                    fact=f"hypotheses {a}={int(ev[0])}; {b}={int(ev[1])}"
                    opts=("choose one","hold decision")
                    label=int(ref.hypothesis_decision([a,b],dict(zip([a,b],ev)))=="HOLD")
                assert label==bad
                # Equality is a generic graph primitive; no validity or oracle result in features.
                relations=[float(ids[j]==ids[k]) for j in range(4) for k in range(j+1,4)]
                v=[float(f==k) for k in FAMILIES]+relations+values
                if split!="train":
                    fact="; ".join(reversed(fact.split("; ")))
                for rev in (0,1):
                    rows.append({"id":f"{split}:{f}:{i}:{bad}:{rev}","family":f,"fact":fact,
                        "options":list(opts[::-1] if rev else opts),"label":label^rev,
                        "relation":v,"actions":[1.,0.] if rev else [0.,1.],
                        "held_variant":split!="train" and variant==2 and f!="paradox"})
    assert len({(r["fact"],tuple(r["options"])) for r in rows})==len(rows)
    return rows

def encode(base,rows):
    text=old.feature(base,rows)
    relation=torch.tensor([r["relation"] for r in rows],dtype=torch.float32)
    relation=relation[:,None,:].expand(-1,2,-1)
    actions=torch.tensor([r["actions"] for r in rows])[:,:,None]
    structural=torch.cat((relation,actions),dim=-1)
    return {"text":text,"relation":structural,"hybrid":torch.cat((text,structural),dim=-1)}

def head(width):return nn.Sequential(nn.Linear(width,16),nn.Tanh(),nn.Linear(16,1,bias=False))
def infer(m,x):return m(x).squeeze(-1)
def serial_hash(rows):return hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
def prepare(a):
    parent,base=old.prepare(a.native,a.r23,a.gnn)
    return parent,base
def fit(a):
    parent,base=prepare(a);rows=dataset("train");dev=dataset("development")
    assert not {r["fact"] for r in rows}&{r["fact"] for r in dev}
    assert all(len({r["label"] for r in rows[i:i+4]})==2 for i in range(0,len(rows),4))
    x=encode(base,rows);y=torch.tensor([r["label"] for r in rows]);a.out.mkdir(exist_ok=False)
    saved={k:v.detach().clone() for k,v in base.state_dict().items()};arms={}
    for name,z in x.items():
        torch.manual_seed(243);m=head(z.shape[-1]);rng=random.Random(243)
        opt=torch.optim.AdamW(m.parameters(),lr=.006);start=time.process_time();losses=[]
        initial=[p.detach().clone() for p in m.parameters()]
        for step in range(120):
            idx=[j for i in rng.sample(range(len(rows)//4),16) for j in range(i*4,i*4+4)]
            loss=F.cross_entropy(infer(m,z[idx]),y[idx]);assert bool(loss.isfinite())
            opt.zero_grad();loss.backward();opt.step();losses.append(float(loss.detach()))
        changed=sum(int((p!=q).sum()) for p,q in zip(m.parameters(),initial));assert changed>0
        p=a.out/(name+".pt");torch.save(m.state_dict(),p)
        with torch.no_grad():s=old.metrics(rows,infer(m,z))
        arms[name]={"sha256":cold.sha(p),"parameters":sum(p.numel() for p in m.parameters()),"changed":changed,"steps":120,"loss_first":losses[0],"loss_last":losses[-1],"cpu_seconds":time.process_time()-start,"train_correct":s["correct"]}
    assert all(torch.equal(v,saved[k]) for k,v in base.state_dict().items()) and cold.sha(parent)==cold.PIN
    cold.dump(a.out/"manifest.json",{"schema":"janus.r24b.development.train.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],"parent":cold.PIN,"gnn":cold.GNN,"train_rows":len(rows),"train_hash":serial_hash(rows),"arms":arms,"admission":False})
    print("R24B_TRAIN",json.dumps(arms,sort_keys=True))
def evaluate(a):
    parent,base=prepare(a);rows=dataset("development");a.out.mkdir(exist_ok=False)
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    assert manifest["source_commit"]==os.environ["SOURCE_HEAD"] and manifest["run_id"]==os.environ["GITHUB_RUN_ID"] and manifest["parent"]==cold.PIN and manifest["gnn"]==cold.GNN
    assert manifest["train_hash"]==serial_hash(dataset("train"))
    x=encode(base,rows)
    prompts=[f"Repair: {r['fact']}\nA: {r['options'][0]}\nB: {r['options'][1]}\nChoice:" for r in rows]
    with torch.no_grad():
        original=torch.cat([cold.batch(base,prompts[i:i+16])[:,[65,66]] for i in range(0,len(rows),16)])
        anchor=cold.anchor(base,a.native);baseline=old.metrics(rows,original)
        result={"frozen":baseline}
        def score(z):
            s=old.metrics(rows,z)
            s["held_variant_correct"]=sum(s["per_case"][r["id"]] for r in rows if r["held_variant"])
            s["held_variant_total"]=sum(r["held_variant"] for r in rows)
            s["gain"]=s["correct"]-baseline["correct"]
            s["prior_correct_lost"]=sum(v and not s["per_case"][k] for k,v in baseline["per_case"].items())
            return s
        for name,z in x.items():
            torch.manual_seed(243);m=head(z.shape[-1]);result[name+"_untrained"]=score(infer(m,z))
            p=a.pack/(name+".pt");assert cold.sha(p)==manifest["arms"][name]["sha256"]
            m.load_state_dict(torch.load(p,map_location="cpu",weights_only=True),strict=True);m.eval()
            result[name]=score(infer(m,z))
            if name=="hybrid":
                zz=z.clone();zz[:,:,-15:-1]=0
                result["hybrid_relations_removed"]=score(infer(m,zz))
        assert torch.equal(original,torch.cat([cold.batch(base,prompts[i:i+16])[:,[65,66]] for i in range(0,len(rows),16)]))
        assert cold.anchor(base,a.native)==anchor
    assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    report={"schema":"janus.r24b.development.cold.v1","source_commit":manifest["source_commit"],"run_id":manifest["run_id"],"scores":result,"reference_oracle_correct":len(rows),"development_rows":len(rows),"anchor_nll":anchor,"disabled_adapter_anchor_delta":0,"base_logits_unchanged":True,"decision":"HOLD_INDEPENDENT_EXAM_AND_NATIVE_ROUTING","gs_delta":0,"production":False,"scope":"reference-generated counterfactual development examples, all four families trained; variant 2 held for development in graph, event and metric families (event is a new combination), not paradox; deterministic relational primitives not learned; no proof of autonomous engineering"}
    cold.dump(a.out/"report.json",report)
    print("R24B_DEVELOPMENT",json.dumps({k:{i:j for i,j in v.items() if i!="per_case"} for k,v in result.items()},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","evaluate"])
    for k in ("native","r23","gnn","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--pack",type=Path);a=p.parse_args();(fit if a.mode=="train" else evaluate)(a)
