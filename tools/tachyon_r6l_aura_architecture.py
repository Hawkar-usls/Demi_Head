"""R6L: choose frozen R4 architecture prospectively, structured signals only."""
import copy,hashlib,json,math,random,statistics as st,time
from collections import Counter,defaultdict
from pathlib import Path
from tools import tachyon_r6k_aura_robust as k
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b
from tools import tachyon_r6f_pareto_spear as f
import aura_architecture_router_r5 as a

OUT=Path("out/tachyon/r6l");OUT.mkdir(parents=True,exist_ok=True)
PIN="e9a60ee0dfd028fb929cc745df2570311b9e6fd8c452313c0b16ce0243e06fe1"
NEW=("plateau_pulse","asymmetric_dual_chirp")
OLD=k.OLD
def mean(x):return st.mean(x) if x else 0.
def save(name,x):
    raw=(json.dumps(x,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()
    (OUT/name).write_bytes(raw);return hashlib.sha256(raw).hexdigest()
def novel(fid,kind):
    rng=random.Random(2026113012+fid*1009);p=rng.uniform(9,26);nom=p*rng.uniform(.7,1.3)
    phase=rng.uniform(-math.pi,math.pi);amp=rng.uniform(.5,1.6);bias=rng.uniform(-.4,.4);center=rng.uniform(20,50)
    def v(t):
        u=2*math.pi*t/p+phase
        q=.7*max(0,min(1,1.8-abs(t-center)/7))+.3*math.cos(u) if kind==NEW[0] else .7*math.sin(u+.035*u*u)+.3*math.cos(1.37*u-.02*u*u)
        return bias+amp*q
    out=[]
    for j in range(6):
        cut=rng.uniform(25,70);target=cut+rng.uniform(1,8);rows=[]
        for i in range(36):
            t=cut-rng.uniform(0,3*nom)
            r={"root":f"{fid}:{j}:{i}","t":t,"receipt":t+rng.uniform(0,12),"value":v(t)+rng.gauss(0,.12),"clock_ok":rng.random()>.1}
            rows.append(r)
            if rng.random()<.15:rows.append(dict(r))
        rng.shuffle(rows)
        out.append({"family":fid,"kind":kind,"cutoff":cut,"target":target,"period":nom,"rows":rows,"gold":v(target)+rng.gauss(0,.08)})
    return out
def views(rows,seed,compound=False):
    out={"fresh":rows,"mild":[k.corrupt(r,seed+i) for i,r in enumerate(rows)],"severe":[k.corrupt(r,seed+10000+i,True) for i,r in enumerate(rows)]}
    if compound:
        bad=[]
        for r in out["severe"]:
            z=copy.deepcopy(r)
            z["rows"]=[dict(v,value=max(-.65,min(.65,v["value"]))) for v in z["rows"] if v["t"]<=z["cutoff"]-.3*z["period"]]
            bad.append(z)
        out["compound"]=bad
    assert all(x["gold"]==y["gold"] for bank in out.values() for x,y in zip(rows,bank))
    return out
def preflight(x):
    x=c.public(x);rs=b.admit(x["rows"],x["cutoff"]);p=x["period"];cut=x["cutoff"];vals=[r["value"] for r in rs]
    gaps=[(r["t"]-l["t"])/p for l,r in zip(rs,rs[1:])]
    delta=[r-l for l,r in zip(vals,vals[1:])]
    delay=[(r["receipt"]-r["t"])/p for r in rs]
    n=len(rs)
    return [n/36,p/20,(x["target"]-cut)/p,(cut-rs[-1]["t"])/p if rs else 3.,
        (rs[-1]["t"]-rs[0]["t"])/p if rs else 0.,mean(gaps),max(gaps,default=0.),mean(delay),max(delay,default=0.),
        mean(vals),st.pstdev(vals) if vals else 0.,mean(vals[-6:]),mean([abs(z) for z in delta]),
        st.pstdev(delta) if delta else 0.,sum(r["t"]>=cut-p for r in rs)/36],n
def fixed(x,arch,parent):
    return k.live(x,arch,parent["policies"][str(arch)]["guarded"])
def train_cache(banks,parent):
    start=time.perf_counter();out={};work=Counter()
    for name,rows in banks.items():
        data=[]
        for r in rows:
            x=c.public(r);feat,_=preflight(x)
            v=[fixed(x,z,parent) for z in (4,6)]
            base=k.live(x,4,forced=(4,5))
            loss=[abs(r["gold"]-o["pred"]) for o in v];cost=[o["work"]["grid_fits"] for o in v]
            for o in v+[base]:work.update(o["work"])
            data.append((feat,loss,cost,abs(r["gold"]-base["pred"]),base["work"]["grid_fits"]))
        out[name]=data
    return out,{"seconds":time.perf_counter()-start,"work":dict(work)}
def tune(tr,val):
    rows=[r for bank in tr.values() for r in bank]
    X=[r[0] for r in rows];Y=[[r[1][1]-r[1][0],r[2][1]-r[2][0]] for r in rows]
    choices=[];start=time.perf_counter()
    for lam in (10,100):
        m=a.fit(X,Y,lam)
        for pen in (0.,.0005,.001,.002):
            for bias in (-.04,0.,.04):
                scores={}
                for name,bank in val.items():
                    ids=[int(a.select(m,r[0],pen,bias)==6) for r in bank]
                    loss=mean([r[1][i] for r,i in zip(bank,ids)])
                    cost=mean([r[2][i] for r,i in zip(bank,ids)])
                    base=mean([r[3] for r in bank]);bcost=mean([r[4] for r in bank])
                    scores[name]={"mae":loss,"delta":loss-base,"grid":cost,"cost_ratio":cost/bcost}
                ratio=max(s["cost_ratio"] for s in scores.values())
                obj=max(s["delta"] for s in scores.values())+.0005*mean([s["grid"] for s in scores.values()])
                choices.append(({"lambda":lam,"penalty":pen,"bias":bias,"scores":scores,"max_cost_ratio":ratio,"objective":obj,"feasible":ratio<=.8},m))
    feasible=[x for x in choices if x[0]["feasible"]]
    p,m=min(feasible,key=lambda x:x[0]["objective"]) if feasible else min(choices,key=lambda x:(x[0]["max_cost_ratio"],x[0]["objective"]))
    return {"model":m,"policy":p},{"trials":[x[0] for x in choices],"seconds":time.perf_counter()-start}
def live(x,parent,meta,arm):
    x=c.public(x);feat,n=preflight(x)
    if arm=="meta":arch=a.select(meta["model"],feat,meta["policy"]["penalty"],meta["policy"]["bias"]);o=fixed(x,arch,parent)
    elif arm in ("four","six"):arch=4 if arm=="four" else 6;o=fixed(x,arch,parent)
    elif arm=="r6c":arch=4;o=k.live(x,4,forced=(4,5))
    else:arch=4;o=k.live(x,4,parent["prior"],legacy=True)
    assert o["work"]["grid_fits"]<=(76 if arch==4 else 80)
    return dict(o,arch=arch,count=n,group=f"{arch}:{'sparse' if n<20 else 'dense'}")
ARMS=("r6c","r3","four","six","meta")
def eval_arms(rows,parent,meta):
    out={};work={}
    for arm in ARMS:
        start=time.perf_counter();o=[live(c.public(r),parent,meta,arm) for r in rows]
        sec=time.perf_counter()-start;w=Counter()
        for z in o:w.update(z["work"])
        out[arm]=o;work[arm]={"seconds":sec,"work":dict(w),"architectures":dict(Counter(str(z["arch"]) for z in o)),"routes":dict(Counter(str(z["route"]) for z in o))}
    return out,work
def calibration(banks,parent,meta):
    errors=defaultdict(list);groups=defaultdict(lambda:defaultdict(list));work={}
    for name,rows in banks.items():
        out,w=eval_arms(rows,parent,meta);work[name]=w
        for arm,o in out.items():
            for r,z in zip(rows,o):
                e=abs(r["gold"]-z["pred"]);errors[arm].append(e);groups[arm][z["group"]].append(e)
    q={}
    for arm in ARMS:
        pooled=f.quant(errors[arm],.9)
        q[arm]={"pooled":pooled,"groups":{g:{"n":len(e),"radius":f.quant(e,.9) if len(e)>=30 else pooled,"fallback":len(e)<30} for g,e in groups[arm].items()}}
    return q,work
def exam(rows,parent,meta,q,name):
    out,w=eval_arms(rows,parent,meta);sha=save(name+"-predictions.json",out)
    scores={}
    for arm,o in out.items():
        e=[abs(r["gold"]-z["pred"]) for r,z in zip(rows,o)]
        rad=[q[arm]["groups"].get(z["group"],{"radius":q[arm]["pooled"]})["radius"] for z in o]
        scores[arm]=dict(w[arm],mae=mean(e),novel_mae=mean([v for r,v in zip(rows,e) if r["kind"] in NEW]),
            pooled_coverage=mean([v<=q[arm]["pooled"] for v in e]),group_coverage=mean([v<=p for v,p in zip(e,rad)]),
            pooled_width=2*q[arm]["pooled"],group_mean_width=2*mean(rad))
    pred=lambda arm:[v["pred"] for v in out[arm]]
    pairs={arm:b.ci(rows,pred(arm),pred("meta")) for arm in ("r6c","r3","four","six")}
    oracle=mean([min(abs(r["gold"]-out["four"][i]["pred"]),abs(r["gold"]-out["six"][i]["pred"])) for i,r in enumerate(rows)])
    assert hashlib.sha256((OUT/(name+"-predictions.json")).read_bytes()).hexdigest()==sha
    return {"scores":scores,"paired_meta_minus":pairs,"architecture_oracle_mae":oracle,"architecture_regret":scores["meta"]["mae"]-oracle,"prediction_hash":sha}
def main():
    raw=Path("parent-r6k/model.json").read_bytes();assert hashlib.sha256(raw).hexdigest()==PIN
    parent=json.loads(raw)
    tr=k.bank(8700,80);val=k.bank(8800,40);cal=k.bank(8900,40)
    fresh=k.bank(9100,60)+[r for i in range(40) for r in novel(9160+i,NEW[i%2])]
    assert len(fresh)==600
    ids=[{r["family"] for r in bank} for bank in (tr,val,cal,fresh)]
    assert all(not x&y for i,x in enumerate(ids) for y in ids[i+1:])
    td,tw=train_cache(views(tr,50000),parent);vd,vw=train_cache(views(val,70000),parent)
    meta,tuning=tune(td,vd);frozen=save("model.json",meta)
    q,cw=calibration(views(cal,90000),parent,meta)
    results={name:exam(rows,parent,meta,q,name) for name,rows in views(fresh,110000,True).items()}
    x=c.public(fresh[0]);orig=live(x,parent,meta,"meta")
    z=copy.deepcopy(x);z["rows"].reverse()
    checks={"order":live(z,parent,meta,"meta")==orig,"hidden":live(dict(x,gold=999,family=-1,kind="fake"),parent,meta,"meta")==orig,
        "model_immutable":hashlib.sha256((OUT/"model.json").read_bytes()).hexdigest()==frozen,"parent_pin":True,"family_disjoint":True}
    z=copy.deepcopy(x);z["rows"].append({"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True})
    checks["future"]=live(z,parent,meta,"meta")==orig
    assert all(checks.values()),checks
    gates={}
    for name,v in results.items():
        s=v["scores"]["meta"];base=v["scores"]["r6c"]
        gates[name]={"noninferiority":v["paired_meta_minus"]["r6c"]["percentile95"][1]<=.02,
            "cost":s["work"]["grid_fits"]<=.8*base["work"]["grid_fits"],
            "novel":s["novel_mae"]<=base["novel_mae"]+.02,"coverage":s["group_coverage"]>=.85}
    result={"id":"AURA_R5_TACHYON_R6L","status":"STRUCTURED_ONLY__SNAP_HOLD__PRODUCTION_HOLD","counts":[len(tr),len(val),len(cal),len(fresh)],
        "checks":checks,"gates":gates,"parent_model_sha256":PIN,"model_hash":frozen,"selected":meta["policy"],"training":tw,"validation":vw,"tuning":tuning,"calibration":q,"calibration_work":cw,"results":results}
    save("result.json",result)
    print("R6L_SUMMARY="+json.dumps({k:v for k,v in result.items() if k!="results"},sort_keys=True),flush=True)
    for name,v in results.items():print("R6L_"+name.upper()+"="+json.dumps(v,sort_keys=True),flush=True)
if __name__=="__main__":main()
