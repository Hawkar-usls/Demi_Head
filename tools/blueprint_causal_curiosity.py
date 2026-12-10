"""R1.9 three-outcome predictive gate; R2.0 remains gated.
All labels from paired executed graph trials; no imputed retention.
"""
import argparse,itertools,json,math,os,sys,time,statistics,random
from pathlib import Path
import numpy as np
import blueprint_visual_autodidact as va
import blueprint_visual_discovery as vd
import blueprint_predictive_visual as pv
import blueprint_curiosity_homeostasis as home
import blueprint_visual_learning as vl

CLASSES=("GAIN","NEUTRAL","REGRESSION")
R18_HEAD="1fa7694073229bc0f97359b0bc9a3a295ec3798d"
PARENT=vd.R14_SHA

def classify(x):
    assert "retention_losses" in x and "before" in x and "after" in x
    if any(x["retention_losses"].values()) or va.lost(x["before"],x["after"]) or x["gain"]<0:return "REGRESSION"
    return "GAIN" if x["gain"]>0 else "NEUTRAL"

def trials(split):
    fs=("left_chain","right_chain","balanced") if split=="cal" else ("mixed",)
    seeds=(3101,3102,3103,3104,3105,3106) if split=="cal" else (9101,9102,9103,9104,9105,9106)
    return [{"id":f"r19-{split}-{f}-{s}-{n}","family":f,"depth":2+s%2,"seed":s,"steps":n}
            for f,s,n in itertools.product(fs,seeds,(1,3))]

def prepare(a):
    protect,replay,mem,Engine,parent=pv.prepare(a)
    mods=home.modules(a)
    req,seal,check,*_=mods
    home.history(a)
    r18=check(json.loads((a.r18/"settlement.json").read_text()))
    assert r18["source_commit"]==R18_HEAD and r18["run_id"]=="48630248445" and r18["selected_parent_sha256"]==PARENT
    h=json.loads((a.r17_set/"settlement.json").read_text())
    old=[dict(x,history_id="r17-"+x["id"]) for x in h["settlements"]]+[dict(x["result"],history_id="r18-"+x["arm"]+"-"+x["task"]["id"]) for x in r18["trials"]]
    assert len(old)==17 and len({x["history_id"] for x in old})==17
    sys.path.insert(0,str(a.agape.resolve()))
    import agape_r1 as ag
    sys.path.insert(0,str(a.flow/"tools"))
    import i0_measurement_adapter as i0
    return protect,replay,mem,Engine,parent,old,ag,i0,req,seal,check

def describe(f):
    return "error rate %.3f graph nodes %d optimizer steps %d"%(f["importance"],f["prompt_len"],f["steps"])

def features(t,parent):
    # Development only, no future exam inference.
    g=pv.graph_spec(t["family"],t["depth"],t["seed"]+1000)
    d=va.unique_subset(va.rows([g]),16,t["seed"]+1)
    return pv.features(t,parent,d)

def measure(a,t,replay,parent,protect,base):
    start=time.process_time()
    r=pv.trial(a,t,replay,parent,protect,base)
    r["cpu_seconds"]=time.process_time()-start
    r["label"]=classify(r)
    return r

def distribution(rows):
    return {k:sum(classify(x)==k for x in rows) for k in CLASSES}

def forecast(engine,ag,w,features,prior):
    if not engine.trained:return {"tachyon":None,"agape":None,"prior":prior,"action":"WAIT"}
    p=engine.predict_outcome(features)
    assert p is not None
    v=[max(0.,min(1.,p[k])) for k in ("quality","time","size")]
    # Original MLP outputs use scaled time and size fields; undo those units before normalization.
    v=[v[0],max(0.,min(1.,p["time"]/10)),max(0.,min(1.,p["size"]/1000))]
    q=[x/sum(v) for x in v] if sum(v)>0 else [prior[k] for k in CLASSES]
    utility=ag.forward(w,ag.features(describe(features)))[1]
    # Fixed preregistered conservative threshold. No calibrated guarantee.
    take=q[0]>.65 and q[2]<.10 and utility>.65
    return {"tachyon":dict(zip(CLASSES,q)),"agape":utility,"prior":prior,"action":"PROBE" if take else "WAIT"}

