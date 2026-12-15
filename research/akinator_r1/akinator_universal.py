"""Bounded binary inquiry pilot. Predictions are locally ordered, not external witnesses."""
import hashlib, json, math, time
from dataclasses import dataclass

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()

def entropy(p):
    return -sum(x*math.log2(x) for x in (p,1-p) if x>0)

@dataclass(frozen=True)
class Question:
    id: str
    target: str
    yes: frozenset
    cost: int

class Inquiry:
    def __init__(self, hypotheses, budget, agent, targets):
        if type(budget) is not int or budget<0 or not hypotheses or len(set(hypotheses))!=len(hypotheses):
            raise ValueError("invalid budget or hypotheses")
        self.remaining=set(hypotheses)
        self.budget=budget
        self.agent=agent
        self.targets=set(targets)
        self.events=[]
        self.used=set()
        self.pending=None

    def record(self,kind,payload):
        e={"sequence":len(self.events),"kind":kind,"agent":self.agent,
           "previous":self.events[-1]["sha256"] if self.events else None,"payload":payload}
        e["sha256"]=digest(e)
        self.events.append(e)
        return e

    def propose(self,questions,adaptive=True):
        if self.pending is not None: raise RuntimeError("pending question")
        viable=[]
        for q in questions:
            if type(q.cost) is not int or q.cost<=0: raise ValueError("invalid cost")
            if q.id in self.used or q.target not in self.targets or q.cost>self.budget: continue
            p=len(self.remaining & q.yes)/len(self.remaining)
            if 0<p<1: viable.append((q,p,entropy(p)/q.cost))
        if not viable: return None
        q,p,score=max(viable,key=lambda v:(v[2],v[0].id)) if adaptive else viable[0]
        self.budget-=q.cost
        self.used.add(q.id)
        self.pending=(q,p)
        return self.record("PRECOMMIT",{"question":q.id,"target":q.target,"p_yes":p,"reserved_cost":q.cost,"prior":sorted(self.remaining),"score":score,"predictor":"uniform_candidate_prior_not_native_TACHYON"})

    def observe(self,answer,receipt,verify):
        if self.pending is None: raise RuntimeError("no pending question")
        q,p=self.pending
        self.pending=None
        valid=False
        if type(answer) is bool and isinstance(receipt,dict):
            try: valid=verify(q,answer,receipt) is True
            except Exception: valid=False
        candidate=(self.remaining & q.yes if answer else self.remaining-q.yes) if valid else set()
        if not valid or not candidate:
            return self.record("UNKNOWN",{"question":q.id,"reason":"unverified_or_inconsistent","remaining":sorted(self.remaining),"learning_eligible":False})
        self.remaining=candidate
        return self.record("OBSERVATION",{"question":q.id,"answer":answer,"receipt":receipt,"brier":(p-int(answer))**2,"remaining":sorted(candidate),"learning_eligible":True})

    def result(self):
        return {"status":"RESOLVED_IN_DECLARED_HYPOTHESIS_SET" if len(self.remaining)==1 else "UNKNOWN",
                "remaining":sorted(self.remaining),"budget_remaining":self.budget,
                "events":self.events,"authority_delta":0,"production_change":False}
