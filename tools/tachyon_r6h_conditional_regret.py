"""R6H: conditional-regret learning and actual bounded dynamic search."""
import math, random, statistics as st, time, json, copy, hashlib
from collections import Counter
from tools import tachyon_r6g_juxtapose_spear as g
from tools import tachyon_r6f_pareto_spear as f
from tools import tachyon_r6e_adaptive_spear as e
from tools import tachyon_r6d_osiris_directed as d
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b

CAPS=(8,44,80)
OLD=g.OLD+g.NEW
NEW=("frequency_wobble","relaxation")
def family(fid,kind):
    rng=random.Random(2026113008+fid*1009)
    p=rng.uniform(9,26); nominal=p*rng.uniform(.7,1.3); phase=rng.uniform(-math.pi,math.pi)
    amp=rng.uniform(.5,1.6); bias=rng.uniform(-.4,.4); center=rng.uniform(16,45)
    def v(t):
        u=2*math.pi*t/p+phase
        if kind=="frequency_wobble": q=math.sin(u+1.2*math.sin(.28*u))
        else: q=.7*(2*math.exp(-((t-center)%p)/(.22*p))-1)+.3*math.sin(u)
        return bias+amp*q
    out=[]
    for j in range(6):
        cutoff=rng.uniform(25,70); target=cutoff+rng.uniform(1,8);rows=[]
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
        k=kinds[i%len(kinds)]
        out.extend((g.new_family if k in g.NEW else family if k in NEW else lambda fid,kind:f.bank(fid,1,(kind,)))(start+i,k))
    return out

def dot(x,w):return sum(a*v for a,v in zip(x,w))
def expand(x):
    z=[max(-4.,min(4.,v)) for v in x]
    return z+[v*v for v in z[1:]]
def first_features(z):
    rows,past,hold,k,j=z.parts;p=z.x["period"]
    gaps=[(v["t"]-u["t"])/p for u,v in zip(rows,rows[1:])]
    er=[e.err(ch,z.truth,slice(k,j)) for ch in z.cheap]
    return list(z.features)+[len(rows)/36,len(hold)/9,st.mean(gaps) if gaps else 0.,
      max(gaps,default=0.),abs(z.cheap[0][1]-z.cheap[2][1]),abs(z.cheap[1][1]-z.cheap[3][1]),*er,
      z.cheap[1][1]-z.cheap[3][1],z.unc]
def second_features(z,i):
    s=z.merge((i,));other=z.base
    return first_features(z)+[float(i==5),z.uncertainty((i,)),e.err(s,z.truth,slice(z.k,z.j)),
      e.err(other,z.truth,slice(z.k,z.j))-e.err(s,z.truth,slice(z.k,z.j)),
      e.err(s,z.truth,slice(z.j,None))-e.err(other,z.truth,slice(z.j,None)),abs(s[1]-other[1])]
def train(rows):
    start=time.perf_counter();X=[];Y=[[],[],[]];X2=[];Y2=[];work=Counter();unc=[]
    for r in rows:
        z=g.Case(r);x=expand(first_features(z));X.append(x);unc.append(z.unc)
        y=r["gold"];loss={s:abs(y-z.merge(s)[1]) for s in g.SUBSETS}
        Y[0].append(loss[(5,)]-loss[(4,)])
        Y[1].append(loss[()]-loss[(4,)])
        Y[2].append(loss[()]-loss[(5,)])
        for i in (4,5):
            X2.append(expand(second_features(z,i)));Y2.append(loss[(i,)]-loss[(4,5)])
        work.update(z.work)
    return {"rank":b.ridge(X,Y[0],20.),"gain":[b.ridge(X,y,20.) for y in Y[1:]],"second":b.ridge(X2,Y2,20.)},(f.quant(unc,.33),f.quant(unc,.67)),{"work":dict(work),"seconds":time.perf_counter()-start}
def mode(u,bounds):return 2 if u>=bounds[1] else 1 if u>=bounds[0] else 0
NAMES=("HOT","WARM","COLD")
def live(x,m,bounds,cap,policy,forced=None):
    z=g.Case(x);slots=(cap-8)//36;feat=expand(first_features(z));threshold,contradiction=policy
    rank=dot(feat,m["rank"]);i=4 if rank>=0 else 5
    gains=[dot(feat,w) for w in m["gain"]]
    initial=mode(z.unc,bounds);state=initial;trace=[NAMES[state]];r=[];blocked=False
    if forced is not None:
        r=list(forced)
        for v in r:z.get(v)
    elif slots and (state>0 or gains[i-4]>threshold):
        r=[i];z.get(i);u=z.uncertainty(r)
        observed=e.err(z.merge(r),z.truth,slice(z.k,z.j))-e.err(z.base,z.truth,slice(z.k,z.j))
        state=max(mode(u,bounds),min(2,initial+1) if observed>contradiction else 0)
        trace.append(NAMES[state])
        gain=dot(expand(second_features(z,i)),m["second"])
        wants=state==2 or gain>threshold
        if wants and slots>1:
            r.append(9-i);z.get(9-i);trace.append(NAMES[mode(z.uncertainty(r),bounds)])
        elif wants:blocked=True
    elif state>0:blocked=True
    flat=z.merge(r)[1];gate,pyr,decisions=z.returned(r)
    assert set(z.cache)==set(range(4))|set(r) and z.work["grid_fits"]<=cap
    return {"flat":flat,"hard":gate,"pyramid":pyr,"u":z.uncertainty(r),"route":tuple(r),"trace":tuple(trace),"blocked":blocked,"work":dict(z.work),"decisions":decisions},z
