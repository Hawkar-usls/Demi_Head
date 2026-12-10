"""R1.7: train the original TachyonEngine on measured graph-update effects.
Synthetic graph tasks, real optimizer interventions. Forecasts sealed before settlement.
"""
import argparse
import itertools
import json
import math
import os
import random
import statistics
import sys
import time
from pathlib import Path
import torch
import blueprint_visual_learning as vl
import blueprint_visual_autodidact as va
import blueprint_visual_discovery as vd
import blueprint_generative_curiosity as vc

PARENT=vd.R14_SHA
TACHYON_PIN="6e9ae702d1ab56a5e3c4b95f2112203b147ea827"
R16_HEAD="4473bc1643293a50919a16a1754dd05f05faba65"

def specs():
    train=[{"id":f"cal-{f}-{depth}-{seed}-{steps}","family":f,"depth":depth,"seed":seed,"steps":steps}
           for f,depth,seed,steps in itertools.product(vd.FAMILIES,(2,3),(701,702,703),(1,3,6))]
    test=[{"id":f"future-{depth}-{seed}-{steps}","family":"mixed","depth":depth,"seed":seed,"steps":steps}
          for depth,seed,steps in itertools.product((2,3),(901,902),(1,3,6))]
    assert len(train)==54 and len(test)==12
    return {"train":train,"future":test,"scope":"disjoint seed and mixed-composition family; correlated arms within seeds"}

def graph_spec(f,d,s):
    if f!="mixed":return vd.spec(f,d,s)
    # Held family combines left and right chains; independent of calibration topology.
    return [f"root{s}",vd.spec("left_chain",d-1,s+10000),vd.spec("right_chain",d-1,s+20000)]

def rowsets(t):
    f,d,s=t["family"],t["depth"],t["seed"]
    sets=[va.rows([graph_spec(f,d,s+off)]) for off in (0,1000,2000)]
    assert all(sets)
    return [va.unique_subset(r,16,s+i) for i,r in enumerate(sets)]

def features(t,parent,dev):
    diagnostic=vd.diagnostic(parent,dev)
    return {"importance":diagnostic["error_rate"],"prompt_len":len(dev[0][0][0]["nodes"]),
            "steps":t["steps"],"seed_mod":0,"cpu":0,"ram":0,"gpu":0,
            "event_type":"DEFAULT","style":"default"}

def prepare(a):
    vl.seed()
    protect,replay,mem=vd.setup(a)
    p=json.loads((a.r16/"report.json").read_text())
    assert p["source_commit"]==R16_HEAD and p["decision"]=="HOLD_PARENT_RETAINED"
    assert va.sha(a.r16/"selected.pt")==p["selected_sha256"]==PARENT
    bank=vd.materialize(vd.build_manifest())
    protect["r15"]=sum([bank[f]["final"] for f in vd.FAMILIES],[])
    d=json.loads((a.r16/"discovery.json").read_text())
    protect["r16"]=va.rows([d["macros"][k]["spec"] for k in ("XOR","NOT_A")])
    assert len(protect["r16"])==24
    sys.path.insert(0,str(a.tachyon.resolve()))
    from tachyon_engine import TachyonEngine
    parent=va.load(a.r16/"selected.pt")
    return protect,replay,mem,TachyonEngine,parent

def trial(a,t,replay,parent,protect=None,baseline=None):
    tr,dev,exam=rowsets(t)
    feat=features(t,parent,dev)
    before=vl.assess(parent,exam)
    model=va.load(a.r16/"selected.pt")
    opt=torch.optim.AdamW(model.parameters(),lr=0.001)
    start=time.monotonic()
    for step in range(t["steps"]):
        batch=va.unique_subset(tr,8,step)+va.unique_subset(replay,4,step+100)
        opt.zero_grad()
        loss=torch.stack([torch.nn.functional.cross_entropy(vl.scores(model,row).unsqueeze(0),torch.tensor([row[-1]])) for row in batch]).mean()
        loss.backward();opt.step()
    after=vl.assess(model,exam)
    gain=(after["correct"]-before["correct"])/before["total"]
    out={"id":t["id"],"features":feat,"before":before,"after":after,"gain":gain,
         "steps":t["steps"],"seconds":time.monotonic()-start,
         "changed_parameters":sum(int((v!=parent.state_dict()[k]).sum()) for k,v in model.state_dict().items())}
    assert out["changed_parameters"]>0
    if protect is not None:
        out["retention_losses"]=vd.losses(baseline,vd.score(model,protect))
        out["safe_gain"]=gain if not any(out["retention_losses"].values()) and va.lost(before,after)==0 else 0.0
    return out

