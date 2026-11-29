"""R6E: cost-aware selective spear, bounded synthetic sidecar."""
import math, random, statistics as st, time, json, copy
from collections import Counter
from tools import tachyon_r6d_osiris_directed as d
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b

KINDS=("sine","mixture","triangle","chirp","switch","aperiodic")
NOVEL=("am","damped","dual","step")
ARMS=("r6c_flat","r6d_return","cheap","full_six","standard_cascade","learned_no_return","osiris_flat","osiris_return")
def novel_family(fid,kind):
    rng=random.Random(2026113005+fid*1009)
    p=rng.uniform(9,26); nominal=p*rng.uniform(.7,1.3); phase=rng.uniform(-math.pi,math.pi)
    amp=rng.uniform(.5,1.6); bias=rng.uniform(-.4,.4); step=rng.uniform(16,40)
    def v(t):
        u=2*math.pi*t/p+phase
        if kind=="am":q=(.65+.35*math.sin(.22*u))*math.sin(u)
        elif kind=="damped":q=math.exp(-max(0,t)/65)*math.sin(u)
        elif kind=="dual":q=.55*math.sin(u)+.45*math.cos(1.37*u+phase)
        else:q=.55*math.tanh((t-step)/2)+.45*math.sin(u)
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

def prep(x):
    rows=b.admit(x["rows"],x["cutoff"]);h=min(9,max(0,len(rows)-5))
    pre=rows[:-h] if h else rows;hold=rows[-h:] if h else []
    cut=pre[-1]["t"] if pre else x["cutoff"]
    past=[r for r in pre if r["receipt"]<=cut]
    k=(len(hold)+2)//3; j=min(2*k,len(hold))
    return rows,past,hold,k,j

