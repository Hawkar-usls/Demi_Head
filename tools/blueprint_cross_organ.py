"""Prospective zero-shot transfer probe: real original organ guards, projected graph IR.
Manual projection, not automatic source-to-Blueprint compilation or full organ equivalence.
"""
import argparse
import hashlib
import itertools
import json
import sys
from copy import deepcopy
from pathlib import Path
import torch
import blueprint_head as bp
import blueprint_visual_learning as vl

def chain(names):
    nodes=[{"id":"start","kind":"BeginPlay","params":{}}]
    links=[]
    def node(i,k,**p): nodes.append({"id":i,"kind":k,"params":p})
    def edge(a,p,b,q): links.append({"from":[a,p],"to":[b,q]})
    prev,port="start","then"
    for i,name in enumerate(names):
        b,f,v=f"b{i}",f"f{i}",f"v{i}"
        node(v,"BoolInput",name=name)
        node(b,"Branch")
        node(f,"PrintString",text="reject")
        edge(prev,port,b,"exec")
        edge(v,"value",b,"condition")
        edge(b,"false",f,"exec")
        prev,port=b,"true"
    node("accept","PrintString",text="accept")
    edge(prev,port,"accept","exec")
    g={"schema":bp.SCHEMA,"nodes":nodes,"links":links}
    bp.validate(g)
    return g

def mutant(g,i):
    g=deepcopy(g)
    edges=[e for e in g["links"] if e["from"][0]==f"b{i}" and e["from"][1] in ("true","false")]
    edges[0]["to"],edges[1]["to"]=edges[1]["to"],edges[0]["to"]
    bp.validate(g)
    return g

def outcome(fn,*args):
    try:
        fn(*args)
        return ["accept"]
    except ValueError:
        return ["reject"]

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--weights",type=Path,required=True)
    p.add_argument("--autodidact",type=Path,required=True)
    p.add_argument("--ego",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    sys.path.insert(0,str(a.autodidact.resolve()))
    sys.path.insert(0,str(a.ego.resolve()))
    import janus_autodidact_method_memory as mem
    import critic
    vl.seed()
    report=json.loads((a.weights/"report.json").read_text())
    assert report["source_commit"]=="0a4dd767c4233f7addc52c92d40801e5135f4a89"
    assert sha(a.weights/"candidate.pt")==report["candidate_sha256"]
    assert sha(a.weights/"parent.pt")==report["parent_sha256"]
    parent,candidate=vl.GraphNet(),vl.GraphNet()
    parent.load_state_dict(torch.load(a.weights/"parent.pt",weights_only=True))
    candidate.load_state_dict(torch.load(a.weights/"candidate.pt",weights_only=True))
    examples=[]
    # Actual original AUTODIDACT score input gate, with disjoint input cases.
    for v in [None,[],{},{"correct":True,"total":1},{"correct":0,"total":0},
              {"correct":2,"total":1},{"correct":-1,"total":2},{"correct":1,"total":2},
              {"correct":0,"total":1},{"correct":2,"total":2},{"correct":1.0,"total":2}]:
        d=isinstance(v,dict)
        c,t=(v.get("correct"),v.get("total")) if d else (None,None)
        ints=type(c) is int and type(t) is int
        vals={"mapping":d,"integer_fields":ints,"bounded":ints and 0<=c<=t,"nonzero":ints and t!=0}
        examples.append(("AUTODIDACT",vals,outcome(mem.validate_score,v),repr(v)))
    # Actual EGO review input gate, limited to no predecessor and empty/unknown exam entries.
    for change,obs in itertools.product(["a"*40,"b"*64,"bad"],[{},[],{"NOT_AN_EXAM":{}}, {"TRANSFER_INTELLIGENCE":{"verdict":"PASS","receipt_sha256":"c"*64,"change_sha":"a"*40}}]):
        valid_sha=isinstance(change,str) and critic.SHA.fullmatch(change) is not None
        valid_obs=isinstance(obs,dict) and not (set(obs)-set(critic.EXAMS))
        valid_items=valid_obs and all(isinstance(v,dict) and v.get("verdict") in ("PASS","FAIL","UNKNOWN") and isinstance(v.get("receipt_sha256"),str) and critic.HEX64.fullmatch(v["receipt_sha256"]) is not None and v.get("change_sha")==change for v in obs.values())
        vals={"sha_format":valid_sha,"known_exams":valid_obs,"bound_items":valid_items}
        examples.append(("EGO",vals,outcome(critic.review,change,obs),repr((change,obs))))
    results={}
    for organ,vals,target,raw in examples:
        g=chain(list(vals))
        # Reject projection mismatch instead of silently learning a false equivalence.
        assert bp.simulate(g,vals)["output"]==target,(organ,raw)
        result=results.setdefault(organ,{"projection_cases":0,"rows":[]})
        result["projection_cases"]+=1
        for i in range(len(vals)):
            alt=mutant(g,i)
            if bp.simulate(alt,vals)["output"]==target: continue
            for candidates,label in [((g,alt),0),((alt,g),1)]:
                row=(candidates,vals,target,label)
                b=vl.assess(parent,[row])["correct"]
                c=vl.assess(candidate,[row])["correct"]
                result["rows"].append({"input":raw,"mutation_branch":i,"correct_index":label,"parent_correct":b,"candidate_correct":c,"symbolic_correct":1,"graph_sha256":[bp.digest(x) for x in candidates]})
    for r in results.values():
        rows=r["rows"]
        r.update(total=len(rows),parent_correct=sum(x["parent_correct"] for x in rows),candidate_correct=sum(x["candidate_correct"] for x in rows),symbolic_correct=len(rows),parent_correct_lost=sum(x["parent_correct"] and not x["candidate_correct"] for x in rows))
    a.out.mkdir(parents=True,exist_ok=True)
    out={"schema":"janus.blueprint.cross_organ.r13.v1","source_run":48499099745,"weights_sha256":report["candidate_sha256"],"parent_sha256":report["parent_sha256"],"sources":{"autodidact":{"commit":"c6174ee45e6d113aca3b413c661047738ffdfa79","sha256":sha(Path(mem.__file__))},"ego":{"commit":"0c774fa8ae44a30790f15df900ff7ccd9fb78f21","sha256":sha(Path(critic.__file__))}},"results":results,"scope":"MANUAL_GUARD_PROJECTION_REAL_SOURCE_EXECUTION_CONTROLLED_EDGE_SWAPS_ZERO_SHOT","native_editor":False,"full_organ_transfer":False,"production_admission":False,"gs_delta":0}
    (a.out/"cross_organ.json").write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    print(json.dumps({k:{j:v for j,v in r.items() if j!="rows"} for k,r in results.items()},sort_keys=True))

if __name__=="__main__":main()
