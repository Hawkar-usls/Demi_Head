"""R6K/AURA R4: matched robust route selection on structured synthetic signals."""
import copy,hashlib,json,math,random,statistics as st,sys,time
from collections import Counter
from pathlib import Path
from tools import tachyon_r6j_aura_distillation as j
from tools import tachyon_r6j_oracle_distillation as s
from tools import tachyon_r6h_conditional_regret as h
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b
from tools import tachyon_r6f_pareto_spear as f
import aura_robust_alternative_r4 as a
import aura_prospective_oracle_r3 as old
OLD=j.OLD;NEW=("asymmetric_clip","frequency_step")
ROUTES=a.ROUTES
OUT=Path("out/tachyon/r6k");OUT.mkdir(parents=True,exist_ok=True)
def mean(x):return st.mean(x)
def save(name,x):
    raw=(json.dumps(x,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()
    (OUT/name).write_bytes(raw);return hashlib.sha256(raw).hexdigest()
def family(fid,kind):
    rng=random.Random(2026113011+fid*1009);p=rng.uniform(9,26);nom=p*rng.uniform(.7,1.3)
    phase=rng.uniform(-math.pi,math.pi);amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);step=rng.uniform(28,55)
    def v(t):
        u=2*math.pi*t/p+phase
        q=max(-.35,min(.85,math.sin(u))) if kind==NEW[0] else math.sin(u+2*math.pi*.55*max(0,t-step)/p)
        return bias+amp*q
    out=[]
    for k in range(6):
        cut=rng.uniform(25,70);target=cut+rng.uniform(1,8);rows=[]
        for i in range(36):
            t=cut-rng.uniform(0,3*nom)
            r={"root":f"{fid}:{k}:{i}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows)
        out.append({"family":fid,"kind":kind,"cutoff":cut,"target":target,"period":nom,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out
def corrupt(r,i,severe=False):
    z=copy.deepcopy(r);rng=random.Random((2026113041 if severe else 2026113031)+i)
    z["period"]*=rng.choice((.5,1.6) if severe else (.65,1.35))
    block=z["cutoff"]-rng.uniform(.2,1.4)*r["period"];memo={};out=[]
    for row in z["rows"]:
        root=row["root"]
        if root not in memo:
            drop=(block-.35*r["period"]<=row["t"]<=block+.35*r["period"] or rng.random()<.22) if severe else rng.random()<.18
            memo[root]=(drop,rng.uniform(0,9 if severe else 5),rng.gauss(0,.25) if severe else 0.)
        drop,delay,noise=memo[root]
        if not drop:out.append(dict(row,receipt=row["receipt"]+delay,value=row["value"]+noise))
    z["rows"]=out;return z
def bank(start,n):return h.bank(start,n,OLD)
def case(x,arch):return j.Case(x) if arch==4 else s.Case(x,"legacy")
def features(z,arch):return z.features() if arch==4 else z.features
def nominal(arch):return [4,40,40,76] if arch==4 else [8,44,44,80]
def merge(z,arch,r):return z.merge(r) if arch==4 else z.merge(r)[1]
def uncertainty(z,arch,r):return z.uncertainty(r) if arch==4 else z.unc(r)
def work(z,arch,r):return dict(z.work) if arch==4 else z.work(r)
def cache(rows,arch):
    start=time.perf_counter();out=[];w=Counter()
    for r in rows:
        z=case(c.public(r),arch);x=features(z,arch);p=[merge(z,arch,q) for q in ROUTES]
        # Work per route for four experts is computed from exact fit eligibility.
        if arch==4:
            costs=[]
            for q in ROUTES:
                k=0
                for i in (0,2)+q:
                    for rr in (z.past,z.rows):
                        n=len(rr[-max(4,(len(rr)+1)//2):]) if i in (2,5) else len(rr)
                        if n>=3:k+=18 if i in (4,5) else 1
                costs.append(k)
        else:costs=[z.work(q)["grid_fits"] for q in ROUTES]
        out.append((x,[abs(r["gold"]-v) for v in p],costs))
        w.update(work(z,arch,(4,5)))
    return out,{"work":dict(w),"seconds":time.perf_counter()-start}
def tune(train,trainbad,val,valbad,base,arch):
    alltr=train+trainbad;cost=nominal(arch);out={};trace={}
    for mode in ("clean","paired","guarded"):
        data=train if mode=="clean" else alltr;choices=[]
        for lam in (10,100):
            m=a.fit([x[0] for x in data],[x[1] for x in data],lam)
            ds=[a.distance(m,x[0]) for x in train]
            thresholds=[None,f.quant(ds,.9),f.quant(ds,.95)] if mode=="guarded" else [None]
            for penalty in (0,.0005,.001,.002,.004):
                for threshold in thresholds:
                    for margin in ((None,.01) if mode=="guarded" else (None,)):
                        if mode=="guarded" and threshold is None and margin is None:continue
                        vals=[]
                        for rows in (val,valbad):
                            idx=[ROUTES.index(a.select(m,x[0],cost,penalty,threshold,margin,mode=="guarded")[0]) for x in rows]
                            vals.append((mean([x[1][i] for x,i in zip(rows,idx)]),mean([x[2][i] for x,i in zip(rows,idx)])))
                        obj=max(vals[k][0]-base[k] for k in (0,1))+.0005*mean([v[1] for v in vals])
                        p={"model":m,"penalty":penalty,"ood":threshold,"margin":margin,"guard":mode=="guarded","arch":arch}
                        choices.append((all(v[1]<=60.8 for v in vals),obj,max(v[1] for v in vals),p,vals))
        feasible=[x for x in choices if x[0]]
        best=min(feasible,key=lambda x:x[1]) if feasible else min(choices,key=lambda x:(x[2],x[1]))
        out[mode]=best[3];trace[mode]={"feasible":best[0],"objective":best[1],"validation_mae_cost":best[4],"candidates":len(choices),"lambda":best[3]["model"]["lambda"],"penalty":best[3]["penalty"],"ood":best[3]["ood"],"margin":best[3]["margin"]}
    return out,trace
def live(x,arch,p=None,forced=None,legacy=False):
    z=case(c.public(x),arch);info={"guard":[]}
    if forced is not None:r=forced
    elif legacy:r,_=old.select(p["model"],features(z,arch),76,p["penalty"])
    else:r,info=a.select(p["model"],features(z,arch),nominal(arch),p["penalty"],p["ood"],p["margin"],p["guard"])
    y=merge(z,arch,r);u=uncertainty(z,arch,r);w=work(z,arch,r)
    assert set(z.cache)==({0,2} if arch==4 else set(range(4)))|set(r)
    assert w["grid_fits"]<=nominal(arch)[ROUTES.index(r)]
    return {"pred":y,"u":u,"route":r,"work":w,"info":info}
def run(rows,fn):
    start=time.perf_counter();out=[fn(c.public(r)) for r in rows];sec=time.perf_counter()-start
    w=Counter();rs=Counter();guards=Counter()
    for o in out:
        w.update(o["work"]);rs[str(o["route"])]+=1
        for g in o["info"]["guard"]:guards[g]+=1
    return out,{"seconds":sec,"work":dict(w),"routes":dict(rs),"guard_reasons":dict(guards),"guard_cases":sum(bool(o["info"]["guard"]) for o in out)}
def arms(rows,pol,prior):
    o={};w={}
    def add(k,fn):o[k],w[k]=run(rows,fn)
    for name,r in (("r6c",(4,5)),("global",(4,)),("local",(5,)),("cheap",())):add(name,lambda x,r=r:live(x,4,forced=r))
    add("r3",lambda x:live(x,4,prior,legacy=True))
    for arch,pp in pol.items():
        for mode,p in pp.items():add(f"{arch}_{mode}",lambda x,arch=int(arch),p=p:live(x,arch,p))
    for ctl in ("global","local"):
        depth=iter(len(v["route"]) for v in o["4_guarded"])
        order=(4,5) if ctl=="global" else (5,4)
        add("matched_"+ctl,lambda x:live(x,4,forced=tuple(sorted(order[:next(depth)]))))
    return o,w
def score(rows,oo,q):
    p=[v["pred"] for v in oo];u=[v["u"] for v in oo];ss=f.score(rows,p,u,q);e=[abs(r["gold"]-v) for r,v in zip(rows,p)]
    ss["groups"]={k:mean(v) for k,types in (("existing",OLD),("novel",NEW)) if (v:=[y for r,y in zip(rows,e) if r["kind"] in types])}
    return ss
def main():
    tr=bank(8100,160);val=bank(8300,60);cal=bank(8400,60)
    fresh=bank(8500,80)+[r for i in range(40) for r in family(8580+i,NEW[i%2])]
    banks=(tr,val,cal,fresh);sets=[{r["family"] for r in x} for x in banks]
    assert all(not x&y for i,x in enumerate(sets) for y in sets[i+1:])
    assert len(OLD)==16 and len(fresh)==720
    trbad=[corrupt(r,i) for i,r in enumerate(tr)];valbad=[corrupt(r,10000+i) for i,r in enumerate(val)];calbad=[corrupt(r,20000+i) for i,r in enumerate(cal)]
    mild=[corrupt(r,30000+i) for i,r in enumerate(fresh)];severe=[corrupt(r,40000+i,True) for i,r in enumerate(fresh)]
    assert all(r["gold"]==z["gold"] for x,y in ((tr,trbad),(val,valbad),(cal,calbad),(fresh,mild),(fresh,severe)) for r,z in zip(x,y))
    pol={};tuning={};training={};base=None
    for arch in (4,6):
        data=[];costs=[]
        for rows in (tr,trbad,val,valbad):
            x,w=cache(rows,arch);data.append(x);costs.append(w)
        if arch==4:base=[mean([r[1][3] for r in x]) for x in data[2:]]
        pp,trace=tune(*data,base,arch);pol[str(arch)]=pp;tuning[str(arch)]=trace;training[str(arch)]=costs
    x,y,pw=j.resolved(h.bank(7000,160,OLD));prior={"model":old.fit(x,y,10),"penalty":.001}
    frozen=save("model.json",{"policies":pol,"prior":prior})
    # Separate paired calibration; no exam outcomes used to choose policy or radius.
    ca,cw=arms(cal+calbad,pol,prior);q={k:f.calib(cal+calbad,[v["pred"] for v in o],[v["u"] for v in o]) for k,o in ca.items()}
    results={}
    for name,rows in (("fresh",fresh),("mild",mild),("severe",severe)):
        oo,w=arms(rows,pol,prior)
        # Persist prospective predictions before retrospective audit.
        predhash=save(name+"-predictions.json",oo)
        ss={k:dict(score(rows,o,q[k]),**w[k]) for k,o in oo.items()}
        pp=lambda k:[v["pred"] for v in oo[k]]
        pairs={k:b.ci(rows,pp("r6c"),pp(k)) for k in oo if k!="r6c"}
        comparisons={k:b.ci(rows,pp(k),pp("4_guarded")) for k in ("r3","4_clean","4_paired","6_guarded","matched_global","matched_local")}
        loss=[[abs(r["gold"]-oo[k][i]["pred"]) for k in ("cheap","global","local","r6c")] for i,r in enumerate(rows)]
        oracle=mean([min(v) for v in loss])
        assert hashlib.sha256((OUT/(name+"-predictions.json")).read_bytes()).hexdigest()==predhash
        results[name]={"scores":ss,"paired_vs_r6c":pairs,"comparisons_primary":comparisons,"oracle_mae_four":oracle,"primary_regret":ss["4_guarded"]["mae"]-oracle,"predictions_hash":predhash}
    checks={"family_disjoint":True,"paired_gold_unchanged":True,"frozen":hashlib.sha256((OUT/"model.json").read_bytes()).hexdigest()==frozen,
        "r6c_exact":all(abs(live(c.public(r),4,forced=(4,5))["pred"]-c.candidates(c.public(r))[0]["flat"])<1e-10 for r in fresh[:24])}
    x=c.public(fresh[0]);p=pol["4"]["guarded"];orig=live(x,4,p)
    zz=copy.deepcopy(x);zz["rows"].reverse();checks["order"]=live(zz,4,p)==orig
    checks["hidden"]=live(dict(x,gold=999,family=-1,kind="fake"),4,p)==orig
    zz=copy.deepcopy(x);zz["rows"].append({"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True});checks["future"]=live(zz,4,p)==orig
    checks["caps"]=all(z["scores"][f"{arch}_{m}"]["work"]["grid_fits"]<=720*(76 if arch==4 else 80) for z in results.values() for arch in (4,6) for m in ("clean","paired","guarded"))
    assert all(checks.values()),checks
    gates={name+"_noninferiority":z["paired_vs_r6c"]["4_guarded"]["percentile95"][1]<=.02 for name,z in results.items()}
    gates["cost"]=all(z["scores"]["4_guarded"]["work"]["grid_fits"]<=.8*z["scores"]["r6c"]["work"]["grid_fits"] for z in results.values())
    gates["novel"]=all(z["scores"]["4_guarded"]["groups"]["novel"]<=z["scores"]["r6c"]["groups"]["novel"]+.02 for z in results.values())
    gates["coverage"]=all(z["scores"]["4_guarded"]["coverage90"]>=.85 for z in results.values())
    result={"id":"AURA_R4_TACHYON_R6K","status":"STRUCTURED_ONLY__SNAP_HOLD__PRODUCTION_HOLD","counts":[len(x) for x in banks],"model_hash":frozen,"checks":checks,"gates":gates,"tuning":tuning,"training":training,"prior_training":pw,"calibration":q,"calibration_work":cw,"results":results}
    save("result.json",result)
    print("R6K_SUMMARY="+json.dumps({k:v for k,v in result.items() if k!="results"},sort_keys=True),flush=True)
    for k,v in results.items():print("R6K_"+k.upper()+"="+json.dumps(v,sort_keys=True),flush=True)
if __name__=="__main__":main()
