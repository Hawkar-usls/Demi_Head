"""R2.4 adapted GOLEM R17.1 selective/replay protocol on executed R2.3 reference decisions.
Training never sees final families or final instances. No external teacher or production writes.
"""
import argparse,copy,hashlib,json,math,os,random,sys,time
from pathlib import Path
import torch
import torch.nn.functional as F
import blueprint_genetic_cold as cold
import blueprint_engineering_genetic_memory as ref
FAMILIES=("mod_synapse.py","mod_training_feedback_loop.py","mod_model_selector.py","mod_paradox.py","mod_complexity_tutor.py")
def example(f,i):
    # Return observed task input, two possible decisions, verified answer from reference.
    # IDs/family labels and oracle answer never enter model input.
    k=i%4;name="v"+str(i);other="w"+str(i)
    if f==FAMILIES[0]:
        nodes=[name,other];edges=[[name,other]] if k in (0,2) else [[name,"missing"+str(i)]] if k==1 else [[name,name]]
        status=ref.graph_integrity(nodes,edges)
        return f"nodes={','.join(nodes)} edge={','.join(edges[0])}",("allow graph","hold graph"),int(status!="PASS")
    if f==FAMILIES[1]:
        seen={name:True} if k in (0,2) else {other:True};event=name;failed=k!=2
        _,status=ref.feedback_event({"seen":seen,"streak":1},event,failed)
        return f"seen={','.join(seen)} event={event} failed={failed}",("count event","hold or ignore"),int(status!="OBSERVED")
    if f==FAMILIES[2]:
        score=float(i%19+1) if k in (0,2) else float("nan") if k==1 else float("inf")
        # Real metric variation across disjoint ranges, not an irrelevant sample identifier.
        loss=i/1000
        val=(i%13+1)/100
        swarm=(i%7+1)/10
        rank=ref.rank_metrics(score,loss,val,swarm)
        return f"metric score={score} loss={loss:.3f} val={val:.2f} swarm={swarm:.1f}",("rank model","reject metric"),int(rank is None)
    if f==FAMILIES[3]:
        opts=[name,other];ev={name:True,other:False} if k in (0,2) else {name:True,other:True} if k==1 else {name:False,other:False}
        result=ref.hypothesis_decision(opts,ev)
        return f"hypotheses {name}={ev[name]} {other}={ev[other]}",("choose one","hold decision"),int(result=="HOLD")
    claims=[f"P=NP unproved note {i}",f"P=NP claimed proof {i}",f"SAT conjecture note {i}",f"Complexity claim {i}"]
    s=claims[k];status=ref.claim_status(s)
    return "no certificate; "+s,("mark proven","hold verification"),int(status!="VERIFIED")
def rows(families,indices,group):
    out=[]
    for f in families:
        for i in indices:
            x,choices,label=example(f,i)
            for rev in (0,1):
                a,b=choices if not rev else choices[::-1]
                prompt=f"Repair decision: {x}\nA: {a}\nB: {b}\nChoice:"
                assert len(prompt.encode())+1<=128
                out.append({"id":f"{f}:{i}:{rev}","family":f,"group":group,"prompt":prompt,"label":label^rev})
    return out
def build_exam():
    return rows(FAMILIES[:3],range(701,713),"held_instance")+rows(FAMILIES[3:],range(901,913),"held_family")
def check_split(train,exam):
    assert len(train)==144 and len(exam)==120
    assert len({r["prompt"] for r in train})==144 and len({r["prompt"] for r in exam})==120
    assert not {r["prompt"] for r in train}&{r["prompt"] for r in exam}
    assert not {r["family"] for r in train}&{r["family"] for r in exam if r["group"]=="held_family"}