def evaluate(rows,m,bounds,cap,policy,forced=None,shadow=False):
    start=time.perf_counter();out=[];w=Counter();a=Counter();sw=Counter();ss=0.;trans=Counter();depth=Counter()
    for k,r in enumerate(rows):
        v,z=live(c.public(r),m,bounds,cap,policy,None if forced is None else forced[k])
        out.append(v);w.update(v["work"]);depth[str(len(v["route"]))]+=1
        for before,after in zip(v["trace"],v["trace"][1:]):trans[before+"->"+after]+=1
        if shadow:
            aa,ww,sec=g.audit(z,v,r["gold"],cap);a.update(aa);sw.update(ww);ss+=sec
    return out,{"work":dict(w),"seconds":time.perf_counter()-start-ss,"depth":dict(depth),"transitions":dict(trans),"blocked":sum(v["blocked"] for v in out),"audit":dict(a),"audit_work":dict(sw),"audit_seconds":ss}
def preds(o,key):return [z[key] for z in o]
def mixed(o,alpha):return [(1-alpha)*z["flat"]+alpha*z["pyramid"] for z in o]
def score(rows,p,u,q):
    s=f.score(rows,p,u,q);errors=[abs(r["gold"]-v) for r,v in zip(rows,p)]
    s["groups"]={k:st.mean(v) for k,ks in (("existing",OLD),("novel",NEW)) if (v:=[x for r,x in zip(rows,errors) if r["kind"] in ks])}
    return s