def train(a):
    a.out.mkdir(parents=True,exist_ok=True)
    protect,replay,mem,Engine,parent,old,ag,i0,req,seal,check=prepare(a)
    baseline=vd.score(parent,protect)
    start=time.process_time()
    new=[measure(a,t,replay,parent,protect,baseline) for t in trials("cal")]
    rows=old+new;counts=distribution(rows)
    assert len(rows)==53
    prior={k:counts[k]/len(rows) for k in CLASSES}
    engine=pv.engine_instance(Engine,a.out/"tachyon.joblib")
    # Require all three outcomes with at least three examples each. Otherwise retain abstention.
    supported=min(counts.values())>=3
    w=ag.init(19)
    before=ag.digest(json.dumps(w,sort_keys=True).encode())
    if supported:
        for x in rows:
            y=[float(classify(x)==k) for k in CLASSES]
            engine.dataset.append((engine.encode_features(x["features"]),np.asarray(y+[float(classify(x)=="GAIN")])))
        assert engine.train()
        rng=random.Random(19)
        for _ in range(24):
            order=rows[:];rng.shuffle(order)
            for x in order:ag.update(w,ag.features(describe(x["features"])),float(classify(x)=="GAIN"),.02)
    va.write(a.out/"agape.json",w)
    va.write(a.out/"calibration.json",rows)
    forecast_rows=[{"task":t,"features":features(t,parent),"forecast":forecast(engine,ag,w,features(t,parent),prior)} for t in trials("future")]
    plan=req("member:guardian_cortex","training","blueprint-r19")
    assert check(plan)["paid_budget"]==0 and not plan["execution_authority"]
    teacher=req("member:guardian_cortex","code","blueprint-r20-teacher")
    assert check(teacher)["paid_budget"]==0 and not teacher["execution_authority"]
    pre=seal({"schema":"janus.blueprint.r19.freeze.v1","run_id":os.environ["GITHUB_RUN_ID"],"source_commit":os.environ["SOURCE_HEAD"],"parent_sha256":PARENT,
        "counts":counts,"historical_rows":17,"new_trials":36,"supported":supported,"model_sha256":va.sha(a.out/"tachyon.joblib") if supported else None,
        "agape_before":before,"agape_sha256":va.sha(a.out/"agape.json"),"calibration_sha256":va.sha(a.out/"calibration.json"),
        "forecasts":forecast_rows,"cpu_seconds":time.process_time()-start,"key":plan,"teacher_plan":teacher,
        "teacher_status":"HOLD_UNVERIFIED_TRANSPORT_AND_SPEND","teacher_pr":1125,"copilot_calls":0,
        "scope":"same-owner prospective paired synthetic graph intervention, not independent AIFC certification"})
    va.write(a.out/"freeze.json",pre)
    print("R19_FREEZE",json.dumps({"counts":counts,"supported":supported,"new_trials":36,"future":12,"teacher":pre["teacher_status"]}))

