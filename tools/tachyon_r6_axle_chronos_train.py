"""R6 AXLE CHRONOS: paired training of existing R5C witness sidecar.
Synthetic-only, read-only, no production model mutation."""
from __future__ import annotations
import copy, calendar, hashlib, json, math, random
from datetime import datetime, timedelta, timezone
from collections import Counter
from tools import tachyon_r5c_observation_native_train as r5
from tools.tachyon_r5b_witness_audit import ABSTAIN, witness_rule

EXTRA = 16
D = len(r5.FEATURES) + EXTRA
UTC = timezone.utc

def shift(inp):
    # Vary civil phase without changing time differences or class.
    obj = copy.deepcopy(inp)
    digest = int(hashlib.sha256(obj["case_ref"].encode()).hexdigest()[:8], 16)
    delta = timedelta(days=(digest % 1096) - 548)
    obj["reference_time_utc"] = (r5._parse(obj["reference_time_utc"])+delta).isoformat()
    for w in obj["witnesses"]:
        for k in ("captured_at_utc","receipt_created_at_utc"):
            if w.get(k) is not None:
                w[k] = (r5._parse(w[k])+delta).isoformat()
    return obj

def snapshot(inp, cutoff):
    if inp.get("synthetic_only") is not True:
        raise ValueError("synthetic only")
    obj = copy.deepcopy(inp)
    visible=[]
    for w in obj["witnesses"]:
        receipt=r5._parse(w.get("receipt_created_at_utc"))
        if receipt is not None and receipt <= cutoff:
            visible.append(w)
    obj["witnesses"]=visible
    return obj

def variants(rows):
    out=[]
    for original,gold in rows:
        x=shift(original)
        ref=r5._parse(x["reference_time_utc"])
        for minutes in (-1,0,2,1440):
            cutoff=ref+timedelta(minutes=minutes)
            visible=snapshot(x,cutoff)
            # R5B generator has two roots per slot in answerable scenarios;
            # before both arrive its original scenario label is unidentifiable.
            y=gold if minutes>=2 else ABSTAIN
            out.append((visible,cutoff,y,x))
    return out

def phase(t):
    y=t.year
    return ((t.timetuple().tm_yday-1)/(365+calendar.isleap(y)),
            (t.day-1)/calendar.monthrange(y,t.month)[1],
            t.weekday()/7)

def features(inp,cutoff,axle):
    x=r5.extract_observation_features(inp)
    if not axle:
        return x+[0.0]*EXTRA
    extra=[]
    for slot in ("a","b"):
        rows=[w for w in inp["witnesses"] if w.get("slot")==slot]
        times=[r5._parse(w.get("captured_at_utc")) for w in rows]
        valid=[t for t in times if t is not None]
        for i in range(3):
            for fn in (math.sin,math.cos):
                extra.append(sum(fn(2*math.pi*phase(t)[i]) for t in valid)/len(valid) if valid else 0.0)
        lags=[]; ages=[]
        for w in rows:
            t=r5._parse(w.get("captured_at_utc"))
            rec=r5._parse(w.get("receipt_created_at_utc"))
            if rec is None or rec>cutoff:
                raise ValueError("unavailable witness")
            ages.append(min(1.0,max(0.0,(cutoff-rec).total_seconds()/86400)))
            if t is not None:
                lags.append(max(-1.0,min(1.0,(rec-t).total_seconds()/604800)))
        extra.extend([sum(lags)/len(lags) if lags else 0.0,sum(ages)/len(ages) if ages else 0.0])
    assert len(extra)==EXTRA
    return x+extra

def train(rows,axle):
    weights=[[0.0]*D for _ in r5.LABELS]
    rng=random.Random(r5.SEED)
    examples=[(features(x,k,axle),r5.LABELS.index(y)) for x,k,y,_ in rows]
    for epoch in range(r5.EPOCHS):
        order=list(range(len(examples)));rng.shuffle(order)
        for i in order:
            x,y=examples[i]; probs=r5._prob(weights,x)
            for c,row in enumerate(weights):
                delta=(float(y==c)-probs[c])*r5.LR
                for j,v in enumerate(x): row[j]+=delta*v
    return weights

def infer(weights,x,k,axle,threshold,gate=False):
    p=r5._prob(weights,features(x,k,axle))
    c=max(range(len(p)),key=p.__getitem__)
    label=r5.LABELS[c] if p[c]>=threshold else ABSTAIN
    if gate and label!=ABSTAIN and witness_rule(x)!=label: label=ABSTAIN
    return label,p

