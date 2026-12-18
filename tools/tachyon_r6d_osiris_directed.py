"""R6D: bounded OSIRIS directed routing with actual lazy branch activation."""
import math, statistics as st, time, json, copy
from collections import Counter
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b

ARMS=("r6c_flat","r6c_pyramid","standard_top2","osiris_directed_flat","osiris_directed_return","new_full_flat")
def prep(x):
    rows=b.admit(x["rows"],x["cutoff"])
    h=min(6,max(0,len(rows)-5))
    pre=rows[:-h] if h else rows; hold=rows[-h:] if h else []
    cut=pre[-1]["t"] if pre else x["cutoff"]
    past=[r for r in pre if r["receipt"]<=cut]
    k=(len(hold)+1)//2
    return rows,past,hold,k

def descriptor(x,parts):
    rows,past,hold,k=parts
    p=x["period"];v=[r["value"] for r in past]
    def avg(z):return st.mean(z) if z else 0.
    dif=[v[i]-v[i-1] for i in range(1,len(v))]
    z=[2*math.pi*(r["t"]-x["target"])/p for r in past]
    return [1,(x["target"]-x["cutoff"])/p,p/20,len(past)/36,
            avg(v),st.pstdev(v) if v else 0.,avg([abs(d) for d in dif]),
            v[-1] if v else 0.,(x["target"]-past[-1]["t"])/p if past else 0.,
            avg([a*math.sin(t) for a,t in zip(v,z)]),avg([a*math.cos(t) for a,t in zip(v,z)])]

