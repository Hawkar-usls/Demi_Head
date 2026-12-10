"""SPAWNCH R1.1: poroelastic-inspired cyclic native-agent stress.
Physical analogy, not a material simulation. Active agents are drained to JSON
checkpoints and reabsorbed without constructors. No network or external effects.
"""
import argparse, hashlib, json, math, os, pathlib, random, resource, sys, time
from nexus_habitat import route_receipt, CONTRACT, ENVELOPE_SCHEMA
SOURCE="9c0d8adae171ec91317e33b6a95e3d0de3db9a96"
SCHEMA="janus.spawnch.poroelastic.r11"
TIERS=(128,512,2048)
CYCLES=2
WALL=75
RSS=512*1024
CONFIG=dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.)
def require(ok,msg):
    if not ok:raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def clamp(x,a,b):return min(b,max(a,x))
def trajectory(tiers=TIERS,cycles=CYCLES):
    require(len(tiers)>=2 and all(0<a<b for a,b in zip(tiers,tiers[1:])),"tiers")
    require(1<=cycles<=3,"cycles")
    return [(c,phase,n) for c in range(1,cycles+1)
        for phase,seq in (("EXPAND",tiers if c==1 else tiers[1:]),("CONTRACT",tuple(reversed(tiers[:-1]))))
        for n in seq]
def relaxation(n,maximum,rss_kib,seconds,completed,pressure):
    # Dimensionless software proxies for Darcy flow / poroelastic diffusion.
    # L~V^(1/3); D~permeability*elasticity/viscosity, tau~L^2/D.
    require(0<n<=maximum and completed>0 and seconds>=0 and rss_kib>=0 and pressure>=0,"metrics")
    occupancy=n/maximum
    permeability=max(.1,1-.8*occupancy)
    viscosity=max(1.,(seconds/completed)/.0005)
    elasticity=1.
    diffusion=permeability*elasticity/viscosity
    tau=.12*occupancy**(2/3)/diffusion
    load=clamp(max(rss_kib/RSS,(seconds/completed)/.003),0.,1.)
    p=max(pressure,load)
    threshold=.08
    cooldown=clamp(tau*math.log(max(1.,p/threshold)),.05,1.5)
    return {"occupancy":occupancy,"permeability_proxy":permeability,"viscosity_proxy":viscosity,
        "diffusion_proxy":diffusion,"tau_seconds":tau,"pressure_before":p,
        "cooldown_seconds":cooldown,"threshold":threshold}
def task_for(i,step):
    rng=random.Random(180000+100000*step+i)
    witness=[rng.choice((False,True)) for _ in range(6)]
    class Task:
        n_vars=6
        def difficulty(self):return 2.
    t=Task();t.clauses=[]
    for _ in range(12):
        vs=rng.sample(range(1,7),3);cl=[(v,rng.choice((False,True))) for v in vs]
        if not any(witness[v-1]!=neg for v,neg in cl):
            v,_=cl[0];cl[0]=(v,not witness[v-1])
        t.clauses.append(cl)
    return t
def current_rss():
    return int(next(l.split()[1] for l in pathlib.Path("/proc/self/status").read_text().splitlines() if l.startswith("VmRSS:")))