def main():
    tr=bank(5000,140,OLD);val=bank(5200,56,OLD);cal=bank(5300,56,OLD)
    replay=g.fresh_bank();fresh=bank(5500,60,OLD)+bank(5560,40,NEW)
    sets=[{r["family"] for r in z} for z in (tr,val,cal,replay,fresh)]
    assert all(not(a&bb) for i,a in enumerate(sets) for bb in sets[i+1:])
    m,bounds,training=train(tr);old,oldbounds,oldtraining=g.train(f.bank(4000,120,g.OLD))
    static,staticbounds,statictraining=g.train(tr)
    policies={};alphas={};tuning=Counter();start=time.perf_counter()
    for cap in CAPS:
        trials=[]
        for threshold in ((.05,) if cap==8 else (0.,.03,.06,.12)):
            for contradiction in ((.1,) if cap==8 else (.05,.2)):
                o,w=evaluate(val,m,bounds,cap,(threshold,contradiction));tuning.update(w["work"])
                trials.append((b.mae(val,preds(o,"flat"))+.0005*w["work"]["grid_fits"]/len(val),threshold,contradiction))
        _,t,co=min(trials);policies[cap]=(t,co)
        o,w=evaluate(val,m,bounds,cap,(t,co));tuning.update(w["work"])
        alphas[cap]=min((b.mae(val,mixed(o,a)),a) for a in (0.,.25,.5,1.))[1]
    tune_sec=time.perf_counter()-start
    def arms(rows,audit=False):
        p={};u={};works={};diags={}
        p["r6c"],w,sec=f.base_eval(rows,lambda x:d.baseline(x,"r6c_flat"));u["r6c"]=[0.]*len(rows);works["r6c"]={"work":w,"seconds":sec}
        o,w=g.evaluate(rows,old,oldbounds,44,.0005,0.);p["r6g44"]=preds(o,"flat");u["r6g44"]=preds(o,"u");works["r6g44"]=w
        for cap in CAPS:
            tag=str(cap);o,w=evaluate(rows,m,bounds,cap,policies[cap],shadow=audit);diags[tag]=w
            for key in ("flat","hard"):
                name=tag+"_dynamic_"+key;p[name]=preds(o,key);u[name]=preds(o,"u");works[name]=w
            name=tag+"_dynamic_pyramid";p[name]=mixed(o,alphas[cap]);u[name]=preds(o,"u");works[name]=w
            # Matched depth is an offline control, not a deployable budget policy.
            lengths=[len(z["route"]) for z in o]
            for control in ("global","local","random","static"):
                forced=[];extra=Counter();t0=time.perf_counter()
                for r,n in zip(rows,lengths):
                    if control=="global":first=4
                    elif control=="local":first=5
                    elif control=="random":first=4+int(hashlib.sha256(str(r["cutoff"]).encode()).hexdigest(),16)%2
                    else:
                        z=g.Case(c.public(r))
                        a=dot(z.features,static[1]);bb=dot(z.features,static[2]);first=4 if a<=bb else 5
                        extra.update(z.work)
                    forced.append((first,9-first)[:n])
                extra_sec=time.perf_counter()-t0
                q,ww=evaluate(rows,m,bounds,cap,policies[cap],forced=forced)
                name=tag+"_matched_"+control;p[name]=preds(q,"flat");u[name]=preds(q,"u")
                works[name]=dict(ww,offline_schedule_work=dict(extra),offline_schedule_seconds=extra_sec)
        return p,u,works,diags
    p,u,_,_=arms(cal);q={k:f.calib(cal,p[k],u[k]) for k in p}
    results={}
    for label,rows in (("replay",replay),("fresh",fresh)):
        p,u,w,a=arms(rows,True);s={k:dict(score(rows,p[k],u[k],q[k]),**w[k]) for k in p}
        pairs={}
        for cap in CAPS:
            tag=str(cap);name=tag+"_dynamic_flat"
            pairs[tag]={ref:b.ci(rows,p[ref],p[name]) for ref in ("r6c","r6g44",tag+"_matched_global",tag+"_matched_local",tag+"_matched_random",tag+"_matched_static")}
            pairs[tag]["pyramid_minus_flat"]=b.ci(rows,p[name],p[tag+"_dynamic_pyramid"])
        results[label]={"scores":s,"paired":pairs,"audit":a}
    x=c.public(fresh[0]);fn=lambda x:live(x,m,bounds,80,policies[80])[0];orig=fn(x);valid=b.admit(x["rows"],x["cutoff"]);assert valid
    z=copy.deepcopy(x);z["rows"].reverse();checks={"order":fn(z)==orig}
    for name,r in (("duplicate",dict(valid[0])),("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False})):
        z=copy.deepcopy(x);z["rows"].append(r);checks[name]=fn(z)==orig
    z=copy.deepcopy(x);z["rows"].append(dict(valid[0],value=999));checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(z["rows"],x["cutoff"]))
    checks["hidden"]=fn(dict(x,gold=999,kind="fake",family=-1))==orig
    out,z=live(x,m,bounds,80,policies[80]);before=copy.deepcopy(out);g.audit(z,out,fresh[0]["gold"],80);checks["shadow_isolated"]=out==before
    checks["caps"]=all(v["work"]["grid_fits"]<=600*cap for r in results.values() for cap in CAPS for k,v in r["scores"].items() if k.startswith(str(cap)+"_"))
    checks["matched_depth"]=all(r["scores"][str(cap)+"_dynamic_flat"]["depth"]==r["scores"][str(cap)+"_matched_"+ctl]["depth"] for r in results.values() for cap in CAPS for ctl in ("global","local","random","static"))
    s=results["replay"]["scores"];checks["r6g_exact_replay"]=abs(s["r6c"]["mae"]-.5165581514745635)<1e-9 and abs(s["r6g44"]["mae"]-.5299558577224532)<1e-9
    prior=b.main();checks["r6_r6b_regression"]=all(prior["checks"].values()) and abs(prior["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    s=results["fresh"]["scores"];o=s["80_dynamic_flat"];base=s["r6c"]
    gates={"noninferiority":results["fresh"]["paired"]["80"]["r6c"]["percentile95"][1]<=.02,"cost":o["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],"novel":o["groups"]["novel"]<=base["groups"]["novel"]+.02,"coverage":o["coverage90"]>=.85}
    return {"id":"TACHYON_R6H_CONDITIONAL_REGRET","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD","counts":[len(tr),len(val),len(cal),len(replay),len(fresh)],"primary":"80_dynamic_flat","bounds":bounds,"policies":policies,"alphas":alphas,"training":training,"old_training":oldtraining,"static_training":statictraining,"tuning_work":dict(tuning),"tuning_seconds":tune_sec,"checks":checks,"gates":gates,"results":results,"limits":["Same-author synthetic, no independent authority for HOT or future forecasts. Replayed data disclosed.","Matched controls borrow realized depth offline; static schedule computes extra cheap work recorded separately, not in branch cost. No claim of end-to-end speed for controls.","Only two adaptive branches. Dynamic mode may change after first branch; cap cannot be exceeded. Audit conditional counterfactual not exact oracle.","Pyramid alpha selected only on validation; no production or full canonical 5D."]}
if __name__=="__main__":print(json.dumps(main(),indent=2,sort_keys=True))
