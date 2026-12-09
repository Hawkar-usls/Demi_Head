"""R1.3 inherited cyclic fatigue experiment. Fixed matched peak; causal online predictor.
No external effects or automatic production admission."""
import argparse, json, math, os, pathlib, random, resource, sys, time
from spawnch_poroelastic_r11 import SOURCE, CONFIG, RSS, canon, sha, require, relaxation, task_for, current_rss
from spawnch_memory_model_r13 import feature,inference,update,seed,fatigue,admission
FLOOR=128
INITIAL=4096
CAP=4096
CYCLES=3
WALL=90
PARENT_MANIFEST="d2a965b369f281e19828c692bffc7b5993b48dbf67a461cb5f203588cca21233"
PARENT_RUN=48283013398
PARENT_REPORT="934fec8265fefe1a385ca664b57ca01dff145de3f66387ec2f00cd3207a87754"
def next_peak(peak,quality,pressure,rss,rate,remaining):
    require(FLOOR<=peak<=CAP and 0<=quality<=1 and pressure>=0 and rss>=0 and rate>=0,"metrics")
    if quality<.99 or pressure>.08 or rss>RSS*.6 or rate>.0015:
        return max(FLOOR,peak//2),"CONTRACT_LIMIT"
    proposed=min(CAP,peak+max(FLOOR,peak//2))
    # Conservative remaining-work estimate; includes checkpoint overhead.
    if remaining<max(8.,proposed*max(rate,.0005)*8):
        return peak,"HOLD_TIME"
    return proposed,"EXPAND" if proposed>peak else "HOLD_EXAM_CAP"
def predict(n,history):
    require(n>0 and history,"forecast history")
    rates=[r["solver_seconds"]/r["active"] for r in history[-4:]]
    ewma=rates[0]
    for rate in rates[1:]:ewma=.55*ewma+.45*rate
    return {"predicted_solver_seconds":n*ewma,"last_rate_baseline_seconds":n*rates[-1],
            "observations":len(rates),"target_active":n}
def load_parent(root):
    manifest_raw=(root/"population-manifest.json").read_bytes()
    require(sha(manifest_raw)==PARENT_MANIFEST,"parent manifest digest")
    rows=json.loads(manifest_raw)
    require(len(rows)==INITIAL and [r["index"] for r in rows]==list(range(INITIAL)),"manifest population")
    require(len({r["id"] for r in rows})==INITIAL,"duplicate parent UUID")
    report=json.loads((root/"elastic-report.json").read_bytes())
    h=report.pop("receipt_sha256")
    require(sha(canon(report))==h==PARENT_REPORT,"parent report")
    require(report["manifest_sha256"]==PARENT_MANIFEST and report["status"]=="PASS_ADAPTIVE_REFERENCE","parent admission")
    parked={};ids={}
    for row in rows:
        i=row["index"];p=root/"parked"/f"{i}.json";raw=p.read_bytes()
        require(sha(raw)==row["sha256"] and json.loads(raw)["fields"]["id"]==row["id"],"parent state integrity")
        parked[i]=(p,row["sha256"]);ids[i]=row["id"]
    return parked,ids,report["rows"]
def run(source,parent,out):
    sys.path.insert(0,str(source/"research/ancestral"))
    from native_agent_continuity_r11 import JanusAgent,capture,wake,canonical
    parked,ids,history=load_parent(parent)
    original_ids=dict(ids);active={};rows=[];cycles=[];births=restores=drains=0
    weights=seed(history);initial_weights=list(weights);journal=[];journal_head=PARENT_REPORT
    archive=out/"parked";archive.mkdir(parents=True,exist_ok=False)
    start=time.monotonic();pressure=0.;peak=INITIAL
    random.seed(1313)
    def guard():
        require(time.monotonic()-start<WALL and current_rss()<RSS,"bounded resource guard")
    def park(i):
        nonlocal drains
        a=active.pop(i);raw=canonical(capture(a));p=archive/f"{i}.json"
        p.write_bytes(raw);parked[i]=(p,sha(raw));drains+=1
    def activate(i):
        nonlocal births,restores
        if i in parked:
            p,h=parked.pop(i);raw=p.read_bytes();require(sha(raw)==h,"checkpoint digest")
            old=JanusAgent.__init__
            def deny(*a,**k):raise AssertionError("constructor on restore")
            JanusAgent.__init__=deny
            try:a=wake(json.loads(raw))
            finally:JanusAgent.__init__=old
            require(canonical(capture(a))==raw and a.id==ids[i],"exact restore")
            restores+=1
        else:
            require(i not in ids,"lost identity")
            raise ValueError("birth forbidden in inherited fatigue exam")
        active[i]=a
    step=0
    for cycle in range(1,CYCLES+1):
        mid=max(FLOOR,peak//2)
        seq=[("EXPAND",FLOOR),("EXPAND",mid),("EXPAND",peak),("CONTRACT",mid),("CONTRACT",FLOOR)]
        # deduplicate adjacent equal stages when amplitude becomes small
        actual=[]
        for phase,n in seq:
            if actual and actual[-1][1]==n:continue
            actual.append((phase,n))
        peakrow=None
        for phase,n in actual:
            guard()
            forecast=predict(n,history+rows);features=feature(n,phase,history+rows)
            forecast.update(cycle=cycle,phase=phase,step=step,learned_seconds=inference(weights,features,n),weights_sha256=sha(canon(weights)))
            fh=sha(canon(forecast))
            print("SPAWNCH_R13_FORECAST",json.dumps({"sha256":fh,**forecast}),flush=True)
            pre=(births,restores,drains);t0=time.monotonic()
            for i in sorted(active,reverse=True):
                if i>=n:park(i)
            for i in range(n):
                if i not in active:guard();activate(i)
            require(len(active)==n and len(active)+len(parked)==len(ids) and len(set(ids.values()))==len(ids),"population conservation")
            valid=false=0;t=time.monotonic()
            for i,a in active.items():
                guard();task=task_for(i,200+step);ok,ans,_=a.solve_np_task(task,timeout=.004)
                good=bool(ans) and len(ans)==6 and all(any(ans[v-1]!=neg for v,neg in cl) for cl in task.clauses)
                a.train_reward(float(good));valid+=int(good);false+=int(bool(ok) and not good)
            elapsed=time.monotonic()-t;require(false==0,"false SAT claim")
            rss=current_rss();r=relaxation(n,CAP,rss,elapsed,n,pressure)
            guard();require(time.monotonic()-start+r["cooldown_seconds"]<WALL,"cooldown guard")
            t=time.monotonic();time.sleep(r["cooldown_seconds"]);cd=time.monotonic()-t
            pressure=r["pressure_before"]*math.exp(-cd/r["tau_seconds"])
            row={"cycle":cycle,"phase":phase,"active":n,"parked":len(parked),"births":births-pre[0],
              "restores":restores-pre[1],"drains":drains-pre[2],"valid_sat":valid,"false_sat":false,
              "solver_seconds":elapsed,"step_seconds":time.monotonic()-t0,"rss_kib":rss,
              "cooldown_seconds":cd,"pressure_after":pressure,"forecast":forecast,"forecast_sha256":fh,
              "forecast_error_seconds":abs(elapsed-forecast["predicted_solver_seconds"]),
              "baseline_error_seconds":abs(elapsed-forecast["last_rate_baseline_seconds"]),
              "learned_error_seconds":abs(elapsed-forecast["learned_seconds"])}
            weights=update(weights,features,n,elapsed)
            row["post_update_weights_sha256"]=sha(canon(weights))
            event={"parent_sha256":journal_head,"row":row};journal_head=sha(canon(event));journal.append(dict(event,sha256=journal_head))
            rows.append(row);step+=1
            print("SPAWNCH_R13_PULSE",json.dumps(row),flush=True)
            if phase=="EXPAND" and n==peak:peakrow=row
        require(peakrow is not None,"peak observation")
        quality=min(r["valid_sat"]/r["active"] for r in rows if r["cycle"]==cycle)
        # Use worst post-relaxation pressure and RSS within cycle, not just the floor.
        cycle_rows=[r for r in rows if r["cycle"]==cycle]
        proposed,reason=next_peak(peak,quality,max(r["pressure_after"] for r in cycle_rows),
             max(r["rss_kib"] for r in cycle_rows),peakrow["solver_seconds"]/peak,WALL-(time.monotonic()-start))
        cycles.append({"cycle":cycle,"tested_peak":peak,"next_peak":proposed,"reason":reason,"quality":quality})
        print("SPAWNCH_R13_DECISION",json.dumps(cycles[-1]),flush=True)
        peak=CAP
        if reason=="CONTRACT_LIMIT":raise ValueError("ANARCHY reference threshold: matched pulse exam stopped")
    for i in list(active):park(i)
    require(births==0 and ids==original_ids,"inherited UUID loss")
    # Copy inherited checkpoints not activated in this run; keep parent immutable.
    manifest=[]
    for i in sorted(ids):
        p,h=parked[i];raw=p.read_bytes();require(sha(raw)==h,"final digest")
        (archive/f"{i}.json").write_bytes(raw)
        manifest.append({"index":i,"id":ids[i],"sha256":h})
    require(len(manifest)==len(ids)==len(set(ids.values())),"final census")
    (out/"population-manifest.json").write_bytes(canon(manifest))
    result={"status":"PASS_ELASTIC_MEMORY_REFERENCE","parent_run":PARENT_RUN,"inherited_agents":INITIAL,
      "inherited_uuid_retention":INITIAL,"new_agents":births,"restores":restores,"drains_including_final":drains,
      "population":len(ids),"cycles":cycles,"rows":rows,"experience_updates":sum(r["active"] for r in rows),
      "forecast_mae_seconds":sum(r["forecast_error_seconds"] for r in rows)/len(rows),
      "baseline_mae_seconds":sum(r["baseline_error_seconds"] for r in rows)/len(rows),
      "forecast_scope":"local learned predictor and EWMA; native TACHYON not wired","max_tested_active":max(r["active"] for r in rows),
      "manifest_sha256":sha(canon(manifest)),"elapsed_seconds":time.monotonic()-start,"neural_weight_updates":0,
      "absolute_limit_reached":False,"automatic_budget_change":False,"production_admission":"HOLD","gs_delta":0,"p_vs_np":"OPEN"}
    result["fatigue"]=fatigue(rows)
    result["predictor_admission"]=admission([r["learned_error_seconds"] for r in rows],[r["baseline_error_seconds"] for r in rows])
    result["trained_parameters"]=len(weights);result["historical_gradient_updates"]=16*(len(history)-1)
    result["online_gradient_updates"]=len(rows);result["journal_head"]=journal_head
    memory={"schema":"janus.spawnch.elastic_memory.r13","parent_report_sha256":PARENT_REPORT,
       "prior_rows":history,"journal":journal,"journal_head":journal_head,"initial_weights":initial_weights,
       "candidate_weights":weights,"predictor_admission":result["predictor_admission"],"fatigue":result["fatigue"]}
    memory["sha256"]=sha(canon(memory));(out/"elastic-memory.json").write_bytes(canon(memory))
    result["memory_sha256"]=memory["sha256"];result["receipt_sha256"]=sha(canon(result))
    (out/"elastic-memory-report.json").write_bytes(canon(result))
    print("SPAWNCH_R13_RESULT",json.dumps({k:v for k,v in result.items() if k!="rows"}),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--parent",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);run(a.source.resolve(),a.parent.resolve(),a.out.resolve())
if __name__=="__main__":main()