def score(rows,fn):
    c=Counter(); loss=0.; prob_n=0; predicted=[]
    for x,k,y,raw in rows:
        pred,p=fn(x,k,raw)
        predicted.append(pred)
        c["total"]+=1
        c["answered"]+=pred!=ABSTAIN
        c["correct_answers"]+=pred!=ABSTAIN and pred==y
        c["incorrect_answers"]+=pred!=ABSTAIN and pred!=y
        c["unsupported"]+=pred!=ABSTAIN and y==ABSTAIN
        c["exact"]+=pred==y
        if p is not None:
            loss-=math.log(max(1e-15,p[r5.LABELS.index(y)])); prob_n+=1
    d=dict(c)
    d.update(coverage=c["answered"]/c["total"],exact_accuracy=c["exact"]/c["total"],
             selective_accuracy=c["correct_answers"]/c["answered"] if c["answered"] else None,
             log_loss=loss/prob_n if prob_n else None)
    return d,predicted

def select(weights,rows,axle,gate=False):
    vals=[]
    for t in r5.CONFIDENCE_CANDIDATES:
        s,_=score(rows,lambda x,k,raw:infer(weights,x,k,axle,t,gate))
        if s["incorrect_answers"]==0: vals.append((s["answered"],-t))
    return -max(vals)[1] if vals else 1.01

def benchmark():
    orig_train=r5._build(r5.DEV_FAMILIES,"development")
    orig_val=r5._build(r5.VALIDATION_FAMILIES,"development")
    orig_test=r5._build(r5.TEST_FAMILIES,"holdout")
    train_rows,val,test=map(variants,(orig_train,orig_val,orig_test))
    roots=lambda rows:{w["root"] for x,_ in rows for w in x["witnesses"]}
    assert not (roots(orig_train)&roots(orig_val) or roots(orig_train)&roots(orig_test) or roots(orig_val)&roots(orig_test))
    legacy,_=r5._train(orig_train); legacy_t,_=r5._choose_threshold(legacy,orig_val)
    old=r5._measure(orig_test,lambda x:r5._predict(legacy,x,legacy_t),latency=False)
    base=train(train_rows,False); axle=train(train_rows,True)
    bt=select(base,val,False); at=select(axle,val,True); gt=select(axle,val,True,True)
    arms={
      "legacy_retrospective_leak_diagnostic":lambda x,k,raw:(r5._predict(legacy,raw,legacy_t),r5._prob(legacy,r5.extract_observation_features(raw))),
      "matched_r5c_asof":lambda x,k,raw:infer(base,x,k,False,bt),
      "axle_learned_asof":lambda x,k,raw:infer(axle,x,k,True,at),
      "axle_plus_rule_gate":lambda x,k,raw:infer(axle,x,k,True,gt,True),
      "strong_r5b_asof":lambda x,k,raw:(witness_rule(x),None)}
    scores={}; preds={}; clean={}
    complete=[r for r in test if r[1]==r5._parse(r[3]["reference_time_utc"])+timedelta(minutes=2)]
    for name,fn in arms.items():
        scores[name],preds[name]=score(test,fn)
        clean[name],_=score(complete,fn)
    paired=Counter()
    for i,(_,_,y,_) in enumerate(test):
        a=preds["matched_r5c_asof"][i]==y; b=preds["axle_learned_asof"][i]==y
        paired["both_correct" if a and b else "gain" if b else "loss" if a else "both_wrong"]+=1
    assert all(r5._parse(w["receipt_created_at_utc"])<=k for x,k,_,_ in test for w in x["witnesses"])
    assert all(not (r5.FORBIDDEN & set(x)) for x,_,_,_ in test)
    assert all(witness_rule(x)==y for x,_,y,_ in test)
    return {"id":"TACHYON_R6_AXLE_CHRONOS","status":"SYNTHETIC_TRAINED_COMPARISON__PRODUCTION_HOLD",
      "original_r5c_retrained":old,"train":len(train_rows),"validation":len(val),"test":len(test),
      "original_train":len(orig_train),"original_test":len(orig_test),"same_heldout_input_all_fair_arms":True,
      "thresholds":{"legacy":legacy_t,"base":bt,"axle":at,"gated":gt},"epochs":r5.EPOCHS,
      "parameter_slots_per_matched_arm":len(r5.LABELS)*D,"active_baseline_features":len(r5.FEATURES),
      "active_axle_features":D,"scores":scores,"complete_snapshot_scores":clean,"paired":dict(paired),
      "weights":{"baseline":base,"axle":axle},"source_family_disjoint":True,
      "external_independent":False,"production_weights_changed":False,"clinical_data":False,
      "physical_retrocausality_proven":False,"limitations":["Original R5C generator; temporal shifts and snapshots are synthetic; four snapshots per case correlated; no independent physical exam.","The raw legacy arm can see unavailable receipts and is only a leakage diagnostic.","Baseline padding is inactive; capacity differs despite equal parameter slots. Gate benefit is not neural gain.","Reverse causal graph replay and actual runtime integration not tested in this training exam."]}

if __name__=="__main__":
    print(json.dumps(benchmark(),indent=2,sort_keys=True))