def leaf(x,parts,i,work):
    rows,past,hold,k=parts;mode="trend" if i%2==0 else "adaptive";local=i>=2
    def window(r):return r[-max(4,(len(r)+1)//2):] if local else r
    def fit(r,origin):
        r=window(r);work["fit_calls"]+=1
        if len(r)>=3:work["grid_fits"]+=1 if mode=="trend" else 18
        return c.fit(r,x["period"],mode,origin)
    work["leaves"]+=1
    a=fit(past,past[-1]["t"] if past else x["cutoff"])
    replay=[a(r["t"]) for r in hold]
    f=fit(rows,rows[-1]["t"] if rows else x["cutoff"])
    return replay,f(x["target"])

def combine(children,truth,sl):
    yy=truth[sl]
    err=[st.mean(abs(a-bb) for a,bb in zip(ch[0][sl],yy)) if yy else 1. for ch in children]
    w=[1/(.15+e) for e in err];s=sum(w);w=[v/s for v in w]
    return [sum(v*ch[0][i] for v,ch in zip(w,children)) for i in range(len(truth))],sum(v*ch[1] for v,ch in zip(w,children))

def train(rows):
    xx=[];ys=[[] for _ in range(4)]
    for row in rows:
        x=c.public(row);parts=prep(x);xx.append(descriptor(x,parts))
        for i in range(4):ys[i].append(abs(row["gold"]-leaf(x,parts,i,Counter())[1]))
    # All learned loss targets come from training only.
    return [b.ridge(xx,y,10.) for y in ys]

def route(x,models,threshold,arm):
    x=c.public(x);parts=prep(x);rows,past,hold,k=parts
    truth=[r["value"] for r in hold];work=Counter();cache={}
    def get(i):
        if i not in cache:cache[i]=leaf(x,parts,i,work)
        return cache[i]
    feats=descriptor(x,parts)
    order=sorted(range(4),key=lambda i:(sum(a*w for a,w in zip(feats,models[i])),i))
    if arm=="new_full_flat":sel=list(range(4))
    elif arm=="standard_top2":sel=order[:2]
    else:
        first=order[0];sel=[first,next(i for i in order if i//2!=first//2)]
        initial=combine([get(i) for i in sel],truth,slice(0,k))
        diagnostic=st.mean(abs(a-y) for a,y in zip(initial[0][k:],truth[k:])) if truth[k:] else float("inf")
        if diagnostic>threshold:sel.append(next(i for i in order if i not in sel))
    leaves=[get(i) for i in sel]
    flat=combine(leaves,truth,slice(0,k))
    if arm=="osiris_directed_return":
        groups=[combine([get(i) for i in sel if i//2==g],truth,slice(0,k)) for g in (0,1) if any(i//2==g for i in sel)]
        result=combine(groups,truth,slice(k,None))[1]
    else:result=flat[1]
    assert len(cache)==len(sel)
    return result,dict(work),tuple(sel)

def baseline(x,arm):
    x=c.public(x);rows=b.admit(x["rows"],x["cutoff"]);h=min(4,max(0,len(rows)-5))
    tr=rows[:-h] if h else rows;hold=rows[-h:] if h else []
    truth=[r["value"] for r in hold];work=Counter()
    for local in (False,True):
        for mode in ("trend","adaptive"):
            work["leaves"]+=1
            for r in (tr,rows):
                n=len(r[-max(4,(len(r)+1)//2):]) if local else len(r)
                work["fit_calls"]+=1
                if n>=3:work["grid_fits"]+=1 if mode=="trend" else 18
    result,_=c.candidates(x)
    return result["flat" if arm=="r6c_flat" else "pyramid"],dict(work),(0,1,2,3)

def evaluate(rows,fn):
    start=time.perf_counter();pr=[];work=Counter();routes=Counter()
    for row in rows:
        y,w,s=fn(c.public(row));pr.append(y);work.update(w);routes[",".join(map(str,s))]+=1
    return pr,dict(work),dict(routes),time.perf_counter()-start

def main():
    tr=c.bank(1000,100,("sine","mixture","triangle"));val=c.bank(1200,40,("sine","mixture","triangle"))
    cal=c.bank(1700,40,("sine","mixture","triangle"))
    replay=c.bank(1400,40,("sine","mixture","triangle"))+c.bank(1500,60,("chirp","switch","aperiodic"))
    fresh=c.bank(1800,40,("sine","mixture","triangle"))+c.bank(1900,60,("chirp","switch","aperiodic"))
    sets=[{r["family"] for r in z} for z in (tr,val,cal,replay,fresh)]
    assert all(not (a&bb) for i,a in enumerate(sets) for bb in sets[i+1:])
    models=train(tr);selection=[]
    for threshold in (.3,.6,1.,1.5,1e9):
        pr,w,_,_=evaluate(val,lambda x:route(x,models,threshold,"osiris_directed_return"))
        selection.append({"threshold":threshold,"objective":b.mae(val,pr)+.015*w["leaves"]/len(val),"mae":b.mae(val,pr),"mean_leaves":w["leaves"]/len(val)})
    threshold=min(selection,key=lambda r:r["objective"])["threshold"]
    fns={a:(lambda x,a=a:baseline(x,a)) if a.startswith("r6c_") else (lambda x,a=a:route(x,models,threshold,a)) for a in ARMS}
    results={};preds={};qs={}
    for a,fn in fns.items():
        p,_,_,_=evaluate(cal,fn);e=sorted(abs(r["gold"]-v) for r,v in zip(cal,p))
        qs[a]=e[min(len(e)-1,math.ceil(.9*(len(e)+1))-1)]
    for label,rows in (("replay",replay),("fresh",fresh)):
        scores={};pred={}
        for a,fn in fns.items():
            pr,w,rr,sec=evaluate(rows,fn);pred[a]=pr
            scores[a]=dict(c.score(rows,pr,qs[a]),work=w,routes=rr,seconds=sec)
        results[label]={"scores":scores,"paired_vs_r6c_flat":b.ci(rows,pred["r6c_flat"],pred["osiris_directed_return"]),
                        "paired_vs_standard_top2":b.ci(rows,pred["standard_top2"],pred["osiris_directed_return"]),
                        "paired_vs_directed_flat":b.ci(rows,pred["osiris_directed_flat"],pred["osiris_directed_return"])}
        preds[label]=pred
    x=c.public(fresh[0]);rows=x["rows"];valid=b.admit(rows,x["cutoff"]);assert valid
    base=route(x,models,threshold,"osiris_directed_return")
    checks={}
    z=copy.deepcopy(x);z["rows"].reverse();checks["reorder"]=route(z,models,threshold,"osiris_directed_return")==base
    for label,r in [("duplicate",dict(valid[0])),("future",{"root":"future","t":x["cutoff"]-1,"receipt":x["cutoff"]+1,"value":999,"clock_ok":True}),("clock",{"root":"clock","t":x["cutoff"]-1,"receipt":x["cutoff"],"value":999,"clock_ok":False})]:
        z=copy.deepcopy(x);z["rows"].append(r);checks[label]=route(z,models,threshold,"osiris_directed_return")==base
    z=copy.deepcopy(x);z["rows"].append(dict(valid[0],value=999))
    checks["conflict"]=all(r["root"]!=valid[0]["root"] for r in b.admit(z["rows"],x["cutoff"]))
    checks["hidden_fields"]=route(dict(x,gold=999,kind="fake",family=-1),models,threshold,"osiris_directed_return")==base
    checks["lazy_and_matched"]=all(results[k]["scores"]["osiris_directed_return"]["work"]==results[k]["scores"]["osiris_directed_flat"]["work"] and results[k]["scores"]["osiris_directed_return"]["work"]["leaves"]<4*600 for k in results)
    checks["historical_receipt_cutoff"]=all(not p or all(r["receipt"]<=pre[-1]["t"] for r in p) for row in fresh for rr,p,hh,kk in [prep(c.public(row))] for pre in [rr[:-len(hh)] if hh else rr])
    checks["r6c_exact_replay"]=abs(results["replay"]["scores"]["r6c_flat"]["mae"]-.5039470396844904)<1e-10 and abs(results["replay"]["scores"]["r6c_pyramid"]["mae"]-.50432622306814)<1e-10
    old=b.main();checks["r6_r6b_regression"]=all(old["checks"].values()) and abs(old["scores"]["axle_full"]["mae"]-.5364840822041415)<1e-8
    assert all(checks.values()),checks
    s=results["fresh"]["scores"];a=s["osiris_directed_return"];f=s["new_full_flat"]
    gates={"noninferiority":results["fresh"]["paired_vs_r6c_flat"]["percentile95"][1]<=.02,
           "grid_savings":a["work"]["grid_fits"]<=.8*f["work"]["grid_fits"],
           "unseen":a["unseen_mae"]<=s["r6c_flat"]["unseen_mae"]+.02}
    return {"id":"TACHYON_R6D_OSIRIS_DIRECTED_RETURN","status":"SYNTHETIC_ONLY__PRODUCTION_HOLD","train":len(tr),"validation":len(val),"calibration":len(cal),"replay":len(replay),"fresh":len(fresh),"threshold":threshold,"selection":selection,"results":results,"checks":checks,"gates":gates,"router_weights":models,"limits":["New family seeds, same authored generator, not independent external data.","Historical replay disclosed; no test tuning. Historical slices correlated and route trained on familiar waveforms.","Directed flat and return same selected experts; return uses different historical weighting, not full canonical 5D or physical inversion.","Grid fits approximate dominant work; wall time single runner; no production changes."]}

if __name__=="__main__":print(json.dumps(main(),indent=2,sort_keys=True))
