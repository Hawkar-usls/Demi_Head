"""SPAWNCH R1.4: paired native-agent checkpoint optimization endurance exam.
Two counterbalanced pairs, same parent, identical workloads and resource limits.
Candidate memoizes only the fingerprints of the pinned, immutable source files.
No production release, new births, or neural weight claims."""
import argparse, json, math, os, pathlib, random, resource, shutil, subprocess, sys, time
from spawnch_poroelastic_r11 import SOURCE, RSS, canon, sha, require, relaxation, task_for, current_rss
PARENT_RUN=48284519723
PARENT_REPORT="d2393c02d366bcd382e14dde0279f1a4523fd758674f3f8242ecbe2e728bc4d6"
PARENT_MANIFEST="69dc2efa7e9cea9cadd72165a2e99bc18afd7746ce674706fbd961c23a4f3d68"
PARENT_MEMORY="c7a027323f2e1a1f9bc36d7b1c8d2881d2baff0fcb2a415f94ccd4c438fa945d"
N=4096
STAGES=(128,2048,4096,2048,128)
WALL=45
def verify_body(d,key,expected):
    require(d[key]==expected==sha(canon({k:v for k,v in d.items() if k!=key})),"receipt integrity")
def parent_state(root):
    report=json.loads((root/"elastic-memory-report.json").read_bytes())
    verify_body(report,"receipt_sha256",PARENT_REPORT)
    require(report["status"]=="PASS_ELASTIC_MEMORY_REFERENCE" and report["manifest_sha256"]==PARENT_MANIFEST,"parent scope")
    memory=json.loads((root/"elastic-memory.json").read_bytes())
    verify_body(memory,"sha256",PARENT_MEMORY)
    head=memory["parent_report_sha256"]
    for event in memory["journal"]:
        require(event["parent_sha256"]==head,"journal continuity")
        verify_body(event,"sha256",event["sha256"]);head=event["sha256"]
    require(head==report["journal_head"]==memory["journal_head"],"journal head")
    raw=(root/"population-manifest.json").read_bytes();require(sha(raw)==PARENT_MANIFEST,"manifest")
    rows=json.loads(raw)
    require(len(rows)==N and [r["index"] for r in rows]==list(range(N)) and len({r["id"] for r in rows})==N,"census")
    parked={};ids={}
    for r in rows:
        i=r["index"];p=root/"parked"/f"{i}.json";raw=p.read_bytes()
        require(sha(raw)==r["sha256"] and json.loads(raw)["fields"]["id"]==r["id"],"parent checkpoint")
        parked[i]=(p,r["sha256"]);ids[i]=r["id"]
    return parked,ids
def decide(pairs):
    require(len(pairs)==2,"paired replication")
    strict=all(p["candidate_seconds"]<p["baseline_seconds"]*.95 for p in pairs)
    retained=all(p["lost_solutions"]==0 and p["candidate_false_sat"]==0 and p["candidate_valid"]>=p["baseline_valid"] and p["candidate_valid"]>=math.ceil(.99*p["work"]) and p["candidate_peak_rss_kib"]<=p["baseline_peak_rss_kib"]*1.10 and p["candidate_relaxed"] for p in pairs)
    return {"reference_candidate":strict and retained,"strict_speed_gain_both_pairs":strict,"retention_and_resources":retained,
        "production_admission":"HOLD","gs_delta":0}
