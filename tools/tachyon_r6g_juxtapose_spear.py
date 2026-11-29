"""R6G: source-linked JUXTAPOSE route tournament, bounded prospective forecast."""
import math, random, statistics as st, time, json, copy
from collections import Counter
from tools import tachyon_r6f_pareto_spear as f
from tools import tachyon_r6e_adaptive_spear as e
from tools import tachyon_r6d_osiris_directed as d
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b

CAPS=(8,44,80)
ROUTES=((),(4,),(5,),(4,5),(5,4))
SUBSETS=ROUTES[:4]
OLD=f.OLD+f.NEW
NEW=("logistic_shift","phase_reset")
def new_family(fid,kind):
    rng=random.Random(2026113007+fid*1009)
    p=rng.uniform(9,26);nominal=p*rng.uniform(.7,1.3);phase=rng.uniform(-math.pi,math.pi)
    amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);center=rng.uniform(20,50)
    def v(t):
        u=2*math.pi*t/p+phase
        if kind=="logistic_shift":q=.55*math.sin(u)+.65*math.tanh((t-center)/3.5)
        else:q=math.sin(u+(1.8 if t>=center else 0.))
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
def fresh_bank():
    return f.bank(4500,60,OLD)+[r for i in range(40) for r in new_family(4560+i,NEW[i%2])]

class Case:
    def __init__(self,x):
        self.x=c.public(x);self.parts=e.prep(self.x)
        _,_,hold,self.k,self.j=self.parts;self.truth=[r["value"] for r in hold]
        self.work=Counter();self.cache={}
        self.cheap=[self.get(i) for i in range(4)]
        self.base=self.merge(())
        self.features=e.features(self.x,self.parts,self.cheap,self.base,self.truth)
        self.unc=self.uncertainty(())
    def get(self,i):
        if i not in self.cache:self.cache[i]=e.leaf(self.x,self.parts,i,self.work)
        return self.cache[i]
    def merge(self,route):
        return e.combine([self.get(i) for i in (*range(4),*route)],self.truth,slice(0,self.k))
    def uncertainty(self,route):
        ids=(*range(4),*route);v=self.merge(route)
        return max(e.err(v,self.truth,slice(self.k,self.j)),st.pstdev([self.get(i)[1] for i in ids]))
    def returned(self,route):
        accepted=[];decisions=[]
        for i in route:
            before=self.merge(accepted);after=self.merge(accepted+[i])
            ok=e.err(after,self.truth,slice(self.j,None))<=e.err(before,self.truth,slice(self.j,None))+.02
            decisions.append((i,ok,before[1],after[1]))
            if ok:accepted.append(i)
        gate=self.merge(accepted)[1]
        groups=[e.combine([self.get(i) for i in (*range(4),*accepted) if i in g],self.truth,slice(0,self.k)) for g in ((0,1,4),(2,3,5))]
        pyramid=e.combine(groups,self.truth,slice(self.j,None))[1]
        return gate,pyramid,decisions

def train(rows):
    start=time.perf_counter();X=[];Y=[[] for _ in SUBSETS];unc=[];work=Counter();wins=Counter();order_loss=Counter()
    for r in rows:
        z=Case(r);X.append(z.features);unc.append(z.unc)
        losses=[]
        for i,s in enumerate(SUBSETS):
            loss=abs(r["gold"]-z.merge(s)[1]);Y[i].append(loss);losses.append(loss)
        wins[str(SUBSETS[min(range(4),key=lambda i:losses[i])])]+=1
        for s in ROUTES:
            g,_,_=z.returned(s);order_loss[str(s)]+=abs(r["gold"]-g)
        work.update(z.work)
    return [b.ridge(X,y,10.) for y in Y],(f.quant(unc,.33),f.quant(unc,.67)),{"work":dict(work),"seconds":time.perf_counter()-start,"champions":dict(wins),"hard_order_mae":{k:v/len(rows) for k,v in order_loss.items()}}

def choose(z,models,bounds,cap,penalty):
    slots=(cap-8)//36
    mode="COLD" if z.unc>=bounds[1] else "WARM" if z.unc>=bounds[0] else "HOT"
    lo=slots if mode=="COLD" else min(1,slots) if mode=="WARM" else 0
    legal=[s for s in SUBSETS if lo<=len(s)<=slots]
    predicted={s:sum(v*w for v,w in zip(z.features,models[i])) for i,s in enumerate(SUBSETS)}
    route=min(legal,key=lambda s:(predicted[s]+penalty*36*len(s),len(s),s))
    if len(route)==2:route=tuple(sorted(route,key=lambda i:(predicted[(i,)],i)))
    return route,mode,mode=="COLD" and slots<2

def run_case(x,models,bounds,cap,penalty,alpha,standard=False):
    z=Case(x);route,mode,limited=choose(z,models,bounds,cap,penalty)
    if standard:route=tuple((4,5)[:len(route)])
    flat=z.merge(route)[1];gate,pyr,decisions=z.returned(route)
    out={"flat":flat,"hard":gate,"soft":(1-alpha)*flat+alpha*gate,
         "pyramid":(1-alpha)*flat+alpha*pyr,"u":z.uncertainty(route),"route":route,"mode":mode,
         "resource_limited":limited,"work":dict(z.work),"decisions":decisions}
    assert set(z.cache)==set(range(4))|set(route) and z.work["grid_fits"]<=cap
    return out,z

