"""R1.8 conservative curiosity after failed R1.7. Actual original policy APIs.
Local optimizer-step budget, not provider quota; no production authorization.
"""
import argparse
import itertools
import json
import math
import os
import sys
import time
from pathlib import Path
import blueprint_visual_autodidact as va
import blueprint_visual_discovery as vd
import blueprint_predictive_visual as pv
import blueprint_visual_learning as vl

PARENT=vd.R14_SHA
R17_HEAD="ec4ade7d526570d77ac7ffefefbb7db1e84fa31a"
R17_PRE="61b5f1ff99fa4d5df370f0f922bb7133ab55da46b907e1bdf2b741e0e123534b"
PINS={"key":"26787209bf1a717c9e4ccd1d086b1f65364d55bd","rowan":"078844f55ab093ed26708e9fb4713d2fd0492d87","flow":"37046a1cf826a5b41d52069890929fc1f3696670","akinator":"e401f66a2ecece8def6aabf021720d0fa326706e","tachyon":pv.TACHYON_PIN}
TOTAL=40
BLOCKS=4
RESERVE=TOTAL*15//100

def modules(a):
    for p in (a.key,a.flow,a.flow/"tools",a.rowan/"tools",a.akinator):sys.path.insert(0,str(p.resolve()))
    from tools.key_resource_immunity import request_plan
    from tools.beacon_external_receiver import seal,check
    from tools.flow_r22_adaptive import reserve_policy,envelope
    from scavenger_r21_atlas import QuotaLedger,Hold
    import akinator_universal as ak
    return request_plan,seal,check,reserve_policy,envelope,QuotaLedger,Hold,ak

def history(a):
    p=json.loads((a.r17_pre/"precommit.json").read_text())
    r=json.loads((a.r17_set/"settlement.json").read_text())
    assert p["source_commit"]==r["source_commit"]==R17_HEAD and str(p["run_id"])==str(r["run_id"])=="48525791000"
    assert va.sha(a.r17_pre/"precommit.json")==r["precommit_sha256"]==R17_PRE
    assert va.sha(a.r17_pre/"calibration.json")==p["calibration_sha256"]
    assert r["decision"]=="HOLD_NO_PREDICTIVE_ADVANTAGE" and r["parent_sha256"]==PARENT
    c=json.loads((a.r17_pre/"calibration.json").read_text());s=r["settlements"]
    assert len(c)==54 and len(s)==12
    pos=sum(x["gain"]>0 for x in c);neg=sum(x["gain"]<0 for x in c)
    risk=sum(any(x["retention_losses"].values()) for x in s)
    assert (pos,neg,risk)==(2,1,11)
    assert all(x["gain"]==0 for x in s)
    return {"calibration_positive":pos,"calibration_negative":neg,"calibration_zero":len(c)-pos-neg,
            "future_regression_count":risk,"future_count":len(s),"future_positive_count":0,
            "tachyon_mae":r["metrics"]["mae"]["tachyon"],"zero_mae":r["metrics"]["mae"]["zero"],
            "scope":"historical descriptive frequencies, not calibrated future probabilities"},s

def candidates():
    return [[{"id":f"r18-{i}-{f}","family":f,"depth":2+i%2,"seed":2101+100*i+7*j,"steps":1}
             for j,f in enumerate(("left_chain","right_chain","mixed"))] for i in range(BLOCKS)]

def devdiag(t,parent):
    # Only development split is evaluated at plan time; no final scores consumed.
    g=pv.graph_spec(t["family"],t["depth"],t["seed"]+1000)
    d=va.unique_subset(va.rows([g]),16,t["seed"]+1)
    return vd.diagnostic(parent,d)