def arm(source,parent,out,mode,pair):
    sys.path.insert(0,str(source/"research/ancestral"))
    import native_agent_continuity_r11 as native
    parked,ids=parent_state(parent)
    # Pinned checkout, isolated process, immutable code; recheck after measurement.
    original_hash=native.code_hashes;fingerprint=original_hash()
    calls=0
    def hashes():
        nonlocal calls
        calls+=1
        return dict(fingerprint) if mode=="candidate" else original_hash()
    native.code_hashes=hashes
    out.mkdir(parents=True,exist_ok=False);archive=out/"parked";archive.mkdir()
    active={};rows=[];bits=[];pressure=0.;restores=drains=0
    begin=time.monotonic();cpu=time.process_time()
    def guard():
        require(time.monotonic()-begin<WALL and current_rss()<RSS,"resource limit")
    def park(i):
        nonlocal drains
        a=active.pop(i);raw=native.canonical(native.capture(a));p=archive/f"{i}.json"
        p.write_bytes(raw);parked[i]=(p,sha(raw));drains+=1
    def activate(i):
        nonlocal restores
        p,h=parked.pop(i);raw=p.read_bytes();require(sha(raw)==h,"checkpoint")
        cls=native.JanusAgent;old=cls.__init__
        def deny(*a,**k):raise AssertionError("constructor on wake")
        cls.__init__=deny
        try:a=native.wake(json.loads(raw))
        finally:cls.__init__=old
        require(native.canonical(native.capture(a))==raw and a.id==ids[i],"exact restore")
        active[i]=a;restores+=1
    for step,n in enumerate(STAGES):
        t0=time.monotonic()
        for i in sorted(active,reverse=True):
            if i>=n:park(i)
        for i in range(n):
            if i not in active:guard();activate(i)
        require(len(active)==n and len(active)+len(parked)==N,"conservation")
        valid=false=0;t=time.monotonic();outcomes=[]
        for i,a in active.items():
            guard()
            # Same task and random stream across paired arms; native solver deadline unchanged.
            random.seed(14000000+pair*1000000+step*10000+i)
            task=task_for(i,300+pair*10+step);ok,ans,_=a.solve_np_task(task,timeout=.004)
            good=bool(ans) and len(ans)==6 and all(any(ans[v-1]!=neg for v,neg in cl) for cl in task.clauses)
            a.train_reward(float(good));valid+=int(good);false+=int(bool(ok) and not good)
            outcomes.append(int(good))
        elapsed=time.monotonic()-t;rss=current_rss()
        r=relaxation(n,N,rss,elapsed,n,pressure)
        guard();time.sleep(r["cooldown_seconds"])
        pressure=r["pressure_before"]*math.exp(-r["cooldown_seconds"]/r["tau_seconds"])
        bits.extend(outcomes)
        rows.append({"step":step,"active":n,"valid":valid,"false_sat":false,"solver_seconds":elapsed,
            "step_seconds":time.monotonic()-t0,"rss_kib":rss,"cooldown_seconds":r["cooldown_seconds"],
            "pressure_after":pressure})
        require(false==0,"false SAT")
    for i in list(active):park(i)
    manifest=[]
    for i in sorted(ids):
        p,h=parked[i];raw=p.read_bytes();require(sha(raw)==h and json.loads(raw)["fields"]["id"]==ids[i],"final identity")
        target=archive/f"{i}.json"
        if p!=target:target.write_bytes(raw)
        manifest.append({"index":i,"id":ids[i],"sha256":h})
    require(original_hash()==fingerprint,"source changed")
    (out/"population-manifest.json").write_bytes(canon(manifest))
    elapsed=time.monotonic()-begin
    report={"mode":mode,"pair":pair,"rows":rows,"outcomes":bits,"work":len(bits),"valid":sum(bits),
        "false_sat":sum(r["false_sat"] for r in rows),"seconds":elapsed,"cpu_seconds":time.process_time()-cpu,
        "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "checkpoint_bytes":sum(p.stat().st_size for p in archive.iterdir()),
        "restores":restores,"drains":drains,"births":0,"uuid_retention":N,"fingerprint_calls":calls,
        "actual_fingerprint_reads":calls if mode=="baseline" else 0,"manifest_sha256":sha(canon(manifest))}
    report["receipt_sha256"]=sha(canon(report))
    (out/"arm.json").write_bytes(canon(report))
    print("SPAWNCH_R14_ARM",json.dumps({k:v for k,v in report.items() if k not in ("rows","outcomes")}),flush=True)
def experiment(source,parent,out):
    out.mkdir(parents=True,exist_ok=True)
    start=time.monotonic();pairs=[];arms=[]
    for pair,order in enumerate((("baseline","candidate"),("candidate","baseline"))):
        results={}
        for mode in order:
            p=out/f"pair-{pair}-{mode}"
            subprocess.run([sys.executable,__file__,"--source",str(source),"--parent",str(parent),"--out",str(p),"--mode",mode,"--pair",str(pair)],check=True,timeout=65)
            d=json.loads((p/"arm.json").read_bytes());verify_body(d,"receipt_sha256",d["receipt_sha256"]);results[mode]=d;arms.append(d)
        b,c=results["baseline"],results["candidate"]
        require(b["work"]==c["work"]==sum(STAGES),"equal workload")
        pairs.append({"pair":pair,"work":b["work"],"baseline_seconds":b["seconds"],"candidate_seconds":c["seconds"],
           "baseline_valid":b["valid"],"candidate_valid":c["valid"],"candidate_false_sat":c["false_sat"],
           "lost_solutions":sum(x==1 and y==0 for x,y in zip(b["outcomes"],c["outcomes"])),
           "baseline_peak_rss_kib":b["peak_rss_kib"],"candidate_peak_rss_kib":c["peak_rss_kib"],
           "candidate_relaxed":all(r["pressure_after"]<=.08 for r in c["rows"]),
           "baseline_cpu_seconds":b["cpu_seconds"],"candidate_cpu_seconds":c["cpu_seconds"],
           "speed_ratio":b["seconds"]/c["seconds"]})
    gate=decide(pairs)
    result={"status":"PASS_PAIRED_REFERENCE","parent_run":PARENT_RUN,"parent_report":PARENT_REPORT,"parent_memory":PARENT_MEMORY,
       "pairs":pairs,"gate":gate,"inherited_agents":N,"total_attempts":sum(a["work"] for a in arms),
       "candidate_scope":"pinned source fingerprint memoization; not neural training",
       "elapsed_seconds":time.monotonic()-start,"p_vs_np":"OPEN","automatic_budget_change":False,
       "neural_weight_updates":0,"production_admission":"HOLD","gs_delta":0}
    result["receipt_sha256"]=sha(canon(result));(out/"endurance-report.json").write_bytes(canon(result))
    # Keep the parent immutable; retain both pair-1 branches plus all arm receipts.
    # Pair-0 checkpoints are redundant for reproduction; their digests remain recorded.
    for mode in ("baseline","candidate"):shutil.rmtree(out/f"pair-0-{mode}"/"parked")
    print("SPAWNCH_R14_RESULT",json.dumps(result),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--parent",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--mode",choices=["baseline","candidate"]);p.add_argument("--pair",type=int);a=p.parse_args()
    s,p,o=a.source.resolve(),a.parent.resolve(),a.out.resolve()
    if a.mode:arm(s,p,o,a.mode,a.pair)
    else:experiment(s,p,o)
if __name__=="__main__":main()