def audit(z,out,gold,cap):
    before=dict(z.work);start=time.perf_counter();a=Counter();route=out["route"];base=out["flat"]
    for i,ok,p,q in out["decisions"]:
        delta=abs(gold-p)-abs(gold-q);a["accepted" if ok else "rejected"]+=1
        if ok and delta<-.02:a["harmful_accepted"]+=1
        if not ok and delta>.02:a["beneficial_rejected"]+=1
    for i in (4,5):
        if i not in route:
            a["unattempted"]+=1
            alt=z.merge(route+(i,))[1]
            if abs(gold-base)-abs(gold-alt)>.02:
                a["beneficial_budget_blocked" if len(route)>=(cap-8)//36 else "beneficial_available_slot"]+=1
            if len(route)==1:
                a["single_route_comparisons"]+=1
                if abs(gold-base)-abs(gold-z.merge((i,))[1])>.02:a["wrong_single_choice"]+=1
    return dict(a),dict(z.work-Counter(before)),time.perf_counter()-start

def evaluate(rows,models,bounds,cap,penalty,alpha,standard=False,shadow=False):
    now=time.perf_counter();out=[];work=Counter();modes=Counter();depth=Counter();diag=Counter();shadowwork=Counter();shadowsec=0.
    for r in rows:
        v,z=run_case(c.public(r),models,bounds,cap,penalty,alpha,standard)
        out.append(v);work.update(v["work"]);modes[v["mode"]]+=1;depth[str(len(v["route"]))]+=1
        if shadow:
            a,w,s=audit(z,v,r["gold"],cap);diag.update(a);shadowwork.update(w);shadowsec+=s
    return out,{"work":dict(work),"modes":dict(modes),"depth":dict(depth),"resource_limited":sum(v["resource_limited"] for v in out),
                "seconds":time.perf_counter()-now-shadowsec,"audit":dict(diag),"audit_work":dict(shadowwork),"audit_seconds":shadowsec}

def pred(out,key):return [x[key] for x in out]
def score(rows,p,u,cal):
    result=f.score(rows,p,u,cal)
    errors=[abs(r["gold"]-v) for r,v in zip(rows,p)]
    result["groups"]={k:st.mean(vals) for k,g in (("existing",OLD),("novel",NEW)) if (vals:=[v for r,v in zip(rows,errors) if r["kind"] in g])}
    return result
def basic(rows,fn):
    p,w,s=f.base_eval(rows,fn)
    return p,[0.]*len(p),{"work":w,"seconds":s}

def main():
    tr=f.bank(4000,120,OLD);val=f.bank(4200,48,OLD);cal=f.bank(4300,48,OLD)
    replay=f.bank(3600,60,f.OLD)+f.bank(3660,40,f.NEW);fresh=fresh_bank()
    sets=[{r["family"] for r in z} for z in (tr,val,cal,replay,fresh)]
    assert all(not(a&bb) for i,a in enumerate(sets) for bb in sets[i+1:])
    models,bounds,training=train(tr)
    ordinary=e.train(tr);old=e.train(f.bank(3100,100,f.OLD))
    policies={};tuning=Counter();start=time.perf_counter()
    for cap in CAPS:
        trials=[]
        for penalty in (0.,.0005,.001,.002,.004):
            out,w=evaluate(val,models,bounds,cap,penalty,0.)
            tuning.update(w["work"])
            trials.append((b.mae(val,pred(out,"flat"))+.0005*w["work"]["grid_fits"]/len(val),penalty))
        penalty=min(trials)[1]
        out,w=evaluate(val,models,bounds,cap,penalty,1.);tuning.update(w["work"])
        alphas=[(b.mae(val,[(1-a)*z["flat"]+a*z["hard"] for z in out]),a) for a in (0.,.25,.5,1.)]
        policies[cap]={"penalty":penalty,"alpha":min(alphas)[1],"trials":trials,"alpha_trials":alphas}
    tuning_seconds=time.perf_counter()-start
    # Ordinary comparator uses its own validation-only threshold, same training families.
    ordinary_threshold={}
    for cap in CAPS:
        trials=[]
        for t in f.THRESHOLDS if cap>8 else (1e9,):
            o,w=f.run(val,ordinary,cap,t);tuning.update(w["work"])
            trials.append((b.mae(val,f.preds(o,"flat"))+.0005*w["work"]["grid_fits"]/len(val),t))
        ordinary_threshold[cap]=min(trials)[1]
    def arms(rows,shadow=False):
        ps={};us={};works={};audits={}
        ps["r6c"],us["r6c"],works["r6c"]=basic(rows,lambda x:d.baseline(x,"r6c_flat"))
        for cap,std,t,name in ((44,True,.03,"r6f_standard44"),(80,False,.08,"r6f_learned80")):
            o,w=f.run(rows,old,cap,t,std);ps[name]=f.preds(o,"flat");us[name]=f.preds(o,"uncertainty");works[name]=dict(work=w["work"],seconds=w["seconds_excluding_diagnostics"])
        for cap in CAPS:
            p=policies[cap];key=str(cap)
            for std in (False,True):
                out,w=evaluate(rows,models,bounds,cap,p["penalty"],p["alpha"],std,shadow and not std)
                for m in (("flat",) if std else ("flat","hard","soft","pyramid")):
                    name=key+("_matched_" if std else "_juxta_")+m
                    ps[name]=pred(out,m);us[name]=pred(out,"u");works[name]=w
                if not std:audits[key]=w
            o,w=f.run(rows,ordinary,cap,ordinary_threshold[cap]);name=key+"_ordinary"
            ps[name]=f.preds(o,"flat");us[name]=f.preds(o,"uncertainty");works[name]=dict(work=w["work"],seconds=w["seconds_excluding_diagnostics"])
        # Full six with the same R6E expert definitions.
        out=[];u=[];w=Counter();now=time.perf_counter()
        for r in rows:
            z=Case(r);out.append(z.merge((4,5))[1]);u.append(z.uncertainty((4,5)));w.update(z.work)
        ps["full_six"]=out;us["full_six"]=u;works["full_six"]={"work":dict(w),"seconds":time.perf_counter()-now}
        return ps,us,works,audits
    p,u,_,_=arms(cal);q={k:f.calib(cal,p[k],u[k]) for k in p}
    results={}
    for label,rows in (("replay",replay),("fresh",fresh)):
        p,u,w,a=arms(rows,True);scores={k:dict(score(rows,p[k],u[k],q[k]),**w[k]) for k in p}
        pairs={k:{ref:b.ci(rows,p[ref],p[k]) for ref in ("r6c",k.split("_")[0]+"_matched_flat",k.split("_")[0]+"_juxta_flat")} for k in p if k.endswith("_juxta_soft")}
        results[label]={"scores":scores,"paired":pairs,"audit":a}
    x=c.public(fresh[0]);p=policies[44]
    def fn(x):return run_case(x,models,bounds,44,p["penalty"],p["alpha"])[0]
    original=fn(x);valid=b.admit(x["rows"],x["cutoff"]);assert valid
    z=copy.deepcopy(x);z["rows"].reverse();checks={"order":fn(z)==original}
    for name,r in (("duplicate",dict(valid[0])),("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False})):
        z=copy.deepcopy(x);z["rows"].append(r);checks[name]=fn(z)==original
    z=copy.deepcopy(x);z["rows"].append(dict(valid[0],value=999));checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(z["rows"],x["cutoff"]))
    checks["hidden"]=fn(dict(x,gold=999,kind="fake",family=-1))==original
    out,z=run_case(x,models,bounds,44,p["penalty"],p["alpha"]);before=copy.deepcopy(out);audit(z,out,fresh[0]["gold"],44);checks["shadow_isolated"]=out==before
    checks["caps"]=all(v["work"]["grid_fits"]<=600*cap for r in results.values() for cap in CAPS for k,v in r["scores"].items() if k.startswith(str(cap)+"_"))
    checks["matched_depth"]=all(r["scores"][str(cap)+"_juxta_flat"]["depth"]==r["scores"][str(cap)+"_matched_flat"]["depth"] for r in results.values() for cap in CAPS)
    s=results["replay"]["scores"]
    checks["r6f_exact_replay"]=abs(s["r6c"]["mae"]-.49801143684799776)<1e-9 and abs(s["r6f_standard44"]["mae"]-.4986951264983247)<1e-9 and abs(s["r6f_learned80"]["mae"]-.4985783586686759)<1e-9
    prior=b.main();checks["r6_r6b_regression"]=all(prior["checks"].values()) and abs(prior["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    s=results["fresh"]["scores"];o=s["44_juxta_soft"];base=s["r6c"]
    gates={"noninferiority":results["fresh"]["paired"]["44_juxta_soft"]["r6c"]["percentile95"][1]<=.02,"cost":o["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],"novel":o["groups"]["novel"]<=base["groups"]["novel"]+.02,"coverage":o["coverage90"]>=.85}
    return {"id":"TACHYON_R6G_JUXTAPOSE","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD","counts":[len(tr),len(val),len(cal),len(replay),len(fresh)],"bounds":bounds,"training":training,"tuning_work":dict(tuning),"juxta_tuning_seconds":tuning_seconds,"policies":policies,"ordinary_threshold":ordinary_threshold,"results":results,"checks":checks,"gates":gates,"limits":["Historical diagnostics and author-generated synthetic future targets, not exact future authority. HOT experimental, no independent exact calibration.","Only five continuations of two expensive leaves; four cheap leaves mandatory. Audit costs separate, training/tuning not free; ordinary training not metered here.","Matched branch counts not exact identical numerical fit counts in rare small histories. Shared output time, no production integration or canonical 5D."]}
if __name__=="__main__":print(json.dumps(main(),indent=2,sort_keys=True))