def make_plan(a,parent,Engine,mods):
    request,seal,check,reserve_policy,envelope,Ledger,Hold,ak=mods
    hist,settled=history(a)
    req=request("member:guardian_cortex","training","blueprint-r18")
    assert check(req)["catalog_member"] and req["paid_budget"]==0 and not req["execution_authority"]
    engine=pv.engine_instance(Engine,a.out/"unused.joblib")
    assert engine.predict_outcome({}) is None
    # Rejected R1.7 model stays quarantined; historical zero-gain control is a baseline, not a new predictor.
    old=[{"cost":x["steps"],"useful":int(x["safe_gain"]>0),"status":"FINALIZED"} for x in settled]
    observations={"local_cpu_shadow":{"availability":"OBSERVED","quota":TOTAL,"free_confirmed":True,"authorized":True,"drained":True,"in_flight":0}}
    # 'quota' is an authored local optimizer cap, not a provider quota measurement.
    spent=0;decisions=[]
    for epoch,block in enumerate(candidates()):
        diag={t["id"]:devdiag(t,parent) for t in block}
        ranked=sorted(block,key=lambda t:(-diag[t["id"]]["error_rate"],diag[t["id"]]["mean_abs_margin"],t["id"]))
        winner=ranked[0]["id"]
        ids=[t["id"] for t in block]
        inquiry=ak.Inquiry(ids,3,"MONKEY_PATCHER",["local_development"])
        questions=[ak.Question(k,"local_development",frozenset([k]),1) for k in ids]
        while len(inquiry.remaining)>1:
            event=inquiry.propose(questions);assert event
            qid=event["payload"]["question"];answer=(qid==winner)
            receipt={"question":qid,"development_ranking":ranked[0]["id"],"diagnostics":diag}
            inquiry.observe(answer,receipt,lambda q,b,r:r["question"]==q.id and r["development_ranking"]==winner and b==(q.id==winner))
        assert inquiry.result()["remaining"]==[winner]
        f=reserve_policy(epoch,BLOCKS,TOTAL,spent,old,observations)
        cap=min(f["cap"],envelope(epoch,BLOCKS,TOTAL)-spent,RESERVE-spent)
        # Bounded curiosity only; no exploitation from failed neural predictor.
        selected=ranked[0] if cap>=1 and diag[winner]["error_rate"]>0 else None
        if selected:spent+=selected["steps"]
        decisions.append({"epoch":epoch,"diagnostics":diag,"inquiry":inquiry.result(),"flow":f,"curiosity_cap":cap,
                          "adaptive":selected,"fixed":block[0],"status":"CURIOSITY" if selected else "WAIT",
                          "forecast":{"tachyon":None,"historical_zero_gain_baseline":0,"regression_frequency":hist["future_regression_count"]/hist["future_count"]}})
    assert spent<=RESERVE and BLOCKS<=RESERVE
    return seal({"schema":"janus.blueprint.curiosity_homeostasis.r18.plan.v1","run_id":os.environ["GITHUB_RUN_ID"],
                 "source_commit":os.environ["SOURCE_HEAD"],"parent_sha256":PARENT,"pins":PINS,
                 "history":hist,"key_request":req,"budget":{"units":"local optimizer steps","total":TOTAL,"curiosity_reserve":RESERVE,"adaptive_steps":spent,"fixed_steps":BLOCKS,"paid_budget":0},
                 "decisions":decisions,"scope":"bounded synthetic graph proxies; separate prospective settlement; no provider use or execution authority"})

def plan(a):
    a.out.mkdir(parents=True,exist_ok=True)
    protect,replay,mem,Engine,parent=pv.prepare(a)
    mods=modules(a)
    start=time.process_time()
    p=make_plan(a,parent,Engine,mods)
    va.write(a.out/"plan.json",p)
    va.write(a.out/"plan_cost.json",{"cpu_seconds":time.process_time()-start,"scope":"diagnostic and planning CPU, shared by both policies"})
    print("R18_PLAN",json.dumps({"sha256":p["sha256"],"budget":p["budget"],"modes":[x["status"] for x in p["decisions"]],"tachyon":"HOLD"}))

