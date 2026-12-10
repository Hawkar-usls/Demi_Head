"""Cold inference and scoring only. Native GOLEM R17.1 base, no teacher retrieval."""
import hashlib,json,sys,math,socket,os
from pathlib import Path
import torch
import torch.nn.functional as F
PIN="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
GNN="929640d0682d6fcb49f665cb926ad198b9205269d2cbd30e91870a7cca16534b"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+"\n")
def offline():
    assert {n for _,n in socket.if_nameindex()}=={"lo"}
    assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","COPILOT_TOKEN","OPENAI_API_KEY","JANUS_GOLEM_OPENROUTER_TOKEN"))
def load(root,p,expected):
    sys.path.insert(0,str(root.resolve()))
    from janus_model.model import JanusTinyTransformer,JanusModelConfig,parameter_count
    from janus_model.checkpoint_admission import preflight,checked_config
    assert preflight(p,expected_sha256=expected)==expected
    o=torch.load(p,map_location="cpu",weights_only=True)
    m=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(o["config"])))
    m.load_state_dict(o["model_state"],strict=True);assert parameter_count(m)==446208
    return m.eval()
def batch(m,prompts):
    ids=[[256]+list(p.encode("utf-8")) for p in prompts]
    assert all(len(x)<=m.config.context_length for x in ids)
    n=max(map(len,ids));x=torch.tensor([r+[0]*(n-len(r)) for r in ids])
    z,_=m(x)
    return z[torch.arange(len(ids)),torch.tensor([len(r)-1 for r in ids])]
def development_diagnostics(rows,logits):
    """Summarize paired development logits only; this is not an admission gate."""
    if not rows or len(rows)!=len(logits):
        raise ValueError("development rows and logits must be nonempty and aligned")
    pairs={};seen=set();cases=[];confusion=[[0,0],[0,0]]
    for row,scores in zip(rows,logits):
        if row.get("group")!="development" or row.get("label") not in (0,1):
            raise ValueError("only labeled development rows are allowed")
        ident=row["id"]
        if ident in seen:
            raise ValueError("duplicate case id")
        seen.add(ident)
        try:
            key,reverse=ident.rsplit(":",1)
            prefix,options=row["prompt"].rsplit("\nA: ",1)
            a,b=options.removesuffix("\nChoice:").split("\nB: ")
            if not row["prompt"].endswith("\nChoice:") or reverse not in ("0","1") or a==b:
                raise ValueError
            x,y=map(float,scores)
        except (ValueError,TypeError):
            raise ValueError("invalid paired case or logits") from None
        if not math.isfinite(x) or not math.isfinite(y) or not math.isfinite(x-y):
            raise ValueError("nonfinite logits")
        pred=int(y>x);label=row["label"]
        confusion[label][pred]+=1
        cases.append({"id":ident,"logit_a":x,"logit_b":y,"margin_a_minus_b":x-y,"prediction":pred,"label":label})
        pairs.setdefault(key,{})[reverse]=(prefix,a,b,label,pred,x-y)
    both=equivariant=ties=0
    for pair in pairs.values():
        if set(pair)!={"0","1"}:
            raise ValueError("incomplete reversal pair")
        p,a,b,label,pred,margin=pair["0"]
        q,c,d,other,reverse_pred,reverse_margin=pair["1"]
        if p!=q or a!=d or b!=c or label==other:
            raise ValueError("inconsistent reversal pair")
        both+=int(pred==label and reverse_pred==other)
        equivariant+=int(pred!=reverse_pred)
        ties+=int(margin==0 or reverse_margin==0)
    return {"scope":"development diagnostics only","cases":cases,"confusion_label_by_prediction":confusion,
            "predicted_a":sum(r[0] for r in confusion),"predicted_b":sum(r[1] for r in confusion),
            "pairs":len(pairs),"both_correct_pairs":both,"reversal_equivariant_pairs":equivariant,
            "pairs_with_ties":ties,"admission":"HOLD","gs_delta":0}
@torch.no_grad()
def diagnose_development(m,rows):
    m.eval();logits=[]
    for i in range(0,len(rows),16):
        z=batch(m,[x["prompt"] for x in rows[i:i+16]])
        logits.extend(z[:,[65,66]].tolist())
    return development_diagnostics(rows,logits)
@torch.no_grad()
def assess(m,rows):
    m.eval();out={}
    for i in range(0,len(rows),16):
        group=rows[i:i+16];z=batch(m,[x["prompt"] for x in group])
        pred=z[:,[65,66]].argmax(-1).tolist()
        for x,y in zip(group,pred):
            out[x["id"]]=int(y==x["label"])
    kinds=sorted({x["family"] for x in rows})
    return {"correct":sum(out.values()),"total":len(rows),"per_case":out,"families":{k:{"correct":sum(out[x["id"]] for x in rows if x["family"]==k),"total":sum(x["family"]==k for x in rows)} for k in kinds}}
