"""R6C: three-part recursive temporal model, offline synthetic exam."""
import math, random, statistics as st, json, time, copy
from collections import Counter
from tools import tachyon_r6b_temporal_generalization as b

SEED=2026112903
ARMS=("asof","phase","fixed_harmonic","global_adaptive","multiscale_mean","flat","pyramid")
def family(fid,kind):
    rng=random.Random(SEED+fid*1009)
    period=rng.uniform(9,26); nominal=period*rng.uniform(.7,1.3)
    phase=rng.uniform(-math.pi,math.pi); amp=rng.uniform(.5,1.6); bias=rng.uniform(-.4,.4)
    switch=rng.uniform(16,40); drift=rng.uniform(.04,.12)
    def v(t):
        u=2*math.pi*t/period+phase
        if kind=="sine": q=math.sin(u)
        elif kind=="mixture": q=.75*math.sin(u)+.25*math.cos(2*u)
        elif kind=="triangle": q=2/math.pi*math.asin(math.sin(u))
        elif kind=="chirp": q=math.sin(u+drift*u*u)
        elif kind=="switch": q=math.sin(u+2*math.pi*max(0,t-switch)/period*.65)
        else: q=.65*math.tanh((t-switch)/7)+.35*math.sin(t/17+phase)
        return bias+amp*q
    out=[]
    for j in range(6):
        cutoff=rng.uniform(25,70); target=cutoff+rng.uniform(1,8)
        rows=[]
        for i in range(36):
            t=cutoff-rng.uniform(0,3*nominal)
            r={"root":f"{fid}:{j}:{i}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows)
        out.append({"family":fid,"kind":kind,"cutoff":cutoff,"target":target,"period":nominal,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out

def bank(start,n,kinds):
    return [c for i in range(n) for c in family(start+i,kinds[i%len(kinds)])]

def public(c):
    return {k:c[k] for k in ("cutoff","target","period","rows")}

def fit(rows,p,mode,origin):
    if not rows: return lambda t:0.
    center=st.mean(r["value"] for r in rows)
    if len(rows)<3:return lambda t:center
    def basis(t,f,drift):
        z=(t-origin)/p
        if mode=="trend":return [1,z]
        u=2*math.pi*(f*z+drift*z*z)
        return [1,math.sin(u),math.cos(u),math.sin(2*u),math.cos(2*u)]
    grid=[(1,0)] if mode in ("trend","fixed") else [(f,d) for f in (.65,.85,1,1.2,1.5,1.9) for d in (-.16,0,.16)]
    best=None
    for f,d in grid:
        x=[basis(r["t"],f,d) for r in rows]; y=[r["value"] for r in rows]
        w=b.ridge(x,y,.25)
        loss=st.mean((sum(a*k for a,k in zip(z,w))-v)**2 for z,v in zip(x,y))+.015*(abs(f-1)+abs(d))
        if best is None or loss<best[0]:best=(loss,f,d,w)
    _,f,d,w=best
    return lambda t:max(-3,min(3,sum(a*k for a,k in zip(basis(t,f,d),w))))

def leaf(rows,train,hold,p,target,mode,local):
    def window(r): return r[-max(4,(len(r)+1)//2):] if local else r
    # Left lobe: reconstruct from history only. Right lobe: extrapolate.
    past=fit(window(train),p,mode,train[-1]["t"] if train else target)
    replay=[past(r["t"]) for r in hold]
    final=fit(window(rows),p,mode,rows[-1]["t"] if rows else target)(target)
    return (replay,final)

def combine(children,truth,weighted=True):
    # Upper diamond: validate on known historical suffix, never target.
    err=[st.mean(abs(a-y) for a,y in zip(c[0],truth)) if truth else 1 for c in children]
    weights=[1/(.15+e) if weighted else 1 for e in err]
    s=sum(weights); weights=[w/s for w in weights]
    return ([sum(w*c[0][i] for w,c in zip(weights,children)) for i in range(len(truth))],
            sum(w*c[1] for w,c in zip(weights,children)))

def candidates(c):
    rows=b.admit(c["rows"],c["cutoff"]);p=c["period"];t=c["target"]
    h=min(4,max(0,len(rows)-5))
    train=rows[:-h] if h else rows; hold=rows[-h:] if h else []
    truth=[r["value"] for r in hold]
    leaves=[leaf(rows,train,hold,p,t,mode,local) for local in (False,True) for mode in ("trend","adaptive")]
    global_node=combine(leaves[:2],truth); local_node=combine(leaves[2:],truth)
    # The same four leaves feed a flat control and a depth-two three-part hierarchy.
    return {"global_adaptive":leaves[1][1],"multiscale_mean":combine(leaves,truth,False)[1],
            "flat":combine(leaves,truth)[1],"pyramid":combine([global_node,local_node],truth)[1]},leaves

def score(rows,pred,q):
    e=[abs(c["gold"]-v) for c,v in zip(rows,pred)]
    by={k:st.mean(x for c,x in zip(rows,e) if c["kind"]==k) for k in sorted({c["kind"] for c in rows})}
    familiar={"sine","mixture","triangle"}
    return {"n":len(e),"mae":st.mean(e),"rmse":math.sqrt(st.mean(x*x for x in e)),
      "familiar_mae":st.mean(x for c,x in zip(rows,e) if c["kind"] in familiar),
      "unseen_mae":st.mean(x for c,x in zip(rows,e) if c["kind"] not in familiar),
      "per_type":by,"interval90_coverage":sum(x<=q for x in e)/len(e),"halfwidth":q}

def main():
    train=bank(1000,100,("sine","mixture","triangle"))
    val=bank(1200,40,("sine","mixture","triangle"))
    test=bank(1400,40,("sine","mixture","triangle"))+bank(1500,60,("chirp","switch","aperiodic"))
    assert len({c["family"] for c in train+val+test})==240
    models={}; fun={}
    for name,arm in (("asof","asof_history"),("phase","phase_only")):
        chosen=min([(b.mae(val,[b.predict(public(c),arm,m) for c in val]),lam,m)
                    for lam in (.1,1,10,100) for m in [b.train(train,arm,lam)]],key=lambda z:z[0])
        models[name]={"lambda":chosen[1],"model":chosen[2]}
        fun[name]=lambda c,a=arm,m=chosen[2]:b.predict(c,a,m)
    fun["fixed_harmonic"]=b.strong
    for arm in ARMS[3:]:fun[arm]=lambda c,a=arm:candidates(c)[0][a]
    scores={}; predictions={}
    for arm in ARMS:
        fn=fun[arm]
        errs=sorted(abs(c["gold"]-fn(public(c))) for c in val)
        q=errs[min(len(errs)-1,math.ceil(.9*(len(errs)+1))-1)]
        now=time.perf_counter();pred=[fn(public(c)) for c in test];elapsed=time.perf_counter()-now
        scores[arm]=score(test,pred,q);scores[arm]["seconds"]=elapsed
        predictions[arm]=pred
    c=public(test[0]);rows=c["rows"];k=c["cutoff"];valid=b.admit(rows,k);assert valid
    x=copy.deepcopy(c);x["rows"].reverse()
    base=candidates(c)[0]
    checks={"order":candidates(x)[0]==base}
    for label,r in [("duplicate",dict(valid[0])),("future",{"root":"future","t":k-1,"receipt":k+1,"value":999,"clock_ok":True}),
                    ("clock",{"root":"clock","t":k-1,"receipt":k,"value":999,"clock_ok":False})]:
        x=copy.deepcopy(c);x["rows"].append(r);checks[label]=candidates(x)[0]==base
    x=copy.deepcopy(c);x["rows"].append(dict(valid[0],value=999))
    checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(x["rows"],k))
    checks["hidden_fields"]=public(dict(test[0],gold=999,kind="forged",family=-1))==c
    outputs,leaves=candidates(c);checks["shared_leaves"]=len(leaves)==4 and all(math.isfinite(v) for v in outputs.values())
    old=b.main()
    checks["r6_and_r6b_regression"]=all(old["checks"].values()) and abs(old["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    return {"id":"TACHYON_R6C_FRACTAL_ADAPTIVE","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD",
      "train":len(train),"validation":len(val),"test":len(test),"scores":scores,"checks":checks,"models":models,
      "paired_vs_flat":b.ci(test,predictions["flat"],predictions["pyramid"]),
      "paired_vs_phase":b.ci(test,predictions["phase"],predictions["pyramid"]),
      "limits":["New synthetic generator, no independent external test; calibration on familiar waveform types only.",
      "Shared leaf evidence not independent. Pyramid validates historical suffix, not physical time reversal or full 5D.",
      "All four candidate arms compute same four leaves in this prototype; timings include redundant computation and are not optimized cost comparisons.",
      "R6B-style linear models retrained on new bank; local expert fits are ridge regression; production weights untouched."]}

if __name__=="__main__":print(json.dumps(main(),sort_keys=True,indent=2))
