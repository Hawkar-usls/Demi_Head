"""R6M staged shared-probe architecture, frozen structured-only exam."""
import copy,hashlib,json,math,random,statistics as st,time
from pathlib import Path
from collections import Counter,defaultdict
from tools import tachyon_r6l_aura_architecture as l
from tools import tachyon_r6k_aura_robust as k
from tools import tachyon_r6j_oracle_distillation as s
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b
from tools import tachyon_r6f_pareto_spear as f
import aura_staged_architecture_r6 as a

OUT=Path("out/tachyon/r6m");OUT.mkdir(parents=True,exist_ok=True)
PINS=("e9a60ee0dfd028fb929cc745df2570311b9e6fd8c452313c0b16ce0243e06fe1","3feccef7acc818aeaa8ed17d73d3b322b360ee6c53caf508b85e7bd3c0760642")
NEW=("alternating_harmonic_phase","asymmetric_relaxation")
def mean(x):return st.mean(x)
def save(n,x):
    raw=(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    (OUT/n).write_bytes(raw);return hashlib.sha256(raw).hexdigest()
def load():
    out=[]
    for path,pin in zip(("parent-r6k/model.json","parent-r6l/model.json"),PINS):
        raw=Path(path).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
        out.append(json.loads(raw))
    return out
def novel(fid,kind):
    rng=random.Random(2026113013+fid*1009);p=rng.uniform(9,26);nom=p*rng.uniform(.7,1.3)
    phase=rng.uniform(-math.pi,math.pi);amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);center=rng.uniform(20,50)
    def v(t):
        u=2*math.pi*t/p+phase
        q=.65*math.sin(u)+.35*math.sin(2*u+(.9 if math.floor(u/(2*math.pi))%2 else -.9)) if kind==NEW[0] else .65*math.exp(-max(0,t-center)/12)*math.tanh((t-center)/3)+.35*math.sin(u)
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
class SharedSix(s.Case):
    def __init__(self,x,shared):
        self.shared=shared
        super().__init__(x,"legacy")
    def get(self,i):
        if i in (0,2) and i not in self.cache:
            self.cache[i]=self.shared.cache[i]
            w=Counter(leaves=1,fit_calls=2)
            for rr in (self.shared.past,self.shared.rows):
                n=len(rr[-max(4,(len(rr)+1)//2):]) if i==2 else len(rr)
                if n>=3:w["grid_fits"]+=1
            self.costs[i]=w
        return super().get(i)
def stage(x,parent):
    pre,n=l.preflight(x);z=k.case(x,4);cheap=k.features(z,4)
    p=parent["policies"]["4"]["guarded"]
    r,info=k.a.select(p["model"],cheap,k.nominal(4),p["penalty"],p["ood"],p["margin"],p["guard"])
    assert set(z.cache)=={0,2}
    return z,a.stage_features(pre,cheap,r),r,info,n
def finish(x,parent,stage_data,arch):
    z,_,route,info,n=stage_data
    if arch==6:
        z=SharedSix(x,z);p=parent["policies"]["6"]["guarded"]
        route,info=k.a.select(p["model"],k.features(z,6),k.nominal(6),p["penalty"],p["ood"],p["margin"],p["guard"])
    y=k.merge(z,arch,route);u=k.uncertainty(z,arch,route);w=k.work(z,arch,route)
    assert set(z.cache)==({0,2} if arch==4 else set(range(4)))|set(route)
    assert w["grid_fits"]<=k.nominal(arch)[k.ROUTES.index(route)]
    return {"pred":y,"u":u,"route":route,"work":w,"info":info,"arch":arch,"count":n,"group":f"{arch}:{'sparse' if n<20 else 'dense'}"}
def live(x,parent,meta,policy,arm):
    x=c.public(x)
    if arm in ("r6c","four","six"):return l.live(x,parent,meta,arm)
    if arm=="r5":return l.live(x,parent,meta,"meta")
    if arm in ("density","density_matched"):
        n=l.preflight(x)[1];arch=6 if n<=policy[arm]["threshold"] else 4
        return l.live(x,parent,meta,"six" if arch==6 else "four")
    data=stage(x,parent);p=policy["staged"]
    arch=a.select(p["model"],data[1],p["policy"]["penalty"],p["policy"]["bias"])
    return finish(x,parent,data,arch)
def cache(banks,parent):
    start=time.perf_counter();out={};w=Counter()
    for name,rows in banks.items():
        o=[]
        for r in rows:
            x=c.public(r);z=stage(x,parent)
            v=[finish(x,parent,stage(x,parent),i) for i in (4,6)]
            # The extra teacher-stage probe is charged separately.
            w.update(z[0].work)
            base=k.live(x,4,forced=(4,5))
            for vv in v+[base]:w.update(vv["work"])
            y=r["gold"];o.append((z[1],[abs(y-vv["pred"]) for vv in v],[vv["work"]["grid_fits"] for vv in v],abs(y-base["pred"]),base["work"]["grid_fits"]))
        out[name]=o
    return out,{"work":dict(w),"seconds":time.perf_counter()-start}
def density(val,rows,parent,meta):
    # val already holds both architecture losses and costs.
    ref={};ref_work=Counter();start=time.perf_counter()
    for name,bank in rows.items():
        m=[l.live(c.public(r),parent,meta,"meta") for r in bank]
        ref[name]=mean([v["work"]["grid_fits"] for v in m])
        for v in m:ref_work.update(v["work"])
    trials=[]
    for t in range(-1,37):
        scores={}
        for name,data in val.items():
            ix=[int(round(r[0][0]*36)<=t) for r in data]
            cost=mean([r[2][i] for r,i in zip(data,ix)])
            scores[name]={"grid":cost,"ratio":cost/mean([r[4] for r in data]),"delta":mean([r[1][i]-r[3] for r,i in zip(data,ix)])}
        trials.append({"threshold":t,"scores":scores,"ratio":max(z["ratio"] for z in scores.values()),"objective":max(z["delta"] for z in scores.values())+.0005*mean([z["grid"] for z in scores.values()]),"match":mean([abs(z["grid"]-ref[n]) for n,z in scores.items()])})
    feasible=[z for z in trials if z["ratio"]<=.8]
    return {"density":min(feasible,key=lambda z:z["objective"]) if feasible else min(trials,key=lambda z:z["ratio"]),"density_matched":min(trials,key=lambda z:z["match"]),"r5_validation_grid":ref,"r5_validation_work":dict(ref_work),"density_tuning_seconds":time.perf_counter()-start,"trials":trials}
ARMS=("r6c","four","six","r5","density","density_matched","staged")
def evaluate(rows,parent,meta,policy):
    out={};work={}
    for arm in ARMS:
        start=time.perf_counter();o=[live(c.public(r),parent,meta,policy,arm) for r in rows];sec=time.perf_counter()-start
        w=Counter()
        for z in o:w.update(z["work"])
        out[arm]=o;work[arm]={"seconds":sec,"work":dict(w),"architectures":dict(Counter(str(z["arch"]) for z in o))}
    return out,work
def calibrate(banks,parent,meta,p):
    err=defaultdict(list);groups=defaultdict(lambda:defaultdict(list));work={}
    for name,rows in banks.items():
        o,w=evaluate(rows,parent,meta,p);work[name]=w
        for arm,v in o.items():
            for r,z in zip(rows,v):
                e=abs(r["gold"]-z["pred"]);err[arm].append(e);groups[arm][z["group"]].append(e)
    q={}
    for arm in ARMS:
        pooled=f.quant(err[arm],.9)
        q[arm]={"pooled":pooled,"groups":{g:{"n":len(e),"radius":f.quant(e,.9) if len(e)>=30 else pooled} for g,e in groups[arm].items()}}
    return q,work
def exam(name,rows,parent,meta,p,q):
    o,w=evaluate(rows,parent,meta,p);sha=save(name+"-predictions.json",o);scores={}
    for arm,v in o.items():
        e=[abs(r["gold"]-z["pred"]) for r,z in zip(rows,v)]
        rad=[q[arm]["groups"].get(z["group"],{"radius":q[arm]["pooled"]})["radius"] for z in v]
        scores[arm]=dict(w[arm],mae=mean(e),novel_mae=mean([v for r,v in zip(rows,e) if r["kind"] in NEW]),coverage=mean([x<=y for x,y in zip(e,rad)]),pooled_coverage=mean([x<=q[arm]["pooled"] for x in e]),mean_width=2*mean(rad))
    pred=lambda arm:[z["pred"] for z in o[arm]]
    paired={arm:b.ci(rows,pred(arm),pred("staged")) for arm in ARMS if arm!="staged"}
    oracle=mean([min(abs(r["gold"]-o["four"][i]["pred"]),abs(r["gold"]-o["six"][i]["pred"])) for i,r in enumerate(rows)])
    # Full prospective equivalence audit: compare selected staged output with independently executed frozen arm.
    assert all(z["pred"]==o["four" if z["arch"]==4 else "six"][i]["pred"] and z["work"]==o["four" if z["arch"]==4 else "six"][i]["work"] for i,z in enumerate(o["staged"]))
    assert hashlib.sha256((OUT/(name+"-predictions.json")).read_bytes()).hexdigest()==sha
    return {"scores":scores,"paired":paired,"oracle":oracle,"regret":scores["staged"]["mae"]-oracle,"prediction_hash":sha}
def replay(parent,meta):
    rows=k.bank(9100,60)+[r for i in range(40) for r in l.novel(9160+i,l.NEW[i%2])]
    receipt=json.loads(Path("research/tachyon/r6l_aura_architecture_result_20261130.json").read_text())
    hashes={}
    for name,bank in l.views(rows,110000,True).items():
        o,_=l.eval_arms(bank,parent,meta);sha=save("replay-"+name+".json",o)
        assert sha==receipt["data"][name]["prediction_hash"],(name,sha)
        hashes[name]=sha
    print("R6M_REPLAY="+json.dumps(hashes,sort_keys=True),flush=True)
def main():
    parent,meta=load()
    tr=k.bank(9300,80);val=k.bank(9400,40);cal=k.bank(9500,40)
    fresh=k.bank(9600,60)+[r for i in range(40) for r in novel(9660+i,NEW[i%2])]
    sets=[{r["family"] for r in bank} for bank in (tr,val,cal,fresh)]
    assert all(not x&y for i,x in enumerate(sets) for y in sets[i+1:])
    td,tw=cache(l.views(tr,150000),parent);vr=l.views(val,170000);vd,vw=cache(vr,parent)
    staged,tuning=l.tune(td,vd);p=density(vd,vr,parent,meta);p["staged"]=staged
    frozen=save("model.json",p);q,cw=calibrate(l.views(cal,190000),parent,meta,p)
    results={n:exam(n,r,parent,meta,p,q) for n,r in l.views(fresh,210000,True).items()}
    x=c.public(fresh[0]);o=live(x,parent,meta,p,"staged");z=copy.deepcopy(x);z["rows"].reverse()
    checks={"order":live(z,parent,meta,p,"staged")==o,"hidden":live(dict(x,gold=999,family=-1,kind="forged"),parent,meta,p,"staged")==o,"model_frozen":hashlib.sha256((OUT/"model.json").read_bytes()).hexdigest()==frozen,"parent_pins":True,"family_disjoint":True,"shared_equivalence_all_cases":True}
    z=copy.deepcopy(x);z["rows"].append({"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True})
    checks["future"]=live(z,parent,meta,p,"staged")==o
    assert all(checks.values()),checks
    gates={}
    for name,v in results.items():
        s=v["scores"]["staged"];base=v["scores"]["r6c"]
        gates[name]={"noninferiority":v["paired"]["r6c"]["percentile95"][1]<=.02,"cost":s["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],"novel":s["novel_mae"]<=base["novel_mae"]+.02,"coverage":s["coverage"]>=.85}
    result={"id":"AURA_R6_TACHYON_R6M","status":"STRUCTURED_ONLY__SNAP_HOLD__PRODUCTION_HOLD","checks":checks,"gates":gates,"counts":[len(tr),len(val),len(cal),len(fresh)],"model_hash":frozen,"selected":staged["policy"],"density":p["density"],"density_matched":p["density_matched"],"density_validation_work":p["r5_validation_work"],"density_tuning_seconds":p["density_tuning_seconds"],"training":tw,"validation":vw,"tuning":tuning,"calibration":q,"calibration_work":cw,"results":results}
    save("result.json",result)
    print("R6M_SUMMARY="+json.dumps({k:v for k,v in result.items() if k!="results"},sort_keys=True),flush=True)
    for name,v in results.items():print("R6M_"+name.upper()+"="+json.dumps(v,sort_keys=True),flush=True)
if __name__=="__main__":
    import sys
    if len(sys.argv)>1 and sys.argv[1]=="replay":replay(*load())
    else:main()