def engine_instance(Engine,path):
    e=Engine.__new__(Engine)
    e.dataset=[];e.trained=False;e.model=None;e.model_path=str(path)
    assert e.predict_outcome({}) is None
    return e

def train(a):
    protect,replay,mem,Engine,parent=prepare(a)
    a.out.mkdir(parents=True,exist_ok=True)
    m=specs();va.write(a.out/"manifest.json",m)
    observations=[trial(a,t,replay,parent) for t in m["train"]]
    va.write(a.out/"calibration.json",observations)
    engine=engine_instance(Engine,a.out/"tachyon.joblib")
    for x in observations:
        engine.add_sample(x["features"],{"quality":x["after"]["correct"]/x["after"]["total"],"time":x["seconds"],"size":0,"score":x["gain"]})
    assert engine.train() and engine.trained
    mean=statistics.mean(x["gain"] for x in observations)
    # The future optimizer trials have not yet run. Feature extraction uses only the dev cohort.
    forecasts=[]
    for t in m["future"]:
        _,dev,_=rowsets(t)
        f=features(t,parent,dev)
        y=engine.predict_outcome(f)
        assert y is not None and math.isfinite(y["score"])
        forecasts.append({"id":t["id"],"features":f,"tachyon":y["score"],"mean":mean,"zero":0.0})
    pre={"schema":"janus.blueprint.tachyon.r17.precommit.v1","run_id":os.environ["GITHUB_RUN_ID"],
         "source_commit":os.environ["SOURCE_HEAD"],"parent_sha256":PARENT,
         "tachyon_source_sha256":va.sha(a.tachyon/"tachyon_engine.py"),"tachyon_pin":TACHYON_PIN,
         "model_sha256":va.sha(a.out/"tachyon.joblib"),"calibration_sha256":va.sha(a.out/"calibration.json"),
         "manifest_sha256":va.sha(a.out/"manifest.json"),"forecasts":forecasts,
         "historical_scope":"R1.4 positive and R1.5 negative and R1.6 no-update evidence retained; aggregate historical runs lack compatible per-trial features and are not fabricated as training rows",
         "feature_mapping":{"importance":"development error rate","prompt_len":"graph node count","steps":"planned optimizer steps","other":"constant, no unavailable telemetry imputed as measurement"}}
    va.write(a.out/"precommit.json",pre)
    print("R17_PRECOMMIT",json.dumps({"calibration":len(observations),"positive":sum(x["gain"]>0 for x in observations),"negative":sum(x["gain"]<0 for x in observations),"zero":sum(x["gain"]==0 for x in observations),"future":len(forecasts),"sha256":va.sha(a.out/"precommit.json")}))

