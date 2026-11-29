"""R6J: distill finite retrospective oracle regret; prospective held-out exam."""
import math,random,statistics as st,time,json,copy,hashlib
from collections import Counter
from tools import tachyon_r6i_aifc_challenge as i
from tools import tachyon_r6h_conditional_regret as h
from tools import tachyon_r6g_juxtapose_spear as g
from tools import tachyon_r6f_pareto_spear as f
from tools import tachyon_r6e_adaptive_spear as e
from tools import tachyon_r6d_osiris_directed as d
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b
OLD=h.OLD+h.NEW
NEW=("burst_envelope","coupled_beating")
ROUTES=((),(4,),(5,),(4,5))
PROFILES=("legacy","strict")
def family(fid,kind):
    rng=random.Random(2026113010+fid*1009)
    p=rng.uniform(9,26);nominal=p*rng.uniform(.7,1.3);phase=rng.uniform(-math.pi,math.pi)
    amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);center=rng.uniform(16,48)
    def v(t):
        u=2*math.pi*t/p+phase
        if kind=="burst_envelope":q=(.25+.95*math.exp(-((t-center)/8)**2))*math.sin(u)+.2*math.sin(2*u)
        else:q=.55*math.sin(u+.5*math.sin(.17*u))+.45*math.cos(1.19*u+phase)
        return bias+amp*q
    out=[]
    for j in range(6):
        cutoff=rng.uniform(25,70);target=cutoff+rng.uniform(1,8);rows=[]
        for z in range(36):
            t=cutoff-rng.uniform(0,3*nominal)
            r={"root":f"{fid}:{j}:{z}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows)
        out.append({"family":fid,"kind":kind,"cutoff":cutoff,"target":target,"period":nominal,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out
class Case:
    def __init__(self,x,profile):
        self.x=c.public(x);rows=b.admit(self.x["rows"],self.x["cutoff"])
        n=min(4,max(0,len(rows)-5));pre=rows[:-n] if n else rows;hold=rows[-n:] if n else []
        past=[r for r in pre if r["receipt"]<=pre[-1]["t"]] if profile=="strict" and pre else pre
        self.parts=rows,past,hold,n,n;self.truth=[r["value"] for r in hold]
        self.cache={};self.costs={}
        for j in range(4):self.get(j)
        cheap=[self.cache[j] for j in range(4)];base=self.merge(())
        p=self.x["period"];t=self.x["target"]
        gaps=[(v["t"]-u["t"])/p for u,v in zip(rows,rows[1:])]
        vals=[r["value"] for r in rows];err=[e.err(v,self.truth,slice(None)) for v in cheap]
        self.features=[1.,len(rows)/36,len(past)/36,len(hold)/4,(t-self.x["cutoff"])/p,
            (t-rows[-1]["t"])/p if rows else 0.,st.mean(gaps) if gaps else 0.,max(gaps,default=0.),
            st.pstdev(vals) if vals else 0.,st.mean(vals) if vals else 0.,
            *[v[1] for v in cheap],*err,base[1],e.err(base,self.truth,slice(None)),
            st.pstdev([v[1] for v in cheap]),abs(cheap[0][1]-cheap[2][1]),abs(cheap[1][1]-cheap[3][1])]
    def get(self,j):
        if j not in self.cache:
            w=Counter();self.cache[j]=e.leaf(self.x,self.parts,j,w);self.costs[j]=w
        return self.cache[j]
    def merge(self,r):
        return c.combine([self.get(j) for j in (*range(4),*r)],self.truth)
    def work(self,r):
        w=Counter()
        for j in (*range(4),*r):w.update(self.costs[j])
        return dict(w)
    def unc(self,r):
        return max(e.err(self.merge(r),self.truth,slice(None)),st.pstdev([self.get(j)[1] for j in (*range(4),*r)]))
def feat(x,quadratic):return h.expand(x) if quadratic else x
def cached(rows,profile):
    start=time.perf_counter();data=[];work=Counter()
    for r in rows:
        z=Case(r,profile);p=[z.merge(route)[1] for route in ROUTES]
        loss=[abs(r["gold"]-v) for v in p];cost=[z.work(route)["grid_fits"] for route in ROUTES]
        data.append((z.features,loss,cost));work.update(z.work((4,5)))
    return data,{"work":dict(work),"seconds":time.perf_counter()-start}
def train(data,quadratic):
    X=[feat(x,quadratic) for x,_,_ in data]
    return [b.ridge(X,[loss[j]-min(loss) for _,loss,_ in data],20.) for j in range(4)]
def choose(x,weights,quadratic,penalty):
    xx=feat(x,quadratic)
    return min(range(4),key=lambda j:(h.dot(xx,weights[j])+penalty*36*len(ROUTES[j]),len(ROUTES[j]),j))
def live(x,weights,profile,quadratic,penalty,forced=None):
    z=Case(x,profile);r=ROUTES[choose(z.features,weights,quadratic,penalty)] if forced is None else forced
    out=z.merge(r)[1];u=z.unc(r);w=z.work(r)
    assert w["grid_fits"]<=80 and set(z.cache)==set(range(4))|set(r)
    return out,u,w,r,z
def score(rows,p,u,q):
    s=f.score(rows,p,u,q);errs=[abs(r["gold"]-v) for r,v in zip(rows,p)]
    s["groups"]={k:st.mean(v) for k,ks in (("existing",OLD),("novel",NEW)) if (v:=[x for r,x in zip(rows,errs) if r["kind"] in ks])}
    return s
def run(rows,fn):
    p=[];u=[];w=Counter();route=[];lat=[];start=time.perf_counter()
    for r in rows:
        now=time.perf_counter();v,a,ww,rr=fn(c.public(r));lat.append(time.perf_counter()-now)
        p.append(v);u.append(a);w.update(ww);route.append(rr)
    return p,u,route,{"work":dict(w),"seconds":time.perf_counter()-start,"latency_s":{"p50":f.quant(lat,.5),"p95":f.quant(lat,.95),"p99":f.quant(lat,.99)},"depth":dict(Counter(str(len(r)) for r in route))}
def main():
    tr=h.bank(7000,180,OLD);val=h.bank(7300,60,OLD);cal=h.bank(7400,60,OLD)
    replay=h.bank(6000,100,OLD);fresh=h.bank(7500,60,OLD)+[r for j in range(40) for r in family(7560+j,NEW[j%2])]
    sets=[{r["family"] for r in z} for z in (tr,val,cal,replay,fresh)]
    assert all(not(a&bb) for i,a in enumerate(sets) for bb in sets[i+1:])
    candidates=[];traincost={};tuning=[];start=time.perf_counter()
    for profile in PROFILES:
        a,aw=cached(tr,profile);v,vw=cached(val,profile)
        traincost[profile]={"train_oracle":aw,"validation_oracle":vw}
        for quad in (False,True):
            t=time.perf_counter();weights=train(a,quad);fit_seconds=time.perf_counter()-t
            for penalty in (0.,.00025,.0005,.001,.002,.004,.008):
                picks=[choose(x,weights,quad,penalty) for x,_,_ in v]
                loss=st.mean(row[1][j] for row,j in zip(v,picks));cost=st.mean(row[2][j] for row,j in zip(v,picks))
                row={"profile":profile,"quadratic":quad,"penalty":penalty,"mae":loss,"grid_per_case":cost,"objective":loss+.0005*cost,"fit_seconds":fit_seconds}
                tuning.append(row)
                if cost<=60.8:candidates.append((row,weights))
    policy,weights=min(candidates,key=lambda z:z[0]["objective"]);tune_seconds=time.perf_counter()-start
    profile=policy["profile"];quad=policy["quadratic"];penalty=policy["penalty"]
    hm,hb,ht=h.train(h.bank(5000,140,h.OLD))
    def primary(x):return live(x,weights,profile,quad,penalty)[:4]
    def r6c(x):
        v,w,_=d.baseline(x,"r6c_flat");return v,0.,w,(4,5)
    def r6h(x):
        o,_=h.live(x,hm,hb,80,(.03,.05));return o["flat"],o["u"],o["work"],o["route"]
    def arms(rows):
        ps={};us={};ws={}
        p,u,r,w=run(rows,primary);ps["r6j"]=p;us["r6j"]=u;ws["r6j"]=w
        for name,fn in (("r6c",r6c),("r6h",r6h)):
            p,u,_,w=run(rows,fn);ps[name]=p;us[name]=u;ws[name]=w
        for name,fn in (("fixed_global",lambda x,n:(4,5)[:n]),("fixed_local",lambda x,n:(5,4)[:n]),("random",lambda x,n:((4,5) if int(hashlib.sha256(str(x["cutoff"]).encode()).hexdigest(),16)%2==0 else (5,4))[:n])):
            idx=iter(range(len(rows)))
            def ctrl(x):
                k=next(idx);return live(x,weights,profile,quad,penalty,fn(x,len(r[k])))[:4]
            p,u,_,w=run(rows,ctrl);ps[name]=p;us[name]=u;ws[name]=w
        return ps,us,ws,r
    p,u,_,_=arms(cal);qs={k:f.calib(cal,p[k],u[k]) for k in p}
    results={}
    for name,rows in (("replay",replay),("fresh",fresh),("stress",[i.stress(r,j) for j,r in enumerate(fresh)])):
        p,u,w,r=arms(rows);scores={k:dict(score(rows,p[k],u[k],qs[k]),**w[k]) for k in p}
        # All live outputs frozen before retrospective diagnostic gold.
        ow=Counter();extra=Counter();oracle=[];reg=[];t=time.perf_counter()
        for row,y,route in zip(rows,p["r6j"],r):
            z=Case(c.public(row),profile);base=z.merge(route)[1];assert abs(base-y)<1e-12
            bw=Counter(z.work(route));loss=[abs(row["gold"]-z.merge(s)[1]) for s in ROUTES]
            ow.update(z.work((4,5)));extra.update(Counter(z.work((4,5)))-bw)
            oracle.append(min(loss));reg.append(abs(row["gold"]-y)-min(loss))
        results[name]={"scores":scores,"paired":{k:b.ci(rows,p[k],p["r6j"]) for k in p if k!="r6j"},"oracle_mae":st.mean(oracle),"regret_mae":st.mean(reg),"oracle_recompute_work":dict(ow),"oracle_incremental_work":dict(extra),"oracle_seconds":time.perf_counter()-t}
    x=c.public(fresh[0]);orig=primary(x);valid=b.admit(x["rows"],x["cutoff"]);assert valid
    z=copy.deepcopy(x);z["rows"].reverse();checks={"order":primary(z)==orig}
    for name,r in (("duplicate",dict(valid[0])),("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False})):
        z=copy.deepcopy(x);z["rows"].append(r);checks[name]=primary(z)==orig
    z=copy.deepcopy(x);z["rows"].append(dict(valid[0],value=999));checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(z["rows"],x["cutoff"]))
    checks["hidden"]=primary(dict(x,gold=999,kind="fake",family=-1))==orig
    out=live(x,weights,profile,quad,penalty);before=copy.deepcopy(out[:4]);out[4].merge((4,5));checks["oracle_isolated"]=out[:4]==before
    checks["caps"]=all(s["work"]["grid_fits"]<=600*80 for z in results.values() for k,s in z["scores"].items() if k!="r6c")
    checks["matched_depth"]=all(z["scores"]["r6j"]["depth"]==z["scores"][k]["depth"] for z in results.values() for k in ("fixed_global","fixed_local","random"))
    s=results["replay"]["scores"];checks["r6i_exact_replay"]=abs(s["r6c"]["mae"]-.4917543165149248)<1e-9 and abs(s["r6h"]["mae"]-.5346621039544674)<1e-9
    prior=b.main();checks["r6_r6b_regression"]=all(prior["checks"].values()) and abs(prior["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    s=results["fresh"]["scores"];o=s["r6j"];base=s["r6c"]
    gates={"noninferiority":results["fresh"]["paired"]["r6c"]["percentile95"][1]<=.02,"cost":o["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],"novel":o["groups"]["novel"]<=base["groups"]["novel"]+.02,"coverage":o["coverage90"]>=.85}
    return {"id":"TACHYON_R6J_ORACLE_DISTILLATION","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD","counts":[len(tr),len(val),len(cal),len(replay),len(fresh)],"policy":policy,"router_weights":weights,"training":traincost,"r6h_training":ht,"tuning":tuning,"tuning_seconds_including_training":tune_seconds,"checks":checks,"gates":gates,"results":results,"limits":["Only retrospective teacher on training and audit. Validation caches all routes, costs are simulated candidate policy costs; actual training/tuning search separately accounted.","Legacy inner historical replay is not strict receipt-at-historical-cutoff; all live target predictions strictly admitted by final cutoff. Report selected profile.","Matched controls use realized depth offline, not deployable. Single runner timings, no physical speed claims; same-author synthetic."]}
if __name__=="__main__":print(json.dumps(main(),indent=2,sort_keys=True))