def settle(a):
    protect,replay,mem,Engine,parent=pv.prepare(a)
    mods=modules(a);request,seal,check,rp,envelope,Ledger,Hold,ak=mods
    saved=json.loads((a.out/"plan.json").read_text())
    assert check(saved) and saved==make_plan(a,parent,Engine,mods)
    base=vd.score(parent,protect)
    ledger=Ledger(a.out/"rowan.sqlite")
    for arm in ("adaptive","fixed"):
        ledger.observe(arm,RESERVE,1,100,100,saved["sha256"],reviewed=True)
    rows=[]
    # Prospective trials; each starts from identical frozen R1.4 weights.
    for d in saved["decisions"]:
        for arm in ("adaptive","fixed"):
            t=d[arm]
            if t is None:continue
            rid=f"{arm}-{t['id']}"
            reservation=ledger.reserve(rid,{arm:t["steps"]},2)
            assert not reservation["execution_authority"]
            try:ledger.reserve(rid,{arm:t["steps"]},2)
            except Hold:pass
            else:raise AssertionError("duplicate accepted")
            start=time.process_time()
            x=pv.trial(a,t,replay,parent,protect,base)
            assert va.sha(a.r16/"selected.pt")==PARENT
            rows.append({"arm":arm,"task":t,"reservation":reservation,"result":x,"cpu_seconds":time.process_time()-start})
    metrics={}
    for arm in ("adaptive","fixed"):
        group=[r for r in rows if r["arm"]==arm]
        cost=sum(x["task"]["steps"] for x in group)
        cpu=sum(x["cpu_seconds"] for x in group)
        gain=sum(max(0,x["result"]["safe_gain"]) for x in group)
        risk=sum(any(x["result"]["retention_losses"].values()) for x in group)
        assert ledger.inspect(arm,2)["remaining"]==RESERVE-cost
        metrics[arm]={"trials":len(group),"optimizer_steps":cost,"trial_cpu_seconds":cpu,
                      "safe_positive_gain":gain,"raw_gain":sum(x["result"]["gain"] for x in group),
                      "regression_trials":risk,"gain_per_step":gain/cost if cost else None,"gain_per_cpu_second":gain/cpu if cpu else None}
    metrics["no_update"]={"trials":0,"optimizer_steps":0,"safe_positive_gain":0,"regression_trials":0,"gain_per_step":None,"gain_per_cpu_second":None}
    # No candidate checkpoints are promoted: this experiment tests allocation only.
    a18,f18=metrics["adaptive"],metrics["fixed"]
    signal=a18["safe_positive_gain"]>0 and a18["regression_trials"]==0 and (a18["gain_per_step"] or 0)>(f18["gain_per_step"] or 0)
    result=seal({"schema":"janus.blueprint.curiosity_homeostasis.r18.result.v1","plan_sha256":saved["sha256"],
                 "source_commit":saved["source_commit"],"run_id":saved["run_id"],"metrics":metrics,"trials":rows,
                 "plan_cost":json.loads((a.out/"plan_cost.json").read_text()),"selected_parent_sha256":PARENT,
                 "decision":"SHADOW_ALLOCATION_SIGNAL" if signal else "HOLD_NO_SAFE_EFFICIENCY_ADVANTAGE",
                 "production_admission":False,"paid_calls":0,"gs_delta":0,
                 "scope":"same budget cap, not matched realized compute; measured proxy gains on synthetic graphs; no live ROWAN global quota or native UE"})
    raw={"source":{"repository":"Hawkar-usls/Demi_Head","commit":saved["source_commit"],"path":"plan.json","blob":mem.gitblob((a.out/"plan.json").read_bytes())},
         "run":saved["run_id"],"scope":"PROSPECTIVE_COST_AWARE_CURIOSITY_SHADOW","method":"FLOW_ROWAN_AKINATOR_CONSERVATIVE_ALLOCATION",
         "skill":"safe_learning_resource_efficiency","model_family":"GNN16","parent":PARENT,"candidate":PARENT,
         "measurements":metrics,"cost":mem.costs(optimizer_updates=sum(x["task"]["steps"] for x in rows)),
         "decision":"HOLD","decision_reason":"no new weight admission; bounded allocation diagnostic"}
    journal,added=mem.append([],raw);assert added and mem.verify_chain(journal)
    va.write(a.out/"journal.json",journal);va.write(a.out/"settlement.json",result)
    print("R18_SETTLED",json.dumps({"metrics":metrics,"decision":result["decision"],"parent_unchanged":True}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["plan","settle"])
    for k in ("prior","r12","r13","r16","r17-pre","r17-set","catalog","journal","ego","tachyon","key","rowan","flow","akinator","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();(plan if a.mode=="plan" else settle)(a)
