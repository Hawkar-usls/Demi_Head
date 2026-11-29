"""R6F: fixed-budget Pareto spear, paired route and return ablation."""
import math, random, statistics as st, time, json, copy
from collections import Counter
from tools import tachyon_r6e_adaptive_spear as e
from tools import tachyon_r6d_osiris_directed as d
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b

CAPS=(8,44,80)
THRESHOLDS=(0.,.03,.08,.15,.3,1e9)
OLD=e.KINDS+e.NOVEL
NEW=("pulse","burst")

def new_family(fid,kind):
    rng=random.Random(2026113006+fid*1009)
    p=rng.uniform(9,26);nominal=p*rng.uniform(.7,1.3);phase=rng.uniform(-math.pi,math.pi)
    amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);center=rng.uniform(20,50)
    def v(t):
        u=2*math.pi*t/p+phase
        if kind=="pulse":q=2*math.exp(-((t-center)/5)**2)-.5+.2*math.sin(u)
        else:q=(.15+.85*math.exp(-((t-center)/12)**2))*math.sin(1.7*u)+.2*math.cos(.35*u)
        return bias+amp*q
    out=[]
    for j in range(6):
        cutoff=rng.uniform(25,70);target=cutoff+rng.uniform(1,8);rows=[]
        for i in range(36):
            t=cutoff-rng.uniform(0,3*nominal)
            r={"root":f"{fid}:{j}:{i}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows)
        out.append({"family":fid,"kind":kind,"cutoff":cutoff,"target":target,"period":nominal,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out

def bank(start,n,kinds):
    out=[]
    for i in range(n):
        kind=kinds[i%len(kinds)]
        fun=c.family if kind in e.KINDS else e.novel_family if kind in e.NOVEL else new_family
        out.extend(fun(start+i,kind))
    return out

def route(x,models,cap,threshold,standard=False,shadow_gold=None):
    x=c.public(x);parts=e.prep(x);rows,past,hold,k,j=parts
    truth=[r["value"] for r in hold];work=Counter();cache={}
    def get(i):
        if i not in cache:cache[i]=e.leaf(x,parts,i,work)
        return cache[i]
    cheap=list(range(4));base=[get(i) for i in cheap]
    def merged(ids):return e.combine([get(i) for i in ids],truth,slice(0,k))
    first=merged(cheap);feat=e.features(x,parts,base,first,truth)
    gains={i:sum(a*w for a,w in zip(feat,models[i-4])) for i in (4,5)}
    order=[4,5] if standard else sorted((4,5),key=lambda i:(-gains[i],i))
    attempted=[];ungated=cheap[:]
    for i in order:
        if len(attempted)>=(cap-8)//36:break
        current=merged(ungated)
        unc=max(e.err(current,truth,slice(k,j)),st.pstdev([get(v)[1] for v in ungated]))
        benefit=0. if standard else gains[i]
        # Dimensionless learned absolute-error gain plus bounded historical uncertainty cue.
        if benefit+.15*unc<=threshold:break
        get(i);attempted.append(i);ungated.append(i)
    gated=cheap[:];decisions=[]
    for i in attempted:
        current=merged(gated);alt=merged(gated+[i])
        accepted=e.err(alt,truth,slice(j,None))<=e.err(current,truth,slice(j,None))+.02
        decisions.append((i,accepted,current[1],alt[1]))
        if accepted:gated.append(i)
    flat=merged(ungated);gate=merged(gated)
    groups=[e.combine([get(i) for i in gated if i in g],truth,slice(0,k)) for g in ((0,1,4),(2,3,5))]
    pyramid=e.combine(groups,truth,slice(j,None))
    uncertainty=max(e.err(flat,truth,slice(k,j)),st.pstdev([get(v)[1] for v in ungated]))
    assert set(cache)==set(ungated) and work["grid_fits"]<=cap
    out={"flat":flat[1],"gate":gate[1],"pyramid":pyramid[1],"uncertainty":uncertainty,
         "attempted":tuple(attempted),"accepted":tuple(gated[4:]),"work":dict(work)}
    if shadow_gold is not None:
        # Only evaluation after all live outputs are frozen. Never used by route.
        audit=Counter();shadowwork=Counter();start=time.perf_counter()
        for i,accepted,before,after in decisions:
            delta=abs(shadow_gold-before)-abs(shadow_gold-after)
            audit["attempted"]+=1
            audit["accepted" if accepted else "rejected"]+=1
            if accepted and delta<-.02:audit["harmful_accepted"]+=1
            if not accepted and delta>.02:audit["beneficial_rejected"]+=1
        for i in (4,5):
            if i not in attempted:
                q=e.leaf(x,parts,i,shadowwork)
                alt=e.combine([cache[v] for v in ungated]+[q],truth,slice(0,k))[1]
                audit["unattempted"]+=1
                if abs(shadow_gold-flat[1])-abs(shadow_gold-alt)>.02:audit["beneficial_missed"]+=1
        out["audit"]=dict(audit);out["audit_work"]=dict(shadowwork);out["audit_seconds"]=time.perf_counter()-start
    return out

def run(rows,models,cap,threshold,standard=False,audit=False):
    start=time.perf_counter();out=[]
    for r in rows:out.append(route(c.public(r),models,cap,threshold,standard,r["gold"] if audit else None))
    sec=time.perf_counter()-start
    work=Counter();diagnostic=Counter();shadow=Counter();depth=Counter()
    for z in out:
        work.update(z["work"]);depth[str(len(z["attempted"]))]+=1
        diagnostic.update(z.get("audit",{}));shadow.update(z.get("audit_work",{}))
    shadowsec=sum(z.get("audit_seconds",0.) for z in out)
    return out,{"work":dict(work),"depth":dict(depth),"seconds_including_diagnostics":sec,"seconds_excluding_diagnostics":sec-shadowsec,"diagnostic":dict(diagnostic),"shadow_work":dict(shadow),"shadow_seconds":shadowsec}

def preds(out,mode):return [z[mode] for z in out]
def quant(v,level):
    v=sorted(v);return v[min(len(v)-1,max(0,math.ceil(level*(len(v)+1))-1))]
def calib(rows,p,u):
    return {"radius":quant([abs(r["gold"]-v) for r,v in zip(rows,p)],.9),"uncertainty_threshold":quant(u,.8)}
def score(rows,p,u,q):
    errs=[abs(r["gold"]-v) for r,v in zip(rows,p)]
    accepted=[v for v,z in zip(errs,u) if z<=q["uncertainty_threshold"]]
    groups={"existing":set(OLD),"novel":set(NEW)}
    return {"mae":st.mean(errs),"rmse":math.sqrt(st.mean(v*v for v in errs)),
      "groups":{k:st.mean(vs) for k,g in groups.items() if (vs:=[v for r,v in zip(rows,errs) if r["kind"] in g])},
      "per_type":{k:st.mean(v for r,v in zip(rows,errs) if r["kind"]==k) for k in sorted({r["kind"] for r in rows})},
      "coverage90":sum(v<=q["radius"] for v in errs)/len(errs),"halfwidth":q["radius"],
      "selective_coverage":len(accepted)/len(errs),"selective_mae":st.mean(accepted) if accepted else None}

def base_eval(rows,fn):
    start=time.perf_counter();p=[];w=Counter()
    for r in rows:
        y,ww,*_=fn(c.public(r));p.append(y);w.update(ww)
    return p,dict(w),time.perf_counter()-start

def main():
    tr=bank(3100,100,OLD);val=bank(3300,40,OLD);cal=bank(3400,40,OLD)
    replay=c.bank(2600,30,e.KINDS[:3])+c.bank(2700,30,e.KINDS[3:])+[r for i in range(40) for r in e.novel_family(2800+i,e.NOVEL[i%4])]
    fresh=bank(3600,60,OLD)+bank(3660,40,NEW)
    sets=[{r["family"] for r in z} for z in (tr,val,cal,replay,fresh)]
    assert all(not(a&bb) for i,a in enumerate(sets) for bb in sets[i+1:])
    models=e.train(tr);old=e.train(c.bank(2100,120,e.KINDS))
    policies={};selection={}
    for cap in CAPS:
        for standard in (False,True):
            key=f"{cap}_{'standard' if standard else 'learned'}";trials=[]
            for threshold in (THRESHOLDS if cap>8 else (1e9,)):
                out,w=run(val,models,cap,threshold,standard)
                m=b.mae(val,preds(out,"flat"));cost=w["work"]["grid_fits"]/len(val)
                trials.append({"threshold":threshold,"mae":m,"grid_per_case":cost,"objective":m+.0005*cost})
            policies[key]=min(trials,key=lambda z:z["objective"])["threshold"];selection[key]=trials
    q={};basef={"r6c_flat":lambda x:d.baseline(x,"r6c_flat"),"r6e_return":lambda x:e.route(x,old,(.85,.003),"osiris_return")}
    for name,fn in basef.items():
        p,_,_=base_eval(cal,fn);q[name]=calib(cal,p,[0.]*len(p))
    for key,t in policies.items():
        cap=int(key.split("_")[0]);standard=key.endswith("_standard")
        out,_=run(cal,models,cap,t,standard);u=[z["uncertainty"] for z in out]
        for mode in (("flat",) if standard else ("flat","gate","pyramid")):
            q[key+"_"+mode]=calib(cal,preds(out,mode),u)
    results={}
    for label,rows in (("replay",replay),("fresh",fresh)):
        scores={};predictions={};runs={}
        for name,fn in basef.items():
            p,w,sec=base_eval(rows,fn);predictions[name]=p
            scores[name]=dict(score(rows,p,[0.]*len(p),q[name]),work=w,seconds=sec)
        for key,t in policies.items():
            cap=int(key.split("_")[0]);standard=key.endswith("_standard")
            out,w=run(rows,models,cap,t,standard,audit=not standard);runs[key]=w
            u=[z["uncertainty"] for z in out]
            for mode in (("flat",) if standard else ("flat","gate","pyramid")):
                name=key+"_"+mode;p=preds(out,mode);predictions[name]=p
                scores[name]=dict(score(rows,p,u,q[name]),work=w["work"],seconds_shared_route=w["seconds_excluding_diagnostics"])
        pairs={}
        for cap in CAPS:
            a=f"{cap}_learned_pyramid"
            pairs[str(cap)]={name:b.ci(rows,predictions[name],predictions[a]) for name in ("r6c_flat",f"{cap}_standard_flat",f"{cap}_learned_flat",f"{cap}_learned_gate")}
        results[label]={"scores":scores,"runs":runs,"paired":pairs}
    x=c.public(fresh[0]);fn=lambda z:route(z,models,44,policies["44_learned"])
    original=fn(x);valid=b.admit(x["rows"],x["cutoff"]);assert valid
    z=copy.deepcopy(x);z["rows"].reverse();checks={"order":fn(z)==original}
    for name,r in [("duplicate",dict(valid[0])),("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False})]:
        z=copy.deepcopy(x);z["rows"].append(r);checks[name]=fn(z)==original
    z=copy.deepcopy(x);z["rows"].append(dict(valid[0],value=999));checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(z["rows"],x["cutoff"]))
    checks["hidden_fields"]=fn(dict(x,gold=999,kind="fake",family=-1))==original
    sh=route(x,models,44,policies["44_learned"],shadow_gold=fresh[0]["gold"])
    checks["shadow_isolated"]=all(sh[k]==v for k,v in original.items())
    checks["r6e_exact_replay"]=abs(results["replay"]["scores"]["r6e_return"]["mae"]-.5055124419585613)<1e-9 and abs(results["replay"]["scores"]["r6c_flat"]["mae"]-.4305800591410776)<1e-9
    checks["budgets"]=all(w["work"]["grid_fits"]<=600*int(key.split("_")[0]) for r in results.values() for key,w in r["runs"].items())
    checks["matched"]=all(r["scores"][f"{cap}_learned_{m}"]["work"]==r["scores"][f"{cap}_learned_flat"]["work"] for r in results.values() for cap in CAPS for m in ("gate","pyramid"))
    prior=b.main();checks["r6_r6b_regression"]=all(prior["checks"].values()) and abs(prior["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    s=results["fresh"]["scores"];f=s["r6c_flat"];gates={}
    for cap in CAPS:
        o=s[f"{cap}_learned_pyramid"]
        gates[str(cap)]={"noninferiority":results["fresh"]["paired"][str(cap)]["r6c_flat"]["percentile95"][1]<=.02,"cost":o["work"]["grid_fits"]<=.8*f["work"]["grid_fits"],"novel":o["groups"]["novel"]<=f["groups"]["novel"]+.02,"coverage":o["coverage90"]>=.85}
    return {"id":"TACHYON_R6F_PARETO_SPEAR","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD","counts":[len(tr),len(val),len(cal),len(replay),len(fresh)],"primary_cap":44,"policies":policies,"selection":selection,"checks":checks,"gates":gates,"results":results,"router_weights":models,"limits":["Same-author synthetic; two new mechanism types, no external custodian. Replay disclosed.","Per-case grid-fit cap, not wall time. Matched variants share actual route and work; timing shared includes all outputs, diagnostics separately measured.","Counterfactual shadow uses future labels only after live outputs, never for training or routing. Missed gain conditional on current route, not oracle optimality.","Historical folds correlated; uncertainty threshold empirical; no full canonical 5D or production changes."]}

if __name__=="__main__":print(json.dumps(main(),indent=2,sort_keys=True))
