import json, random, time
from pathlib import Path
from akinator_universal import Inquiry, Question, digest

def exam():
    rows=[]
    for seed in (17,29,43):
        rng=random.Random(seed)
        domain=list(range(32))
        # Same question set and targets, paired cost budget; synthetic oracle only.
        for trial in range(32):
            hidden=rng.randrange(32)
            questions=[Question("singleton-"+str(i),"fixture",frozenset([i]),1) for i in domain]
            questions += [Question("bit-"+str(b),"fixture",frozenset(i for i in domain if i & (1<<b)),1) for b in range(5)]
            for adaptive in (False,True):
                x=Inquiry(domain,8,"fixture-agent",["fixture"])
                start=time.process_time()
                def verify(q,a,r): return r=={"fixture":hidden,"question":q.id} and a==(hidden in q.yes)
                while len(x.remaining)>1:
                    p=x.propose(questions,adaptive)
                    if p is None: break
                    q=x.pending[0]
                    x.observe(hidden in q.yes,{"fixture":hidden,"question":q.id},verify)
                rows.append({"seed":seed,"trial":trial,"adaptive":adaptive,"correct":x.remaining=={hidden},"cost":8-x.budget,"cpu_seconds":time.process_time()-start})
    controls={}
    q=Question("q","fixture",frozenset([0]),1)
    x=Inquiry([0,1],1,"a",["fixture"])
    x.propose([q])
    e=x.observe(True,{},lambda *args:False)
    controls["unknown_preserves_prior"]=e["kind"]=="UNKNOWN" and x.remaining=={0,1}
    controls["budget_exhausted"]=x.propose([q]) is None
    controls["no_replay"]=False
    try: x.observe(True,{},lambda *args:True)
    except RuntimeError: controls["no_replay"]=True
    controls["precommit_before_observation"]=x.events[0]["kind"]=="PRECOMMIT"
    controls["hash_chain"]=all(e["sha256"]==digest({k:v for k,v in e.items() if k!="sha256"}) and e["previous"]==(x.events[i-1]["sha256"] if i else None) for i,e in enumerate(x.events))
    controls["unauthorized_target"]=Inquiry([0,1],1,"a",[]).propose([q]) is None
    assert all(controls.values()), controls
    summary={str(a):{"correct":sum(r["correct"] for r in rows if r["adaptive"]==a),"total":sum(r["adaptive"]==a for r in rows),"cost":sum(r["cost"] for r in rows if r["adaptive"]==a)} for a in (False,True)}
    print(json.dumps(summary))
    Path("akinator-r1-result.json").write_text(json.dumps({"status":"SYNTHETIC_PILOT_ONLY","controls":controls,"summary":summary,"rows":rows,"native_learning":False,"independent_exam":False,"production_integration":False},indent=2))
if __name__=="__main__": exam()