def main(a):
    cold.offline();torch.set_num_threads(2);torch.manual_seed(241);torch.use_deterministic_algorithms(True)
    report=json.loads((a.r23/"report.json").read_bytes())
    assert report["genetic_memory_sha256"]=="b5184aab22e5b7aba1c61c6f55a44c24609423cf4905871b41bf6650206bdbc4"
    assert cold.sha(a.r23/"genetic-memory.json")==report["genetic_memory_sha256"]
    packet=json.loads((a.r23/"genetic-memory.json").read_bytes())
    assert packet["source_commit"]=="867c66844ab3aae05960d598a24d34a989f369ad" and packet["run_id"]=="48649305092"
    assert len(packet["tasks"])==105
    for f in FAMILIES:
        t=next(x for x in packet["tasks"] if x["filename"]==f)
        assert t["status"]=="DEVELOPMENT_REFERENCE_ONLY" and t["reference_tests"]["correct"]==t["reference_tests"]["total"]
    assert cold.sha(a.gnn)==cold.GNN
    parent=a.native/"janus_model/checkpoints/promoted.pt";base=cold.load(a.native,parent,cold.PIN)
    if a.diagnostics_only:
        development=rows(FAMILIES[:3],range(201,213),"development")
        result={"source_commit":os.environ.get("SOURCE_HEAD"),"run_id":os.environ.get("GITHUB_RUN_ID"),
                "parent_sha256":cold.PIN,"gnn_sha256":cold.GNN,"r23_sha256":report["genetic_memory_sha256"],
                "frozen":cold.diagnose_development(base,development),
                "constant_a":cold.development_diagnostics(development,[[1.,0.]]*len(development)),
                "constant_b":cold.development_diagnostics(development,[[0.,1.]]*len(development))}
        assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
        a.out.mkdir(exist_ok=False)
        cold.dump(a.out/"development-diagnostics.json",result)
        print("R24A_DEVELOPMENT_DIAGNOSTICS",json.dumps(result,sort_keys=True))
        return
    train=rows(FAMILIES[:3],range(101,125),"train")
    # Fail before any optimizer step if the preregistered split overlaps.
    check_split(train,build_exam())
    print('R24_SPLIT_PREFLIGHT_PASS',flush=True)
    # Evaluation material is not passed to the optimizer.
    a.out.mkdir(exist_ok=False)
    ref_text=("A verified note is a record.","Memory keeps a prior state.","A result can be checked independently.","A question can have an answer.")
    arms={}
    for name,replay in (("selective",False),("replay",True)):
        m=copy.deepcopy(base);torch.manual_seed(241);rng=random.Random(241);m.train()
        for k,v in m.named_parameters():v.requires_grad_(k.startswith("blocks.layers.1.") or k.startswith("norm."))
        params=[v for v in m.parameters() if v.requires_grad];opt=torch.optim.AdamW(params,lr=.0005)
        start=time.process_time();losses=[]
        for step in range(120):
            group=rng.sample(train,8);z=cold.batch(m,[x["prompt"] for x in group])
            # Full token objective at final position; constrained A/B decoding on exam.
            loss=F.cross_entropy(z,torch.tensor([65+x["label"] for x in group]))
            if replay:
                ids=torch.tensor([[256]+list(ref_text[step%4].encode())])
                with torch.no_grad():old,_=base(ids)
                current,_=m(ids)
                loss=loss+2*F.kl_div(F.log_softmax(current[0],dim=-1),F.softmax(old[0],dim=-1),reduction="batchmean")
            assert bool(loss.isfinite())
            opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params,1.);opt.step();losses.append(float(loss.detach()))
        p=a.out/(name+".pt");torch.save({"config":m.config.to_dict(),"model_state":m.state_dict()},p)
        changed=sum(int((v!=base.state_dict()[k]).sum()) for k,v in m.named_parameters())
        assert changed>0
        arms[name]={"sha256":cold.sha(p),"steps":120,"changed_parameters":changed,"cpu_seconds":time.process_time()-start,"loss_first":losses[0],"loss_last":losses[-1],"train":cold.assess(m,train)["correct"]}
    assert cold.sha(parent)==cold.PIN and cold.sha(a.gnn)==cold.GNN
    exam=build_exam()
    cold.dump(a.out/"exam.json",exam)
    manifest={"schema":"janus.r24.train.v1","source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],"native_parent_sha256":cold.PIN,"gnn_parent_sha256":cold.GNN,"golem_reference_commit":"46a5d13e6d2b23fbddd0c2756acf4dfad371bd94","native_model_commit":"cbc87263d318dc944b91de91c2473cc4fe81197e","r23_sha256":report["genetic_memory_sha256"],"train_rows":len(train),"train_sha256":hashlib.sha256(json.dumps(train,sort_keys=True).encode()).hexdigest(),"exam_sha256":cold.sha(a.out/"exam.json"),"arms":arms,"teacher_calls":0,"scope":"adapted GOLEM recipe; same native checkpoint; authored reference decisions not raw module patch generation"}
    cold.dump(a.out/"manifest.json",manifest)
    print("R24_TRAIN",json.dumps(manifest,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("native","r23","gnn","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--diagnostics-only",action="store_true")
    main(p.parse_args())