def leaf(x,parts,i,work):
    rows,past,hold,k,j=parts
    mode=("trend","fixed","trend","fixed","adaptive","adaptive")[i]
    local=i in (2,3,5)
    def fit(r):
        if local:r=r[-max(4,(len(r)+1)//2):]
        work["fit_calls"]+=1
        if len(r)>=3:work["grid_fits"]+=18 if mode=="adaptive" else 1
        return c.fit(r,x["period"],mode,r[-1]["t"] if r else x["cutoff"])
    work["leaves"]+=1
    a=fit(past);f=fit(rows)
    return [a(r["t"]) for r in hold],f(x["target"])

def err(ch,truth,sl):
    y=truth[sl]
    return st.mean(abs(a-bb) for a,bb in zip(ch[0][sl],y)) if y else 1.
def combine(ch,truth,sl):
    return d.combine(ch,truth,sl)
def features(x,parts,cheap,base,truth):
    rows,past,hold,k,j=parts
    z=d.descriptor(x,(rows,past,hold,k))
    return z+[err(base,truth,slice(k,j)),st.pstdev([a[1] for a in cheap]),
      err(combine(cheap[:2],truth,slice(0,k)),truth,slice(k,j)),
      err(combine(cheap[2:],truth,slice(0,k)),truth,slice(k,j))]
def train(rows):
    X=[]; Y=[[],[]]
    for row in rows:
        x=c.public(row);parts=prep(x);truth=[r["value"] for r in parts[2]];k=parts[3]
        cheap=[leaf(x,parts,i,Counter()) for i in range(4)]
        base=combine(cheap,truth,slice(0,k)); X.append(features(x,parts,cheap,base,truth))
        for j,i in enumerate((4,5)):
            alt=combine(cheap+[leaf(x,parts,i,Counter())],truth,slice(0,k))[1]
            Y[j].append(abs(row["gold"]-base[1])-abs(row["gold"]-alt))
    return [b.ridge(X,y,10.) for y in Y]

def route(x,models,policy,arm):
    x=c.public(x);parts=prep(x);rows,past,hold,k,j=parts;truth=[r["value"] for r in hold]
    work=Counter();cache={}
    def get(i):
        if i not in cache:cache[i]=leaf(x,parts,i,work)
        return cache[i]
    sel=list(range(4));cheap=[get(i) for i in sel]
    def merged(ids):return combine([get(i) for i in ids],truth,slice(0,k))
    base=merged(sel);feat=features(x,parts,cheap,base,truth)
    threshold,penalty=policy
    gains={i:sum(a*w for a,w in zip(feat,models[i-4])) for i in (4,5)}
    order=[4,5] if arm=="standard_cascade" else sorted((4,5),key=lambda i:(-gains[i],i))
    attempted=[]; rejected=[]
    if arm=="full_six":
        for i in order:get(i);sel.append(i);attempted.append(i)
    elif arm!="cheap":
        for i in order:
            current=merged(sel)
            diagnostic=err(current,truth,slice(k,j))
            disagreement=st.pstdev([get(v)[1] for v in sel])
            uncertainty=max(diagnostic,disagreement)
            # A large historical discrepancy can force exploration even with low learned gain.
            benefit=gains[i] if arm!="standard_cascade" else 0.
            if uncertainty<=threshold and benefit<=penalty*36:break
            if arm!="standard_cascade" and benefit<=penalty*36 and uncertainty<=2*threshold:continue
            get(i);attempted.append(i)
            candidate=merged(sel+[i])
            if arm in ("osiris_flat","osiris_return") and err(candidate,truth,slice(j,None))>err(current,truth,slice(j,None))+.02:
                rejected.append(i)
            else:sel.append(i)
    flat=merged(sel)
    if arm=="osiris_return":
        groups=[combine([get(i) for i in sel if i in g],truth,slice(0,k)) for g in ((0,1,4),(2,3,5))]
        out=combine(groups,truth,slice(j,None))[1]
    else:out=flat[1]
    assert len(cache)==4+len(attempted) and set(cache)==set(range(4))|set(attempted)
    work["attempted"]=len(attempted);work["rejected"]=len(rejected);work["accepted"]=len(sel)-4
    return out,dict(work),tuple(sorted(sel)),tuple(attempted)

def evaluate(rows,fn):
    now=time.perf_counter();pred=[];work=Counter();routes=Counter();depth=Counter()
    for row in rows:
        y,w,s,a=fn(c.public(row));pred.append(y);work.update(w);routes[",".join(map(str,s))]+=1;depth[str(len(a))]+=1
    return pred,dict(work),dict(routes),dict(depth),time.perf_counter()-now

def baseline(x,arm,old):
    if arm=="r6c_flat":y,w,s=d.baseline(x,arm)
    else:y,w,s=d.route(x,old,1e9,"osiris_directed_return")
    return y,w,s,()

def summarize(rows,pr,q):
    e=[abs(r["gold"]-v) for r,v in zip(rows,pr)]
    groups={"familiar":set(KINDS[:3]),"previous_difficult":set(KINDS[3:]),"novel":set(NOVEL)}
    return {"n":len(e),"mae":st.mean(e),"rmse":math.sqrt(st.mean(x*x for x in e)),
            "groups":{k:st.mean(z) for k,ks in groups.items() if (z:=[v for r,v in zip(rows,e) if r["kind"] in ks])},
            "per_type":{k:st.mean(v for r,v in zip(rows,e) if r["kind"]==k) for k in sorted({r["kind"] for r in rows})},
            "coverage90":sum(v<=q for v in e)/len(e),"halfwidth":q}

def main():
    tr=c.bank(2100,120,KINDS);val=c.bank(2300,48,KINDS);cal=c.bank(2400,48,KINDS)
    replay=c.bank(1800,40,KINDS[:3])+c.bank(1900,60,KINDS[3:])
    fresh=c.bank(2600,30,KINDS[:3])+c.bank(2700,30,KINDS[3:])+[r for i in range(40) for r in novel_family(2800+i,NOVEL[i%4])]
    sets=[{r["family"] for r in z} for z in (tr,val,cal,replay,fresh)]
    assert all(not(a&bb) for i,a in enumerate(sets) for bb in sets[i+1:])
    models=train(tr);old=d.train(c.bank(1000,100,KINDS[:3]))
    policies={};selection={}
    for arm in ("standard_cascade","learned_no_return","osiris_return"):
        trials=[]
        for threshold in (.25,.5,.85,1.25):
            for penalty in ((0.,) if arm=="standard_cascade" else (0.,.001,.003)):
                pr,w,_,_,_=evaluate(val,lambda x:route(x,models,(threshold,penalty),arm))
                m=b.mae(val,pr);objective=m+.001*w["grid_fits"]/len(val)
                trials.append({"threshold":threshold,"penalty":penalty,"mae":m,"grid_per_case":w["grid_fits"]/len(val),"objective":objective})
        best=min(trials,key=lambda z:z["objective"]);policies[arm]=(best["threshold"],best["penalty"]);selection[arm]=trials
    policies["osiris_flat"]=policies["osiris_return"]
    fns={a:(lambda x,a=a:baseline(x,a,old)) if a.startswith("r6") else (lambda x,a=a:route(x,models,policies.get(a,(.5,.001)),a)) for a in ARMS}
    q={}
    for a,fn in fns.items():
        pr,*_=evaluate(cal,fn);e=sorted(abs(r["gold"]-v) for r,v in zip(cal,pr));q[a]=e[min(len(e)-1,math.ceil(.9*(len(e)+1))-1)]
    results={}
    for label,rows in (("replay",replay),("fresh",fresh)):
        s={};p={}
        for a,fn in fns.items():
            pr,w,rr,dep,sec=evaluate(rows,fn);p[a]=pr
            s[a]=dict(summarize(rows,pr,q[a]),work=w,routes=rr,depth=dep,seconds=sec)
        results[label]={"scores":s,"paired":{a:b.ci(rows,p[a],p["osiris_return"]) for a in ("r6c_flat","r6d_return","standard_cascade","osiris_flat")}}
    x=c.public(fresh[0]);valid=b.admit(x["rows"],x["cutoff"]);assert valid
    fn=fns["osiris_return"];base=fn(x);checks={}
    z=copy.deepcopy(x);z["rows"].reverse();checks["order"]=fn(z)==base
    for label,r in [("duplicate",dict(valid[0])),("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False})]:
        z=copy.deepcopy(x);z["rows"].append(r);checks[label]=fn(z)==base
    z=copy.deepcopy(x);z["rows"].append(dict(valid[0],value=999));checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(z["rows"],x["cutoff"]))
    checks["hidden_fields"]=fn(dict(x,gold=999,kind="fake",family=-1))==base
    checks["matched_routes"]=all(v["scores"]["osiris_flat"]["work"]==v["scores"]["osiris_return"]["work"] and v["scores"]["osiris_flat"]["routes"]==v["scores"]["osiris_return"]["routes"] for v in results.values())
    checks["r6d_exact_replay"]=abs(results["replay"]["scores"]["r6d_return"]["mae"]-.5597722522632232)<1e-9 and abs(results["replay"]["scores"]["r6c_flat"]["mae"]-.5265544006201193)<1e-9
    checks["bounded"]=all(v["scores"]["osiris_return"]["work"]["leaves"]<=6*600 for v in results.values())
    checks["historical_cutoff"]=all(not past or max(r["receipt"] for r in past)<=pre[-1]["t"] for row in fresh for rr,past,hold,k,j in [prep(c.public(row))] for pre in [rr[:-len(hold)] if hold else rr])
    prior=b.main();checks["r6_r6b_regression"]=all(prior["checks"].values()) and abs(prior["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    s=results["fresh"]["scores"];o=s["osiris_return"];f=s["r6c_flat"]
    gates={"noninferiority":results["fresh"]["paired"]["r6c_flat"]["percentile95"][1]<=.02,"cost":o["work"]["grid_fits"]<=.8*f["work"]["grid_fits"],"novel":o["groups"]["novel"]<=f["groups"]["novel"]+.02,"coverage":o["coverage90"]>=.85}
    return {"id":"TACHYON_R6E_ADAPTIVE_SPEAR","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD","counts":[len(tr),len(val),len(cal),len(replay),len(fresh)],"policies":policies,"selection":selection,"results":results,"checks":checks,"gates":gates,"router_weights":models,"limits":["Developer-authored synthetic only. Novel waveform classes not external. Historical replay disclosed.","Same acceptance fold may be reused for second branch and parent synthesis; not independent verification. No full canonical 5D.","Grid fits count search cost; training and tuning costs not included in inference timing. No production weights changed."]}

if __name__=="__main__":print(json.dumps(main(),indent=2,sort_keys=True))