def key_contract(path):
    # Receipt comes from the reusable KEY workflow in the same GitHub run.
    d=json.loads(path.read_bytes())
    def seal_ok(x):
        return x.get("sha256")==hashlib.sha256(json.dumps({k:v for k,v in x.items() if k!="sha256"},sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    require(seal_ok(d) and seal_ok(d["request"]),"KEY receipt integrity")
    require(d["schema"]=="janus.key.request_port.r35" and d["caller_repository"]=="Hawkar-usls/Demi_Head" and d["caller_run"]==os.environ.get("GITHUB_RUN_ID") and d["caller_commit"]==os.environ.get("GITHUB_SHA"),"KEY receipt binding")
    require(d["request"]["component"]=="member:guardian_cortex" and d["request"]["status"]=="PLAN_ONLY" and d["request"]["task_id"]=="spawnch-pulse" and d["request"]["capability"]=="reasoning" and d["execution_authority"] is False and d["provider_calls"]==0 and d["paid_budget"]==0,"KEY receipt scope")
    return d
def run(source,out,key_receipt=None):
    sys.path.insert(0,str(source/"research/ancestral"))
    from native_agent_continuity_r11 import JanusAgent,capture,wake,canonical
    active={};parked={};identities={};rows=[];births=restores=drains=0
    start=time.monotonic();pressure=0.
    archive=out/"parked";archive.mkdir(parents=True,exist_ok=False)
    random.seed(1108)
    for step,(cycle,phase,n) in enumerate(trajectory()):
        begin=time.monotonic();birth_step=wake_step=drain_step=0
        # Drain into data-only files. Retain each digest and original identity.
        for i in sorted(active,reverse=True):
            if i<n:continue
            a=active.pop(i);raw=canonical(capture(a));del a
            path=archive/f"{i}.json";path.write_bytes(raw)
            parked[i]=(path,sha(raw));drains+=1;drain_step+=1
        for i in range(n):
            if i in active:continue
            require(time.monotonic()-start<WALL and current_rss()<RSS,"resource guard before expansion")
            if i in parked:
                path,h=parked.pop(i);raw=path.read_bytes();require(sha(raw)==h,"checkpoint integrity")
                d=json.loads(raw)
                old=JanusAgent.__init__
                def deny(*a,**k):raise AssertionError("constructor on wake")
                JanusAgent.__init__=deny
                try:a=wake(d)
                finally:JanusAgent.__init__=old
                require(canonical(capture(a))==raw,"state continuity")
                require(a.id==identities[i],"identity changed")
                path.unlink();restores+=1;wake_step+=1
            else:
                require(i not in identities,"lost checkpoint")
                a=JanusAgent(CONFIG.copy());identities[i]=a.id;births+=1;birth_step+=1
            active[i]=a
        require(len(active)==n and len(set(identities.values()))==len(identities),"population identity")
        require(len(active)+len(parked)==len(identities),"population conservation")
        valid=false=0;work=time.monotonic()
        for i,a in active.items():
            require(time.monotonic()-start<WALL and current_rss()<RSS,"resource guard during stress")
            task=task_for(i,step);ok,ans,_=a.solve_np_task(task,timeout=.004)
            good=bool(ans) and len(ans)==6 and all(any(ans[v-1]!=neg for v,neg in cl) for cl in task.clauses)
            a.train_reward(float(good));valid+=int(good);false+=int(bool(ok) and not good)
        elapsed=time.monotonic()-work
        require(false==0 and valid>=math.ceil(.99*n),"quality guard")
        rss=current_rss()
        r=relaxation(n,TIERS[-1],rss,elapsed,n,pressure)
        require(time.monotonic()-start+r["cooldown_seconds"]<WALL,"cooldown exceeds budget")
        t=time.monotonic();time.sleep(r["cooldown_seconds"]);actual=time.monotonic()-t
        pressure=r["pressure_before"]*math.exp(-actual/r["tau_seconds"])
        row={"cycle":cycle,"phase":phase,"active":n,"parked":len(parked),"births":birth_step,
           "restored":wake_step,"drained":drain_step,"verified_sat":valid,"false_sat":false,
           "experience_updates":n,"solver_seconds":elapsed,"step_seconds":time.monotonic()-begin,
           "current_rss_kib":rss,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"actual_cooldown_seconds":actual,"pressure_after":pressure,"relaxation_threshold_reached":pressure<=r["threshold"],
           "relaxation":r}
        rows.append(row);print("SPAWNCH_PULSE",json.dumps(row),flush=True)
    require(births==TIERS[-1] and restores==TIERS[-1]-TIERS[0],"second expansion must reuse residents")
    require(drains==CYCLES*(TIERS[-1]-TIERS[0]),"drain accounting")
    # Preserve final full population, not just the active floor.
    for i,a in active.items():
        raw=canonical(capture(a));path=archive/f"{i}.json";path.write_bytes(raw);parked[i]=(path,sha(raw))
    manifest=[{"index":i,"id":identities[i],"sha256":parked[i][1],
        "key_request_receipt":key_receipt["sha256"] if key_receipt else None,
        "provider_credentials_inherited":False,"direct_egress_allowed":False,"external_execution_authority":False} for i in sorted(identities)]
    require(all(sha(parked[i][0].read_bytes())==parked[i][1] for i in identities),"final checkpoint integrity")
    (out/"population-manifest.json").write_bytes(canon(manifest))
    return {"status":"PASS_CYCLIC_REFERENCE","cycles":CYCLES,"births":births,"restores":restores,"drains":drains,
       "final_active_before_save":len(active),"final_population":len(identities),"final_checkpoints":len(parked),
       "max_tested_active":TIERS[-1],"absolute_limit_reached":False,"constructor_calls_on_wake":0,
       "experience_updates":sum(r["experience_updates"] for r in rows),"neural_weight_updates":0,
       "elapsed_seconds":time.monotonic()-start,"rows":rows,"population_manifest_sha256":sha(canon(manifest)),
       "key_request_receipt":key_receipt["sha256"] if key_receipt else None,"key_bound_agents":len(identities) if key_receipt else 0,"external_execution_authority":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--key-request",type=pathlib.Path);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    receipt=key_contract(a.key_request) if a.key_request else None
    result=run(a.source.resolve(),a.out,receipt)
    body={"schema":SCHEMA,"module":"SPAWNCH","source_commit":SOURCE,"run":os.environ.get("GITHUB_RUN_ID"),
       "event":os.environ.get("GITHUB_EVENT_NAME"),"result":result,"production_admission":"HOLD",
       "p_vs_np":"OPEN","gs_delta":0,"automatic_budget_change":False}
    env={"schema":ENVELOPE_SCHEMA,"contract":CONTRACT,"envelope_id":"spawnch-pulse-"+str(body["run"]),
       "source_head":"OBSERVER","target_head":"GUARDIAN","payload_kind":"OBSERVATION_SIGNAL",
       "payload_ref":{"sha256":sha(canon(body)),"locator":"artifact://spawnch-pulse-r11"},"trace":[],
       "control":{"read_only_transfer":True,"direct_workspace_mutation":False,"external_effect_permitted":False,
       "authority_delta":0,"mass_effect_budget_delta":0,"ttl_hops":4}}
    body["nexus_route"]=route_receipt(env);body["receipt_sha256"]=sha(canon(body))
    (a.out/"pulse-report.json").write_bytes(canon(body))
    print("SPAWNCH_PULSE_RESULT",json.dumps({k:v for k,v in result.items() if k!="rows"}),flush=True)
if __name__=="__main__":main()