def settle(a):
    protect,replay,mem,Engine,parent,old,ag,i0,req,seal,check=prepare(a)
    f=check(json.loads((a.out/"freeze.json").read_text()))
    assert f["run_id"]==os.environ["GITHUB_RUN_ID"] and f["source_commit"]==os.environ["SOURCE_HEAD"] and f["parent_sha256"]==PARENT
    assert va.sha(a.out/"calibration.json")==f["calibration_sha256"] and va.sha(a.out/"agape.json")==f["agape_sha256"]
    c=json.loads((a.out/"calibration.json").read_text());assert distribution(c)==f["counts"]
    assert c[:17]==old and len(c)==53
    engine=pv.engine_instance(Engine,a.out/"tachyon.joblib")
    if f["supported"]:
        assert va.sha(a.out/"tachyon.joblib")==f["model_sha256"]
        engine.load_model();assert engine.trained
    w=json.loads((a.out/"agape.json").read_text())
    baseline=vd.score(parent,protect);results=[]
    assert [r["task"] for r in f["forecasts"]]==trials("future")
    for p in f["forecasts"]:
        t=p["task"];prior=p["forecast"]["prior"]
        assert p["features"]==features(t,parent)
        assert forecast(engine,ag,w,p["features"],prior)==p["forecast"]
        r=measure(a,t,replay,parent,protect,baseline)
        results.append({"trial":r,"forecast":p["forecast"]})
    def brier(pred,y):return sum((pred[k]-int(k==y))**2 for k in CLASSES)/3
    scores={"frequency":statistics.mean(brier(x["forecast"]["prior"],x["trial"]["label"]) for x in results),
            "always_regression":statistics.mean(brier({"GAIN":0,"NEUTRAL":0,"REGRESSION":1},x["trial"]["label"]) for x in results)}
    scores["tachyon"]=statistics.mean(brier(x["forecast"]["tachyon"],x["trial"]["label"]) for x in results) if f["supported"] else None
    chosen=[x["trial"] for x in results if x["forecast"]["action"]=="PROBE"]
    gain=sum(x["safe_gain"] for x in chosen if x["label"]=="GAIN")
    losses=sum(x["label"]=="REGRESSION" for x in chosen)
    cpu=sum(x["trial"]["cpu_seconds"] for x in results)
    metrics={"brier":scores,"test_counts":distribution([x["trial"] for x in results]),"selected":len(chosen),"safe_gain":gain,"selected_regressions":losses,
             "all_trial_cpu_seconds":cpu,"calibration_cpu_seconds":f["cpu_seconds"],"no_update_gain":0,"no_update_regression":0}
    summary={"schema":i0.INPUT_SCHEMA,"measurement_id":"blueprint-r19-"+f["run_id"],"source_bundle_sha256":va.sha(a.out/"freeze.json"),"status":"OBSERVATION_ONLY",
             "integrity_valid":True,"comparability_valid":True,"holdout_replication":False,"overlapping_views_counted_as_independent":False,"independent_replications":0,
             "exposure":{"known":False,"checked_hashes":None},"facts":{"trial_cpu":{"state":"OBSERVED","current":True,"value":cpu,"unit":"cpu_seconds"},
             "calibration_cpu":{"state":"OBSERVED","current":True,"value":f["cpu_seconds"],"unit":"cpu_seconds"}},"derived_metrics":{},"claim_flags":{k:False for k in i0.FORBIDDEN_CLAIMS}}
    receipt=i0.build_receipt(summary);assert i0.verify_receipt(summary,receipt)
    passed=f["supported"] and scores["tachyon"]<min(scores["frequency"],scores["always_regression"]) and gain>0 and losses==0
    report=seal({"schema":"janus.blueprint.r19.result.v1","source_commit":f["source_commit"],"run_id":f["run_id"],"freeze_sha256":va.sha(a.out/"freeze.json"),
                 "metrics":metrics,"results":results,"i0_summary":summary,"i0_receipt":receipt,
                 "decision":"SHADOW_SIGNAL" if passed else "HOLD_NO_SAFE_CAUSAL_ADVANTAGE","parent_sha256":PARENT,
                 "r20_status":"HOLD_TEACHER_AND_ENGINEERING_EXAM","copilot_calls":0,"production":False,"gs_delta":0})
    assert va.sha(a.r16/"selected.pt")==PARENT
    va.write(a.out/"settlement.json",report)
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":f["source_commit"],"path":"settlement.json","blob":mem.gitblob((a.out/"settlement.json").read_bytes())},
         "run":f["run_id"],"scope":"R19_PAIRED_SYNTHETIC_SHADOW","method":"THREE_OUTCOME_TACHYON_AGAPE","skill":"safe_graph_learning","model_family":"GNN16_MLP",
         "parent":PARENT,"candidate":f["model_sha256"],"measurements":metrics,"cost":mem.costs(cpu_seconds=cpu+f["cpu_seconds"]),
         "decision":"HOLD","decision_reason":"no production or independent external exam"}
    j,added=mem.append([],raw);assert added and mem.verify_chain(j);va.write(a.out/"journal.json",j)
    print("R19_SETTLED",json.dumps({"metrics":metrics,"decision":report["decision"],"r20":report["r20_status"]}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","settle"])
    for k in ("prior","r12","r13","r16","r17-pre","r17-set","r18","catalog","journal","ego","tachyon","key","rowan","flow","akinator","agape","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();(train if a.mode=="train" else settle)(a)
