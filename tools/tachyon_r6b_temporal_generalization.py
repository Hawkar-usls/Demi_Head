"""R6B: bounded synthetic forecasting and authoritative reverse replay."""
import math, random, statistics, time, tracemalloc, json
from collections import Counter, defaultdict
from tools import tachyon_r5f_causal_memory_audit as r5f
from tools import tachyon_r6_axle_chronos_train as r6

SEED=20261129
ARMS=("time_only","asof_history","phase_only","lag_only","axle_full")
def wave(u,kind):
    if kind=="sine": return math.sin(u)
    if kind=="mixture": return .75*math.sin(u)+.25*math.cos(2*u)
    if kind=="triangle": return 2/math.pi*math.asin(math.sin(u))
    return math.sin(u+.11*u*u)

def family(fid):
    rng=random.Random(SEED+fid*1009)
    kind=("triangle" if fid%2 else "chirp") if fid>=440 else ("sine" if fid%2 else "mixture")
    true_period=rng.uniform(8,28)
    nominal=true_period*rng.uniform(.85,1.15)
    phase=rng.uniform(-math.pi,math.pi); amp=rng.uniform(.5,1.7); bias=rng.uniform(-.3,.3)
    def value(t): return bias+amp*wave(2*math.pi*t/true_period+phase,kind)
    rows=[]
    for j in range(8):
        cutoff=rng.uniform(15,65); target=cutoff+rng.uniform(1,9)
        obs=[]
        for i in range(20):
            t=cutoff-rng.uniform(0,2.5*nominal)
            r={"root":f"{fid}:{j}:{i}","t":t,"receipt":t+rng.uniform(0,14),
               "value":value(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.12}
            obs.append(r)
            if rng.random()<.15: obs.append(dict(r))
        rng.shuffle(obs)
        rows.append({"family":fid,"kind":kind,"cutoff":cutoff,"target":target,
                     "period":nominal,"rows":obs,"gold":value(target)+rng.gauss(0,.08)})
    return rows

def admit(rows,cutoff):
    by={}; conflicts=set()
    for r in rows:
        if r["receipt"]>cutoff or r["t"]>cutoff or not r["clock_ok"]: continue
        k=r["root"]
        if k in by and by[k]!=r: conflicts.add(k)
        else: by[k]=r
    return sorted((v for k,v in by.items() if k not in conflicts),key=lambda x:(x["t"],x["root"]))

def feature(c,arm):
    rows=admit(c["rows"],c["cutoff"]); p=c["period"]; h=(c["target"]-c["cutoff"])/p
    base=[h,p/20,c["cutoff"]/50]
    if arm=="time_only": return base
    vals=[r["value"] for r in rows]
    hist=[len(rows)/20,statistics.mean(vals) if vals else 0,
          vals[-1] if vals else 0,vals[-2] if len(vals)>1 else 0,
          (c["target"]-rows[-1]["t"])/p if rows else 0,
          statistics.pstdev(vals) if vals else 0]
    f=base+hist
    if arm in ("phase_only","axle_full"):
        for harmonic in (1,2):
            z=[2*math.pi*harmonic*(c["target"]-r["t"])/p for r in rows]
            for fn in (math.sin,math.cos):
                f.append(sum(r["value"]*fn(a) for r,a in zip(rows,z))/len(rows) if rows else 0)
                f.append(sum(fn(a) for a in z)/len(rows) if rows else 0)
    if arm in ("lag_only","axle_full"):
        f += [statistics.mean([(r["receipt"]-r["t"])/p for r in rows]) if rows else 0,
              statistics.mean([(c["cutoff"]-r["receipt"])/p for r in rows]) if rows else 0]
    return f

def solve(a,b):
    m=[list(x)+[y] for x,y in zip(a,b)]; n=len(m)
    for i in range(n):
        j=max(range(i,n),key=lambda j:abs(m[j][i]))
        m[i],m[j]=m[j],m[i]
        q=m[i][i]
        if abs(q)<1e-12: raise ValueError("singular")
        m[i]=[v/q for v in m[i]]
        for j in range(n):
            if j!=i:
                q=m[j][i]; m[j]=[x-q*y for x,y in zip(m[j],m[i])]
    return [r[-1] for r in m]

def ridge(x,y,lam):
    d=len(x[0]); a=[[sum(r[i]*r[j] for r in x)+(lam if i==j and i else 0) for j in range(d)] for i in range(d)]
    b=[sum(r[i]*v for r,v in zip(x,y)) for i in range(d)]
    return solve(a,b)

def train(rows,arm,lam):
    x=[feature(c,arm) for c in rows]; cols=list(zip(*x))
    mean=[statistics.mean(v) for v in cols]; sd=[max(1e-8,statistics.pstdev(v)) for v in cols]
    norm=lambda r:[1]+[(v-m)/s for v,m,s in zip(r,mean,sd)]
    w=ridge([norm(r) for r in x],[c["gold"] for c in rows],lam)
    return {"mean":mean,"sd":sd,"weights":w}

def predict(c,arm,m):
    x=[1]+[(v-a)/b for v,a,b in zip(feature(c,arm),m["mean"],m["sd"])]
    return sum(v*w for v,w in zip(x,m["weights"]))

def strong(c):
    rows=admit(c["rows"],c["cutoff"])
    if not rows:return 0.
    def f(t):
        u=2*math.pi*(t-c["cutoff"])/c["period"]
        return [1,math.sin(u),math.cos(u),math.sin(2*u),math.cos(2*u)]
    w=ridge([f(r["t"]) for r in rows],[r["value"] for r in rows],.2)
    return sum(a*b for a,b in zip(w,f(c["target"])))

def mae(rows,p):return statistics.mean(abs(c["gold"]-v) for c,v in zip(rows,p))
def evaluate(rows,fn,q):
    start=time.perf_counter(); pred=[fn(c) for c in rows]; seconds=time.perf_counter()-start
    tracemalloc.start()
    for c in rows:fn(c)
    _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    err=[abs(c["gold"]-p) for c,p in zip(rows,pred)]
    return {"n":len(rows),"mae":statistics.mean(err),"rmse":math.sqrt(statistics.mean(e*e for e in err)),
            "interval90_coverage":sum(e<=q for e in err)/len(err),"interval_halfwidth":q,
            "inference_seconds":seconds,"python_peak_bytes":peak},pred

def ci(rows,base,axle):
    fam=defaultdict(list)
    for c,a,b in zip(rows,base,axle):fam[c["family"]].append(abs(c["gold"]-b)-abs(c["gold"]-a))
    vals=[statistics.mean(x) for x in fam.values()];rng=random.Random(SEED+9)
    boot=sorted(statistics.mean(rng.choices(vals,k=len(vals))) for _ in range(2000))
    return {"families":len(vals),"delta_mae_axle_minus_asof":statistics.mean(vals),"percentile95":[boot[50],boot[1949]]}

def reverse(c):
    cons=r5f.constraints(c)
    if cons is None:return r5f.pack_result([],0)
    ab=c["forward_edges"]["A_B"];bc=c["forward_edges"]["B_C"]
    index=defaultdict(list);ops=0
    for a,bs in ab.items():
        for b in bs:index[b].append(a);ops+=1
    eligible=[]
    for b,cs in bc.items():
        for end in cs:
            ops+=1
            if end!=c["terminal"]:continue
            for a in index[b]:
                ops+=1
                if r5f.accepts((a,b,end),cons):eligible.append((a,b,end))
    return r5f.pack_result(eligible,ops)

def main():
    trainrows=[c for f in range(120) for c in family(f)]
    val=[c for f in range(200,240) for c in family(f)]
    test=[c for f in range(400,480) for c in family(f)]
    assert not ({c["family"] for c in trainrows}&{c["family"] for c in test})
    models={}; funcs={}; thresholds={}; training={}
    for arm in ARMS:
        start=time.perf_counter()
        candidates=[]
        for lam in (.1,1,10,100):
            m=train(trainrows,arm,lam)
            candidates.append((mae(val,[predict(c,arm,m) for c in val]),lam,m))
        v,lam,m=min(candidates,key=lambda x:x[0])
        models[arm]=m;funcs[arm]=lambda c,a=arm,model=m:predict(c,a,model)
        training[arm]={"lambda":lam,"validation_mae":v,"training_and_selection_seconds":time.perf_counter()-start}
    funcs["strong_harmonic_ridge"]=strong
    for arm,fn in funcs.items():
        e=sorted(abs(c["gold"]-fn(c)) for c in val);thresholds[arm]=e[min(len(e)-1,math.ceil(.9*(len(e)+1))-1)]
    scores={};pred={}
    for arm,fn in funcs.items():
        scores[arm],pred[arm]=evaluate(test,fn,thresholds[arm])
        for label,idx in [("familiar",range(320)),("unseen",range(320,640))]:
            scores[arm][label+"_mae"]=mae([test[i] for i in idx],[pred[arm][i] for i in idx])
    checks={}
    c=test[0]; raw=c["rows"]; k=c["cutoff"]; valid=admit(raw,k)
    checks["reorder"]=admit(list(reversed(raw)),k)==valid
    checks["duplicate"]=admit(raw+[dict(valid[0])],k)==valid if valid else False
    checks["future"]=admit(raw+[{"root":"future","t":k-1,"receipt":k+1,"value":999,"clock_ok":True}],k)==valid
    checks["clock"]=admit(raw+[{"root":"bad","t":k-1,"receipt":k,"value":999,"clock_ok":False}],k)==valid
    checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in admit(raw+[dict(valid[0],value=999)],k)) if valid else False
    rr={}
    for name,fn in (("forward_exact",r5f.forward_only),("existing_reverse_replay",r5f.reverse_then_forward),("authoritative_reverse",reverse)):
        counter=Counter()
        for x,_,_ in r5f.run_split("heldout"):
            result=fn(x);gold=r5f.gold_reference(x)
            counter["total"]+=1;counter["exact"]+=result["prediction"]==gold
            counter["answers"]+=result["prediction"]!=r5f.ABSTAIN
            counter["unsupported"]+=result["prediction"]!=r5f.ABSTAIN and gold==r5f.ABSTAIN
            counter["operations"]+=result["operations"]
        rr[name]=dict(counter)
    legacy=r6.benchmark()
    checks["r6_retention"]=legacy["scores"]["axle_learned_asof"]["exact"]==1280 and legacy["original_r5c_retrained"]["exact_label_matches"]==320
    checks["reverse_parity"]=rr["authoritative_reverse"]["exact"]==rr["forward_exact"]["exact"]==600
    assert all(checks.values())
    return {"id":"TACHYON_R6B_TEMPORAL_GENERALIZATION","status":"SYNTHETIC_CI_ONLY__PRODUCTION_HOLD",
            "train":len(trainrows),"validation":len(val),"test":len(test),"test_families":80,
            "scores":scores,"training":training,"paired_ci":ci(test,pred["asof_history"],pred["axle_full"]),
            "reverse":rr,"checks":checks,"models":models,"no_production_changes":True,
            "limits":["New synthetic regression task, not the original R6 classification task.","Synthetic waveform families authored here; unseen mechanisms are generator-disjoint by waveform but not externally independent.","All arms receive identical admissible history; time-only intentionally ignores it as ablation; strong harmonic baseline is conventional.","Reverse graph gold is exact forward semantics; operations count includes index build but not all runtime overhead. Not full canonical 5D execution."]}

if __name__=="__main__": print(json.dumps(main(),sort_keys=True,indent=2))
