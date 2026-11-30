"""R6J: AURA route student over unchanged R6C experts; structured synthetic only."""
import copy,hashlib,json,math,random,statistics as st,sys,time
from pathlib import Path
from collections import Counter
from tools import tachyon_r6h_conditional_regret as h
from tools import tachyon_r6f_pareto_spear as f
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b
sys.path.insert(0,str(Path("aura/tools").resolve()))
import aura_prospective_oracle_r3 as a
OLD=h.OLD+h.NEW
NEW=("sawtooth","amplitude_drift")
def novel(fid,kind):
    rng=random.Random(2026113010+fid*1009)
    p=rng.uniform(9,26);nom=p*rng.uniform(.7,1.3);phase=rng.uniform(-math.pi,math.pi)
    amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4)
    def v(t):
        u=2*math.pi*t/p+phase
        q=2*((u/(2*math.pi))%1)-1 if kind=="sawtooth" else (.35+1.1/(1+math.exp(-(t-40)/8)))*math.sin(u)+.15*math.sin(2*u)
        return bias+amp*q
    out=[]
    for j in range(6):
        cutoff=rng.uniform(25,70);target=cutoff+rng.uniform(1,8);rows=[]
        for i in range(36):
            t=cutoff-rng.uniform(0,3*nom)
            r={"root":f"{fid}:{j}:{i}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows)
        out.append({"family":fid,"kind":kind,"cutoff":cutoff,"target":target,"period":nom,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out
def stress(r,i):
    z=copy.deepcopy(r);rng=random.Random(2026113020+i);z["period"]*=rng.choice((.65,1.35))
    z["rows"]=[dict(v,receipt=v["receipt"]+rng.uniform(0,5)) for v in z["rows"] if rng.random()>.18]
    return z
class Case:
    def __init__(self,x):
        self.x=c.public(x);self.rows=b.admit(self.x["rows"],self.x["cutoff"])
        k=min(4,max(0,len(self.rows)-5));self.past=self.rows[:-k] if k else self.rows;self.hold=self.rows[-k:] if k else []
        self.truth=[r["value"] for r in self.hold];self.cache={};self.work=Counter()
        for i in (0,2):self.get(i)
    def get(self,i):
        if i not in self.cache:
            local=i in (2,5);mode="trend" if i in (0,2) else "adaptive"
            self.cache[i]=c.leaf(self.rows,self.past,self.hold,self.x["period"],self.x["target"],mode,local)
            self.work["leaves"]+=1
            for r in (self.past,self.rows):
                n=len(r[-max(4,(len(r)+1)//2):]) if local else len(r)
                self.work["fit_calls"]+=1
                if n>=3:self.work["grid_fits"]+=1 if mode=="trend" else 18
        return self.cache[i]
    def merge(self,route):
        # Original R6C ordering: global trend/adaptive then local trend/adaptive.
        ids=[i for i in (0,4,2,5) if i in (0,2) or i in route]
        return c.combine([self.get(i) for i in ids],self.truth)[1]
    def err(self,i):
        z=self.get(i)
        return st.mean(abs(p-y) for p,y in zip(z[0],self.truth)) if self.truth else 1.
    def features(self):
        x=self.x;p=x["period"];rr=self.rows;v=[r["value"] for r in rr];gs=[(q["t"]-r["t"])/p for r,q in zip(rr,rr[1:])]
        d=[q-r for r,q in zip(v,v[1:])]
        recent=v[-max(1,len(v)//2):]
        return [len(rr)/36,len(self.hold)/4,(x["target"]-x["cutoff"])/p,p/20,
            (rr[-1]["t"]-rr[0]["t"])/p if len(rr)>1 else 0,
            (x["cutoff"]-rr[-1]["t"])/p if rr else 0,
            st.mean(gs) if gs else 0,max(gs,default=0),st.mean(v) if v else 0,st.pstdev(v) if v else 0,
            st.mean(recent) if recent else 0,st.pstdev(recent) if recent else 0,
            st.mean(d) if d else 0,st.mean(abs(z) for z in d) if d else 0,
            self.get(0)[1],self.get(2)[1],self.get(0)[1]-self.get(2)[1],self.err(0),self.err(2)]
    def uncertainty(self,route):
        ids=(0,2)+route
        return max(st.mean(self.err(i) for i in ids),st.pstdev([self.get(i)[1] for i in ids]))
def resolved(rows):
    start=time.perf_counter();X=[];Y=[];W=Counter()
    for r in rows:
        z=Case(c.public(r));X.append(z.features());Y.append([abs(r["gold"]-z.merge(route)) for route in a.ROUTES]);W.update(z.work)
    return X,Y,{"work":dict(W),"seconds":time.perf_counter()-start}
def route_live(x,model,cap,penalty,forced=None):
    z=Case(x);route,_=a.select(model,z.features(),cap,penalty) if forced is None else (forced,None)
    p=z.merge(route);u=z.uncertainty(route)
    assert z.work["grid_fits"]<=cap and set(z.cache)==set((0,2)+route)
    return p,u,route,dict(z.work),z
def quant(xs,q):
    return sorted(xs)[min(len(xs)-1,math.ceil(q*len(xs))-1)]
def main():
    tr=h.bank(7000,160,OLD);val=h.bank(7200,48,OLD);cal=h.bank(7300,48,OLD)
    replay=h.bank(6000,100,OLD)
    fresh=h.bank(7500,60,OLD)+[r for i in range(40) for r in novel(7560+i,NEW[i%2])]
    banks=(tr,val,cal,replay,fresh);ids=[{r["family"] for r in bank} for bank in banks]
    assert all(not (x&y) for i,x in enumerate(ids) for y in ids[i+1:])
    X,Y,trainwork=resolved(tr);VX,VY,valwork=resolved(val)
    policies={};trials={};start=time.perf_counter()
    for cap in (40,76):
        opts=[]
        for lam in (1.,10.,100.):
            m=a.fit(X,Y,lam)
            for pen in (0.,.00025,.0005,.001,.002):
                ind=[a.ROUTES.index(a.select(m,x,cap,pen)[0]) for x in VX]
                loss=st.mean(y[i] for y,i in zip(VY,ind));cost=st.mean(a.COST[i] for i in ind)
                opts.append({"lambda":lam,"penalty":pen,"mae":loss,"nominal_grid_per_case":cost,"objective":loss+.0005*cost})
        best=min(opts,key=lambda z:z["objective"]);policies[cap]=(a.fit(X,Y,best["lambda"]),best["penalty"]);trials[cap]=opts
    tune_seconds=time.perf_counter()-start
    frozen=hashlib.sha256(json.dumps(policies,sort_keys=True,allow_nan=False).encode()).hexdigest()
    old,bo,oldwork=h.train(h.bank(5000,140,h.OLD))
    def evaluate(rows,shadow=False):
        preds={};unc={};stats={};audit={}
        routes={}
        controls={"r6c":(76,(4,5)),"cheap":(4,()),"global":(40,(4,)),"local":(40,(5,)),"hash":(40,None),"aura40":(40,None),"aura76":(76,None),"r6h":(80,None)}
        for name,(cap,forced) in controls.items():
            p=[];u=[];rs=[];w=Counter();times=[];extra=Counter();oracle=[];regret=[];auditsec=0.
            for r in rows:
                x=c.public(r);t=time.perf_counter()
                if name=="r6h":
                    o,z=h.live(x,old,bo,80,(.03,.05));y,uu,route,work=o["flat"],o["u"],o["route"],o["work"]
                else:
                    force=forced
                    if name=="hash":force=(4+int(hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest(),16)%2,)
                    m,pen=policies[40 if cap<=40 else 76]
                    y,uu,route,work,z=route_live(x,m,cap,pen,force)
                times.append(time.perf_counter()-t);p.append(y);u.append(uu);rs.append(route);w.update(work)
                if shadow and name.startswith("aura"):
                    t=time.perf_counter();before=Counter(z.work)
                    best=min(abs(r["gold"]-z.merge(q)) for q,cost in zip(a.ROUTES,a.COST) if cost<=cap)
                    extra.update(z.work-before);oracle.append(best);regret.append(abs(r["gold"]-y)-best);auditsec+=time.perf_counter()-t
            preds[name]=p;unc[name]=u;routes[name]=rs
            stats[name]={"work":dict(w),"seconds":sum(times),"latency_s":{"p50":quant(times,.5),"p95":quant(times,.95),"p99":quant(times,.99)},"routes":dict(Counter(str(r) for r in rs))}
            if oracle:audit[name]={"oracle_mae":st.mean(oracle),"selection_regret":st.mean(regret),"extra_work":dict(extra),"seconds":auditsec}
        if shadow:
            for name in ("aura40","aura76"):
                cap=int(name[4:]);m,pen=policies[cap]
                for ctl in ("global","local","hash"):
                    tag=name+"_matched_"+ctl;p=[];u=[];w=Counter();times=[]
                    for r,route in zip(rows,routes[name]):
                        x=c.public(r);t=time.perf_counter();i=4 if ctl=="global" else 5 if ctl=="local" else 4+int(hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest(),16)%2
                        y,uu,_,work,_=route_live(x,m,cap,pen,(i,9-i)[:len(route)])
                        times.append(time.perf_counter()-t);p.append(y);u.append(uu);w.update(work)
                    preds[tag]=p;unc[tag]=u;stats[tag]={"work":dict(w),"seconds":sum(times),"offline_matched_depth":True}
        return preds,unc,stats,audit
    # Calibrate matched controls on their own predictions using same matched schedule.
    cp,cu,cw,ca=evaluate(cal,True);q={k:f.calib(cal,cp[k],cu[k]) for k in cp}
    result={}
    for label,rows in (("replay",replay),("fresh",fresh),("stress",[stress(r,i) for i,r in enumerate(fresh)])):
        p,u,w,audit=evaluate(rows,True);scores={}
        for k,v in p.items():
            score=f.score(rows,v,u[k],q[k]);errs=[abs(r["gold"]-y) for r,y in zip(rows,v)]
            score["groups"]={n:st.mean(z) for n,kinds in (("existing",OLD),("novel",NEW)) if (z:=[v for r,v in zip(rows,errs) if r["kind"] in kinds])}
            scores[k]=dict(score,**w[k])
        result[label]={"scores":scores,"paired":{k:{ref:b.ci(rows,p[ref],p[k]) for ref in ("r6c","r6h",k+"_matched_global",k+"_matched_local",k+"_matched_hash")} for k in ("aura40","aura76")},"audit":audit}
    x=c.public(fresh[0]);m,pen=policies[76]
    def fn(x):return route_live(x,m,76,pen)[:4]
    orig=fn(x);z=copy.deepcopy(x);z["rows"].reverse();checks={"order":fn(z)==orig,"hidden":fn(dict(x,gold=999,family=-1,kind="forged"))==orig}
    for name,r in (("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False}),("duplicate",dict(b.admit(x["rows"],x["cutoff"])[0]))):
        z=copy.deepcopy(x);z["rows"].append(r);checks[name]=fn(z)==orig
    checks["exact_r6c"]=all(abs(route_live(c.public(r),m,76,pen,(4,5))[0]-c.candidates(c.public(r))[0]["flat"])<1e-10 for r in fresh[:30])
    checks["r6i_replay"]=abs(result["replay"]["scores"]["r6c"]["mae"]-.4917543165149248)<1e-9 and abs(result["replay"]["scores"]["r6h"]["mae"]-.5346621039544674)<1e-9
    checks["frozen_model"]=frozen==hashlib.sha256(json.dumps(policies,sort_keys=True,allow_nan=False).encode()).hexdigest()
    checks["caps"]=all(v["scores"][k]["work"]["grid_fits"]<=600*int(k[4:6]) for v in result.values() for k in ("aura40","aura76"))
    assert all(checks.values()),checks
    s=result["fresh"]["scores"];o=s["aura76"];base=s["r6c"]
    gates={"noninferiority":result["fresh"]["paired"]["aura76"]["r6c"]["percentile95"][1]<=.02,"cost":o["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],"novel":o["groups"]["novel"]<=base["groups"]["novel"]+.02,"coverage":o["coverage90"]>=.85}
    return {"id":"TACHYON_R6J_AURA_R3","status":"STRUCTURED_ONLY__SNAP_HOLD__PRODUCTION_HOLD","counts":[len(x) for x in banks],"checks":checks,"gates":gates,"model_hash":frozen,"policies":policies,"validation_trials":trials,"training":trainwork,"validation_exhaustive":valwork,"tuning_seconds":tune_seconds,"r6h_training":oldwork,"results":result,"limits":["Synthetic same-author structured targets only; no external admission. Legacy hold4 weights do not establish strict historical receipt replay.","Validation nominal cost is an upper proxy; measured grid fits used for exam. Calibration shadow work not separately reported in final receipt. Offline matched controls borrow realized depth. No production changes."]}
if __name__=="__main__":print(json.dumps(main(),sort_keys=True,allow_nan=False))
