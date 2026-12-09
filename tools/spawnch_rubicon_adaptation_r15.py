"""R1.5 bounded RUBICON feedback. Two cycles, selected checkpoint becomes next parent. No arbitrary code or production deployment."""
import argparse, gc, json, math, os, pathlib, random, resource, shutil, subprocess, sys, time
from spawnch_poroelastic_r11 import SOURCE, RSS, canon, sha, require, relaxation, task_for, current_rss
PARENT_RUN=48285332975
R14_REPORT="431099d3653a36e15de0f2ec6ff0fa0d2d91496a38e06e6acbf9d35cca4c3ae9"
R14_ARM="e24dde3d0e2b4199cba3e02073abfcdf8422dd4f54880e5874f565eb8a00f2ce"
TEMPLATES=("GC_AFTER_CONTRACTION","REUSE_RSS_HANDLE")
PARENT_REPORT="d2393c02d366bcd382e14dde0279f1a4523fd758674f3f8242ecbe2e728bc4d6"
PARENT_MANIFEST="69dc2efa7e9cea9cadd72165a2e99bc18afd7746ce674706fbd961c23a4f3d68"
PARENT_MEMORY="c7a027323f2e1a1f9bc36d7b1c8d2881d2baff0fcb2a415f94ccd4c438fa945d"
N=4096
STAGES=(128,2048,4096,2048,128)
WALL=45
def verify_body(d,key,expected):
    require(d[key]==expected==sha(canon({k:v for k,v in d.items() if k!=key})),"receipt integrity")
def parent_state(root,expected,expected_ids=None):
    raw=(root/"population-manifest.json").read_bytes();require(sha(raw)==expected,"manifest")
    rows=json.loads(raw)
    require(len(rows)==N and [r["index"] for r in rows]==list(range(N)) and len({r["id"] for r in rows})==N,"census")
    parked={};ids={}
    for r in rows:
        i=r["index"];p=root/"parked"/f"{i}.json";raw=p.read_bytes()
        require(sha(raw)==r["sha256"] and json.loads(raw)["fields"]["id"]==r["id"],"parent checkpoint")
        parked[i]=(p,r["sha256"]);ids[i]=r["id"]
    if expected_ids is not None:require(ids==expected_ids,"population identity")
    return parked,ids
def decide(pairs):
    require(len(pairs)==2,"paired replication")
    strict=all(p["candidate_seconds"]<p["baseline_seconds"]*.95 for p in pairs)
    retained=all(p["lost_solutions"]==0 and p["candidate_false_sat"]==0 and p["candidate_valid"]>=p["baseline_valid"] and p["candidate_valid"]>=math.ceil(.99*p["work"]) and p["candidate_peak_rss_kib"]<=p["baseline_peak_rss_kib"]*1.10 and p["candidate_relaxed"] for p in pairs)
    return {"reference_candidate":strict and retained,"strict_speed_gain_both_pairs":strict,"retention_and_resources":retained,
        "production_admission":"HOLD","gs_delta":0}
def arm(source,parent,out,mode,pair,expected,templates):
    sys.path.insert(0,str(source/"research/ancestral"))
    import native_agent_continuity_r11 as native
    parked,ids=parent_state(parent,expected)
    require(set(templates)<=set(TEMPLATES) and len(templates)==len(set(templates)),"templates")
    # Pinned checkout, isolated process, immutable code; recheck after measurement.
    original_hash=native.code_hashes;fingerprint=original_hash()
    calls=0
    def hashes():
        nonlocal calls
        calls+=1
        return dict(fingerprint)
    native.code_hashes=hashes
    out.mkdir(parents=True,exist_ok=False);archive=out/"parked";archive.mkdir()
    active={};rows=[];bits=[];pressure=0.;restores=drains=0
    begin=time.monotonic();cpu=time.process_time()
    rss_checks=0
    handle=open("/proc/self/status") if "REUSE_RSS_HANDLE" in templates else None
    def rss_read():
        nonlocal rss_checks
        rss_checks+=1
        if handle is None:return current_rss()
        handle.seek(0)
        return int(next(l.split()[1] for l in handle if l.startswith("VmRSS:")))
    def guard():
        require(time.monotonic()-begin<WALL and rss_read()<RSS,"resource limit")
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
        if step>0 and n<STAGES[step-1] and "GC_AFTER_CONTRACTION" in templates:gc.collect()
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
        elapsed=time.monotonic()-t;rss=rss_read()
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
    if handle is not None:handle.close()
    require(original_hash()==fingerprint,"source changed")
    (out/"population-manifest.json").write_bytes(canon(manifest))
    elapsed=time.monotonic()-begin
    report={"mode":mode,"pair":pair,"parent_manifest":expected,"rows":rows,"outcomes":bits,"work":len(bits),"valid":sum(bits),
        "false_sat":sum(r["false_sat"] for r in rows),"seconds":elapsed,"cpu_seconds":time.process_time()-cpu,
        "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "checkpoint_bytes":sum(p.stat().st_size for p in archive.iterdir()),
        "restores":restores,"drains":drains,"births":0,"uuid_retention":N,"fingerprint_calls":calls,
        "actual_fingerprint_reads":0,"templates":templates,"rss_checks":rss_checks,"manifest_sha256":sha(canon(manifest))}
    report["receipt_sha256"]=sha(canon(report))
    (out/"arm.json").write_bytes(canon(report))
    print("SPAWNCH_R15_ARM",json.dumps({k:v for k,v in report.items() if k not in ("rows","outcomes")}),flush=True)

