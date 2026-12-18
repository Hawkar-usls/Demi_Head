"""R6N: checkpoint-preserving switch utility, structured-only."""
import copy,hashlib,json,math,random,statistics as st,time
from pathlib import Path
from collections import Counter,defaultdict
from tools import tachyon_r6m_aura_staged as m
from tools import tachyon_r6l_aura_architecture as l
from tools import tachyon_r6k_aura_robust as k
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b
from tools import tachyon_r6f_pareto_spear as f
import aura_architectural_homeostasis_r6a as a
import aura_architecture_router_r5 as ar

OUT=Path("out/tachyon/r6n");OUT.mkdir(parents=True,exist_ok=True)
PIN="04d2042893eb146aeed6cd0427b08d0a12b59623a5beb2b6c6d923ca6b63a4ae"
NEW=("harmonic_cancellation","smooth_frequency_modulation")
def mean(x):return st.mean(x)
def save(name,x):
    raw=(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    (OUT/name).write_bytes(raw);return hashlib.sha256(raw).hexdigest()
def novel(fid,kind):
    rng=random.Random(2026113014+fid*1009);p=rng.uniform(9,26);nom=p*rng.uniform(.7,1.3)
    phase=rng.uniform(-math.pi,math.pi);amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);center=rng.uniform(20,50)
    def v(t):
        u=2*math.pi*t/p+phase
        q=.7*math.sin(u)+.65*math.sin(1.08*u+math.pi) if kind==NEW[0] else .8*math.sin(u+1.4*math.sin(.17*u))+.2*math.cos(2*u)
        return bias+amp*q
    out=[]
    for j in range(6):
        cut=rng.uniform(25,70);target=cut+rng.uniform(1,8);rows=[]
        for i in range(36):
            t=cut-rng.uniform(0,3*nom)
            r={"root":f"{fid}:{j}:{i}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows);out.append({"family":fid,"kind":kind,"cutoff":cut,"target":target,"period":nom,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out
def proposals(x,parent,r5,r6):
    pre,n=l.preflight(x)
    p=r5["policy"];checkpoint=ar.select(r5["model"],pre,p["penalty"],p["bias"])
    z=m.stage(x,parent)
    p=r6["staged"];proposal=m.a.select(p["model"],z[1],p["policy"]["penalty"],p["policy"]["bias"])
    return z,a.features(z[1],checkpoint,proposal),checkpoint,proposal,n
def cache(banks,parent,r5,r6):
    out={};w=Counter();start=time.perf_counter()
    for name,rows in banks.items():
        data=[]
        for r in rows:
            x=c.public(r);z,feat,cp,pr,n=proposals(x,parent,r5,r6)
            first=m.finish(x,parent,z,cp);w.update(first["work"])
            if cp!=pr:
                second=m.finish(x,parent,m.stage(x,parent),pr);w.update(second["work"])
            else:second=first
            base=k.live(x,4,forced=(4,5));w.update(base["work"])
            y=r["gold"]
            data.append({"x":feat,"cp":cp,"pr":pr,"n":n,"loss":[abs(y-v["pred"]) for v in (first,second)],"cost":[v["work"]["grid_fits"] for v in (first,second)],"base_loss":abs(y-base["pred"]),"base_cost":base["work"]["grid_fits"]})
        out[name]=data
    return out,{"seconds":time.perf_counter()-start,"work":dict(w)}
def metrics(val,fn):
    scores={}
    for name,rows in val.items():
        ix=[int(fn(r)) for r in rows]
        cost=mean([r["cost"][i] for r,i in zip(rows,ix)])
        scores[name]={"delta":mean([r["loss"][i]-r["base_loss"] for r,i in zip(rows,ix)]),"grid":cost,"ratio":cost/mean([r["base_cost"] for r in rows]),"switches":sum(i and r["cp"]!=r["pr"] for r,i in zip(rows,ix))}
    ratio=max(v["ratio"] for v in scores.values())
    return {"scores":scores,"ratio":ratio,"feasible":ratio<=.8,"objective":max(v["delta"] for v in scores.values())+.0005*mean([v["grid"] for v in scores.values()])}
def best(choices):
    ok=[v for v in choices if v[0]["feasible"]]
    return min(ok,key=lambda v:v[0]["objective"]) if ok else min(choices,key=lambda v:(v[0]["ratio"],v[0]["objective"]))
def tune(train,val):
    tr=[r for bank in train.values() for r in bank if r["cp"]!=r["pr"]]
    assert tr
    x=[r["x"] for r in tr];y=[[r["loss"][1]-r["loss"][0],r["cost"][1]-r["cost"][0]] for r in tr]
    choices=[];start=time.perf_counter()
    for lam in (10,100):
        model=a.fit(x,y,lam)
        for pen in (0.,.0005,.001,.002):
            for margin in (0.,.01,.025,.05):
                score=metrics(val,lambda r:r["cp"]!=r["pr"] and a.decide(model,r["x"],r["cp"],r["pr"],pen,margin)[0]==r["pr"])
                choices.append((dict(score,lam=lam,penalty=pen,margin=margin),model))
    policy,model=best(choices)
    simple=[]
    for t in range(-1,38):
        for direction in ("low","high"):
            score=metrics(val,lambda r:r["cp"]!=r["pr"] and (r["n"]<=t if direction=="low" else r["n"]>t))
            simple.append((dict(score,threshold=t,direction=direction),None))
    density,_=best(simple)
    return {"model":model,"policy":policy,"density":density},{"seconds":time.perf_counter()-start,"disagreement_training":len(tr),"trials":[v[0] for v in choices],"density_trials":[v[0] for v in simple]}
ARMS=("r6c","four","six","r5","r6","density","homeostasis")
def live(x,parent,r5,r6,p,arm):
    x=c.public(x)
    if arm in ("r6c","four","six"):return l.live(x,parent,r5,arm)
    if arm=="r5":return l.live(x,parent,r5,"meta")
    if arm=="r6":return m.live(x,parent,r5,r6,"staged")
    z,feat,cp,pr,n=proposals(x,parent,r5,r6)
    if arm=="density":
        d=p["density"];switch=cp!=pr and (n<=d["threshold"] if d["direction"]=="low" else n>d["threshold"])
        arch=pr if switch else cp
        info={"reason":"AGREEMENT" if cp==pr else "SWITCH" if switch else "KEEP_CHECKPOINT","utility":None}
    else:
        q=p["policy"];arch,info=a.decide(p["model"],feat,cp,pr,q["penalty"],q["margin"])
    o=m.finish(x,parent,z,arch)
    return dict(o,checkpoint=cp,proposal=pr,decision=info)
def evaluate(rows,parent,r5,r6,p):
    out={};work={}
    for arm in ARMS:
        start=time.perf_counter();o=[live(c.public(r),parent,r5,r6,p,arm) for r in rows]
        sec=time.perf_counter()-start;w=Counter()
        for z in o:w.update(z["work"])
        out[arm]=o;work[arm]={"seconds":sec,"work":dict(w),"architectures":dict(Counter(str(z["arch"]) for z in o))}
    return out,work
def calibrate(banks,parent,r5,r6,p):
    err=defaultdict(list);groups=defaultdict(lambda:defaultdict(list));work={}
    for name,rows in banks.items():
        o,w=evaluate(rows,parent,r5,r6,p);work[name]=w
        for arm,v in o.items():
            for r,z in zip(rows,v):
                e=abs(r["gold"]-z["pred"]);err[arm].append(e);groups[arm][z["group"]].append(e)
    q={}
    for arm in ARMS:
        pooled=f.quant(err[arm],.9)
        q[arm]={"pooled":pooled,"groups":{g:{"n":len(e),"radius":f.quant(e,.9) if len(e)>=30 else pooled,"fallback":len(e)<30} for g,e in groups[arm].items()}}
    return q,work
def exam(name,rows,parent,r5,r6,p,q):
    o,w=evaluate(rows,parent,r5,r6,p);sha=save(name+"-predictions.json",o);scores={}
    for arm,v in o.items():
        e=[abs(r["gold"]-z["pred"]) for r,z in zip(rows,v)]
        rad=[q[arm]["groups"].get(z["group"],{"radius":q[arm]["pooled"]})["radius"] for z in v]
        scores[arm]=dict(w[arm],mae=mean(e),novel_mae=mean([v for r,v in zip(rows,e) if r["kind"] in NEW]),coverage=mean([x<=y for x,y in zip(e,rad)]),pooled_coverage=mean([x<=q[arm]["pooled"] for x in e]),mean_width=2*mean(rad))
    pred=lambda arm:[z["pred"] for z in o[arm]]
    pairs={arm:b.ci(rows,pred(arm),pred("homeostasis")) for arm in ARMS if arm!="homeostasis"}
    decisions=Counter();benefits=Counter()
    for i,(r,z) in enumerate(zip(rows,o["homeostasis"])):
        fixed=o["four" if z["arch"]==4 else "six"][i]
        assert z["pred"]==fixed["pred"] and z["work"]==fixed["work"]
        assert z["checkpoint"]==o["r5"][i]["arch"] and z["proposal"]==o["r6"][i]["arch"]
        reason=z["decision"]["reason"];decisions[reason]+=1
        if reason=="SWITCH":
            d=abs(r["gold"]-o["r5"][i]["pred"])-abs(r["gold"]-z["pred"])
            benefits["improved" if d>1e-12 else "harmed" if d< -1e-12 else "tie"]+=1
        if reason=="KEEP_CHECKPOINT":assert z["pred"]==o["r5"][i]["pred"]
    oracle=mean([min(abs(r["gold"]-o["r5"][i]["pred"]),abs(r["gold"]-o["r6"][i]["pred"])) for i,r in enumerate(rows)])
    assert hashlib.sha256((OUT/(name+"-predictions.json")).read_bytes()).hexdigest()==sha
    return {"scores":scores,"paired":pairs,"decisions":dict(decisions),"switch_outcomes":dict(benefits),"oracle":oracle,"regret":scores["homeostasis"]["mae"]-oracle,"prediction_hash":sha}
def main():
    parent,r5=m.load();raw=Path("parent-r6m/model.json").read_bytes();assert hashlib.sha256(raw).hexdigest()==PIN;r6=json.loads(raw)
    tr=k.bank(9800,80);val=k.bank(9900,40);cal=k.bank(10000,40)
    fresh=k.bank(10100,80)+[r for i in range(40) for r in novel(10180+i,NEW[i%2])]
    sets=[{r["family"] for r in bank} for bank in (tr,val,cal,fresh)]
    assert all(not x&y for i,x in enumerate(sets) for y in sets[i+1:]) and len(fresh)==720
    td,tw=cache(l.views(tr,230000),parent,r5,r6);vd,vw=cache(l.views(val,250000),parent,r5,r6)
    p,tuning=tune(td,vd);frozen=save("model.json",p)
    q,cw=calibrate(l.views(cal,270000),parent,r5,r6,p)
    results={n:exam(n,r,parent,r5,r6,p,q) for n,r in l.views(fresh,290000,True).items()}
    x=c.public(fresh[0]);o=live(x,parent,r5,r6,p,"homeostasis");z=copy.deepcopy(x);z["rows"].reverse()
    checks={"order":live(z,parent,r5,r6,p,"homeostasis")==o,"hidden":live(dict(x,gold=999,family=-1,kind="forged"),parent,r5,r6,p,"homeostasis")==o,"model_frozen":hashlib.sha256((OUT/"model.json").read_bytes()).hexdigest()==frozen,"parent_pins":True,"family_disjoint":True,"checkpoint_and_proposal_equivalence_all_cases":True}
    z=copy.deepcopy(x);z["rows"].append({"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True})
    checks["future"]=live(z,parent,r5,r6,p,"homeostasis")==o
    assert all(checks.values()),checks
    gates={}
    for name,v in results.items():
        s=v["scores"]["homeostasis"];base=v["scores"]["r6c"]
        gates[name]={"noninferiority":v["paired"]["r6c"]["percentile95"][1]<=.02,"cost":s["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],"novel":s["novel_mae"]<=base["novel_mae"]+.02,"coverage":s["coverage"]>=.85}
    result={"id":"AURA_R6A_TACHYON_R6N","status":"STRUCTURED_ONLY__SNAP_HOLD__PRODUCTION_HOLD","checks":checks,"gates":gates,"counts":[len(tr),len(val),len(cal),len(fresh)],"model_hash":frozen,"selected":p["policy"],"density":p["density"],"training":tw,"validation":vw,"tuning":tuning,"calibration":q,"calibration_work":cw,"results":results}
    save("result.json",result)
    print("R6N_SUMMARY="+json.dumps({k:v for k,v in result.items() if k!="results"},sort_keys=True),flush=True)
    for name,v in results.items():print("R6N_"+name.upper()+"="+json.dumps(v,sort_keys=True),flush=True)
if __name__=="__main__":main()