def settle(a):
    protect,replay,mem,Engine,parent=prepare(a)
    p=json.loads((a.out/"precommit.json").read_text())
    m=specs()
    assert m==json.loads((a.out/"manifest.json").read_text())
    for file,k in (("manifest.json","manifest_sha256"),("calibration.json","calibration_sha256"),("tachyon.joblib","model_sha256")):
        assert va.sha(a.out/file)==p[k]
    assert p["parent_sha256"]==PARENT and p["run_id"]==os.environ["GITHUB_RUN_ID"] and p["source_commit"]==os.environ["SOURCE_HEAD"]
    assert p["tachyon_source_sha256"]==va.sha(a.tachyon/"tachyon_engine.py")
    calibration=json.loads((a.out/"calibration.json").read_text())
    assert len(calibration)==54 and [x["id"] for x in calibration]==[t["id"] for t in m["train"]]
    engine=engine_instance(Engine,a.out/"tachyon.joblib")
    # Same-workflow artifact, SHA-bound, no externally supplied model file.
    engine.load_model();assert engine.trained
    baseline=vd.score(parent,protect)
    results=[]
    for t,f in zip(m["future"],p["forecasts"]):
        assert t["id"]==f["id"]
        _,dev,_=rowsets(t)
        assert features(t,parent,dev)==f["features"]
        assert abs(engine.predict_outcome(f["features"])["score"]-f["tachyon"])<1e-10
        x=trial(a,t,replay,parent,protect,baseline)
        assert x["features"]==f["features"]
        results.append({**x,"forecast":f})
    def mae(key):return statistics.mean(abs(x["forecast"][key]-x["gain"]) for x in results)
    # Policy evaluation is retrospective replay of a previously frozen prediction, no actual deployment.
    def policy(key):return sum(x["safe_gain"] for x in results if x["forecast"][key]>0 and x["safe_gain"]>0)
    # Also charge negative unprotected outcomes rather than silently discarding them.
    def raw_policy(key):return sum(x["gain"] for x in results if x["forecast"][key]>0)
    metrics={"mae":{k:mae(k) for k in ("tachyon","mean","zero")},
             "raw_selected_gain":{k:raw_policy(k) for k in ("tachyon","mean","zero")},
             "safe_positive_opportunity":{k:policy(k) for k in ("tachyon","mean","zero")},
             "positive":sum(x["gain"]>0 for x in results),"negative":sum(x["gain"]<0 for x in results),
             "zero":sum(x["gain"]==0 for x in results),
             "retention_violation_trials":sum(any(x["retention_losses"].values()) for x in results)}
    passed=metrics["mae"]["tachyon"]<min(metrics["mae"]["mean"],metrics["mae"]["zero"]) and metrics["raw_selected_gain"]["tachyon"]>max(metrics["raw_selected_gain"]["mean"],0)
    report={"schema":"janus.blueprint.tachyon.r17.result.v1","source_commit":p["source_commit"],"run_id":p["run_id"],
            "precommit_sha256":va.sha(a.out/"precommit.json"),"model_sha256":p["model_sha256"],"parent_sha256":PARENT,
            "metrics":metrics,"settlements":results,"calibration_count":54,"future_count":12,
            "decision":"SHADOW_FORECAST_SIGNAL" if passed else "HOLD_NO_PREDICTIVE_ADVANTAGE",
            "native_editor":False,"production_admission":False,"gs_delta":0}
    assert va.sha(a.r16/"selected.pt")==PARENT
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":p["source_commit"],"path":"precommit.json","blob":mem.gitblob((a.out/"precommit.json").read_bytes())},
         "run":p["run_id"],"scope":"PROSPECTIVE_SYNTHETIC_GRAPH_UPDATE_TRIALS","method":"ORIGINAL_TACHYON_MLP",
         "skill":"learning_gain_prediction","model_family":"TachyonEngine MultiOutputRegressor",
         "parent":PARENT,"candidate":p["model_sha256"],"measurements":metrics,
         "cost":mem.costs(optimizer_updates=sum(t["steps"] for t in m["train"]+m["future"])),
         "decision":"SHADOW_CONFIRMED" if passed else "HOLD","decision_reason":"fresh same-owner future trials; not native production"}
    j,added=mem.append([],raw);assert added and mem.verify_chain(j)
    va.write(a.out/"journal.json",j);va.write(a.out/"settlement.json",report)
    print("R17_SETTLED",json.dumps({"metrics":metrics,"decision":report["decision"],"parent_unchanged":True},sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["train","settle"])
    for k in ("prior","r12","r13","r16","catalog","journal","ego","tachyon","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();(train if a.mode=="train" else settle)(a)