def gate(b,c):
    require(b["work"]==c["work"]==sum(STAGES),"equal work")
    lost=sum(x==1 and y==0 for x,y in zip(b["outcomes"],c["outcomes"]))
    retention=(lost==0 and c["false_sat"]==0 and c["valid"]>=b["valid"] and c["valid"]>=math.ceil(.99*c["work"]) and c["uuid_retention"]==N and all(r["pressure_after"]<=.08 for r in c["rows"]))
    speed=c["seconds"]<.95*b["seconds"] and c["peak_rss_kib"]<=1.10*b["peak_rss_kib"]
    memory=c["peak_rss_kib"]<.95*b["peak_rss_kib"] and c["seconds"]<=1.05*b["seconds"]
    return {"accepted_reference":retention and (speed or memory),"retention":retention,"lost_solutions":lost,"speed_gain":speed,"memory_gain":memory,"production_admission":"HOLD"}
def experiment(source,parent,out):
    out.mkdir(parents=True,exist_ok=True)
    report=json.loads((parent/"endurance-report.json").read_bytes())
    verify_body(report,"receipt_sha256",R14_REPORT);require(report["gate"]["reference_candidate"] is True,"R1.4 gate")
    p=parent/"pair-1-candidate"
    previous=json.loads((p/"arm.json").read_bytes());verify_body(previous,"receipt_sha256",R14_ARM)
    expected=previous["manifest_sha256"];_,ids=parent_state(p,expected)
    incumbent=[];tried=[];events=[];head=R14_REPORT
    for cycle in (1,2):
        request={"schema":"janus.spawnch.optimization.request.r15","cycle":cycle,
            "evidence_sha256":previous["receipt_sha256"],"peak_rss_kib":previous["peak_rss_kib"],
            "rss_checks":previous.get("rss_checks",0),"tried":tried[:],
            "production_admission":"HOLD","authority_delta":0}
        proc=subprocess.run(["node",str(pathlib.Path(__file__).with_name("rubicon_spawnch_r15.cjs"))],input=canon(request),capture_output=True,check=True,timeout=10)
        proposal=json.loads(proc.stdout);require(proposal["status"]=="REVIEW_QUEUE_ONLY" and proposal["source_evidence_sha256"]==request["evidence_sha256"] and len(proposal["queue"])==1,"RUBICON route")
        template=proposal["queue"][0]["template"];require(template in TEMPLATES and template not in tried,"template allowlist")
        tried.append(template)
        plans={"baseline":incumbent[:],"candidate":incumbent+[template]}
        results={};paths={}
        for mode in (("baseline","candidate") if cycle==1 else ("candidate","baseline")):
            dest=out/f"cycle-{cycle}-{mode}";paths[mode]=dest
            subprocess.run([sys.executable,__file__,"--source",str(source),"--parent",str(p),"--out",str(dest),"--mode",mode,"--pair",str(cycle+10),"--manifest",expected,"--templates",json.dumps(plans[mode])],check=True,timeout=65)
            d=json.loads((dest/"arm.json").read_bytes());verify_body(d,"receipt_sha256",d["receipt_sha256"])
            parent_state(dest,d["manifest_sha256"],ids)
            require(d["templates"]==plans[mode],"executed template")
            results[mode]=d
        b,c=results["baseline"],results["candidate"];g=gate(b,c)
        chosen="candidate" if g["accepted_reference"] else "baseline"
        previous=results[chosen];p=paths[chosen];expected=previous["manifest_sha256"]
        incumbent=plans[chosen]
        event={"cycle":cycle,"previous_sha256":head,"request":request,"rubicon_proposal":proposal,"gate":g,
            "parent_manifest":json.loads((paths["baseline"]/"arm.json").read_bytes()).get("parent_manifest",None),
            "baseline_seconds":b["seconds"],"candidate_seconds":c["seconds"],
            "baseline_peak_rss_kib":b["peak_rss_kib"],"candidate_peak_rss_kib":c["peak_rss_kib"],
            "baseline_receipt":b["receipt_sha256"],"candidate_receipt":c["receipt_sha256"],
            "selected":chosen,"selected_manifest":expected,"selected_templates":incumbent[:]}
        head=sha(canon(event));events.append(dict(event,sha256=head))
        print("SPAWNCH_R15_CYCLE",json.dumps(events[-1]),flush=True)
        # Retain all arm receipts; discard only rejected branch checkpoints.
        other="baseline" if chosen=="candidate" else "candidate"
        shutil.rmtree(paths[other]/"parked")
    result={"status":"PASS_BOUNDED_RUBICON_LOOP","parent_run":PARENT_RUN,"parent_report":R14_REPORT,
       "cycles":events,"journal_head":head,"final_selected_path":p.name,"final_manifest":expected,
       "population":N,"new_agents":0,"selected_templates":incumbent,"production_admission":"HOLD",
       "automatic_merge":False,"p_vs_np":"OPEN","gs_delta":0}
    result["receipt_sha256"]=sha(canon(result));(out/"rubicon-adaptation-report.json").write_bytes(canon(result))
    print("SPAWNCH_R15_RESULT",json.dumps({k:v for k,v in result.items() if k!="cycles"}),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--parent",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--mode",choices=["baseline","candidate"]);p.add_argument("--pair",type=int);p.add_argument("--manifest");p.add_argument("--templates",default="[]");a=p.parse_args()
    if a.mode:arm(a.source.resolve(),a.parent.resolve(),a.out.resolve(),a.mode,a.pair,a.manifest,json.loads(a.templates))
    else:experiment(a.source.resolve(),a.parent.resolve(),a.out.resolve())
if __name__=="__main__":main()