@torch.no_grad()
def anchor(m,root):
    m.eval();raw=(root/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="63633267137d0130db3c3cde045f91fef895b38f"
    ids=[256]+list(raw);loss=0.;n=0
    for i in range(0,len(ids)-1,128):
        s=ids[i:i+129];z,_=m(torch.tensor([s[:-1]]));loss+=float(F.cross_entropy(z[0],torch.tensor(s[1:]),reduction="sum"));n+=len(s)-1
    return loss/n
def cold(root,pack,gnn,journal,out):
    offline();torch.set_num_threads(2);torch.manual_seed(241);torch.use_deterministic_algorithms(True)
    manifest=json.loads((pack/"manifest.json").read_bytes())
    assert manifest["native_parent_sha256"]==PIN and manifest["gnn_parent_sha256"]==GNN
    assert sha(gnn)==GNN and sha(pack/"exam.json")==manifest["exam_sha256"]
    rows=json.loads((pack/"exam.json").read_bytes());assert len(rows)==120
    assert all(set(x)=={"id","family","group","prompt","label"} for x in rows)
    assert len({x["id"] for x in rows})==len(rows)
    parent=root/"janus_model/checkpoints/promoted.pt";base=load(root,parent,PIN)
    base_result=assess(base,rows);base_anchor=anchor(base,root)
    scores={}
    for arm in ("selective","replay"):
        model=load(root,pack/(arm+".pt"),manifest["arms"][arm]["sha256"])
        r=assess(model,rows);nll=anchor(model,root)
        loss=sum(v and not r["per_case"][k] for k,v in base_result["per_case"].items())
        new=[x for x in rows if x["group"]=="held_family"]
        old=[x for x in rows if x["group"]=="held_instance"]
        gain=lambda subset:sum(r["per_case"][x["id"]]-base_result["per_case"][x["id"]] for x in subset)
        changed=sum(int((v!=base.state_dict()[k]).sum()) for k,v in model.named_parameters())
        gate=gain(new)>0 and gain(old)>=0 and loss==0 and nll-base_anchor<=.02 and changed>0
        scores[arm]={"score":r,"anchor_nll":nll,"anchor_delta":nll-base_anchor,"held_family_gain":gain(new),"held_instance_gain":gain(old),"lost":loss,"changed_parameters":changed,"gate":gate}
    restored=load(root,parent,PIN);assert assess(restored,rows)==base_result and sha(parent)==PIN and sha(gnn)==GNN
    # No final-set model selection: replay arm is preregistered candidate; selective is a control.
    chosen="replay" if scores["replay"]["gate"] else None
    report={"schema":"janus.r24.cold.v1","run_id":manifest["run_id"],"source_commit":manifest["source_commit"],"manifest_sha256":sha(pack/"manifest.json"),"baseline":base_result,"anchor_baseline":base_anchor,"arms":scores,"selected":chosen,"selected_sha256":manifest["arms"][chosen]["sha256"] if chosen else PIN,"parent_sha256":PIN,"gnn_parent_sha256":GNN,"rollback_exact":True,"teacher_calls":0,"optimizer_updates_cold":0,"production":False,"gs_delta":0,"scope":"authored bounded repair-choice tasks, two family holdouts, historical GOLEM parent, no Copilot or full module repair"}
    out.mkdir(exist_ok=False);dump(out/"report.json",report)
    sys.path.insert(0,str(journal.resolve()));import janus_autodidact_method_memory as mem
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":report["source_commit"],"path":"report.json","blob":mem.gitblob((out/"report.json").read_bytes())},"run":report["run_id"],"scope":"BOUNDED_REPAIR_CHOICE_FAMILY_HOLDOUT","method":"GOLEM_NATIVE_SELECTIVE_REPLAY","skill":"engineering_repair_choice","model_family":"JanusTinyTransformer","parent":PIN,"candidate":report["selected_sha256"],"measurements":{"before":base_result,"arms":scores},"cost":mem.costs(optimizer_updates=sum(v["steps"] for v in manifest["arms"].values())),"decision":"SHADOW_CONFIRMED" if chosen else "HOLD","decision_reason":"authored family holdout and anchor only; not full engineering admission"}
    j,added=mem.append([],raw);assert added and mem.verify_chain(j);dump(out/"journal.json",j)
    print("R24_COLD",json.dumps({"before":{k:v for k,v in base_result.items() if k!="per_case"},"arms":{k:{**{x:y for x,y in v.items() if x!="score"},"score":{x:y for x,y in v["score"].items() if x!="per_case"}} for k,v in scores.items()},"selected":chosen,"rollback_exact":True},sort_keys=True))
if __name__=="__main__":cold(*map(Path,sys.argv[1:]))
