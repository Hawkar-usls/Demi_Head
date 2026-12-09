"""SPAWNCH / Губка. Bounded measurement of an original JanusAgent workload.
A calibration suggestion is not execution authority. No external services.
"""
import argparse, hashlib, json, os, pathlib, random, resource, sys, time, types
from nexus_habitat import route_receipt, CONTRACT, ENVELOPE_SCHEMA
SCHEMA="janus.spawnch.measurement.r1"
SOURCE="ad4643d0f802d59c85c87d068cd9034c8b3cdcbd"
TIERS=(128,512,2048,8192,32768)
WALL=30
MEM_KIB=512*1024
CONFIG=dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.)
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def require(x,msg):
    if not x:raise ValueError(msg)
def calibration(rows,previous=None):
    good=[r for r in rows if r["status"]=="PASS" and r["completed"]==r["population"] and r["false_sat"]==0 and r["valid_sat"]==r["population"]]
    # A failure at a smaller tier invalidates claims at greater tiers.
    limit=0
    for r in rows:
        if r not in good:break
        limit=r["population"]
    prior=None
    if previous is not None:
        if previous.get("schema")==SCHEMA and previous.get("profile")==profile() and previous.get("receipt_sha256")==digest({k:v for k,v in previous.items() if k!="receipt_sha256"}):
            prior=previous["calibration"]["verified_population"]
            require(type(prior) is int and prior>=0,"invalid prior")
    conservative=min(limit,prior) if prior is not None else limit
    return {"verified_population":limit,"previous_comparable_population":prior,
            "suggested_population":conservative//2 if conservative else 0,
            "regression":None if prior is None else limit<prior,
            "scope":"single sequential native SAT workload; not system capacity",
            "automatic_budget_change":False,"hardware_limit_reached":False}
def profile():
    return {"source_commit":SOURCE,"workload":"native_agent_planted_3sat_6v12c_v1",
      "tiers":list(TIERS),"wall_seconds":WALL,"rss_guard_kib":MEM_KIB,
      "cpu_count":os.cpu_count(),"machine":os.uname().machine,"python":sys.version.split()[0],
      "runner_image":os.environ.get("ImageOS","UNKNOWN")}
def run(source):
    sys.path.insert(0,str(source))
    pkg=types.ModuleType("janus_genesis")
    pkg.__path__=[str(source/"janus_genesis")];sys.modules["janus_genesis"]=pkg
    from janus_genesis.agent import JanusAgent
    class Task:
        n_vars=6
        def __init__(self,rng):
            w=[rng.choice((False,True)) for _ in range(6)]
            self.clauses=[]
            for _ in range(12):
                vs=rng.sample(range(1,7),3)
                cl=[(v,rng.choice((False,True))) for v in vs]
                if not any(w[v-1]!=neg for v,neg in cl):
                    v,_=cl[0];cl[0]=(v,not w[v-1])
                self.clauses.append(cl)
        def difficulty(self):return 2.
    start=time.monotonic();rows=[]
    for n in TIERS:
        random.seed(17000+n)
        t=time.monotonic();cpu=time.process_time();agents=[];valid=false=done=0;stop=None
        for i in range(n):
            if time.monotonic()-start>=WALL:stop="TIME_GUARD";break
            if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss>=MEM_KIB:stop="MEMORY_GUARD";break
            a=JanusAgent(CONFIG.copy());task=Task(random.Random(98000+n+i))
            ok,ans,_=a.solve_np_task(task,timeout=.004)
            good=bool(ans) and len(ans)==6 and all(any(ans[v-1]!=neg for v,neg in cl) for cl in task.clauses)
            a.train_reward(float(good));agents.append(a);done+=1;valid+=int(good);false+=int(ok and not good)
        sec=time.monotonic()-t
        ids={a.id for a in agents}
        require(len(ids)==done,"duplicate UUID")
        row={"population":n,"completed":done,"valid_sat":valid,"false_sat":false,
            "experience_updates":done,"seconds":sec,"cpu_seconds":time.process_time()-cpu,
            "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "agents_per_second":done/max(sec,1e-9),"status":stop or ("PASS" if valid==n and false==0 else "HOLD_QUALITY")}
        rows.append(row);print("SPAWNCH_TIER",json.dumps(row),flush=True)
        del agents
        if row["status"]!="PASS":break
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True)
    p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--previous",type=pathlib.Path);a=p.parse_args()
    prev=json.loads(a.previous.read_bytes()) if a.previous and a.previous.exists() else None
    rows=run(a.source.resolve())
    body={"schema":SCHEMA,"module":"SPAWNCH","alias":"Губка","profile":profile(),
          "run":os.environ.get("GITHUB_RUN_ID"),"event":os.environ.get("GITHUB_EVENT_NAME"),
          "source_revision":SOURCE,"rows":rows,"calibration":calibration(rows,prev),
          "neural_weight_updates":0,"production_admission":"HOLD","gs_delta":0,"p_vs_np":"OPEN"}
    env={"schema":ENVELOPE_SCHEMA,"contract":CONTRACT,"envelope_id":"spawnch-"+str(body["run"]),
       "source_head":"OBSERVER","target_head":"GUARDIAN","payload_kind":"OBSERVATION_SIGNAL",
       "payload_ref":{"sha256":digest(body),"locator":"artifact://spawnch-measurement-r1"},
       "trace":[],"control":{"read_only_transfer":True,"direct_workspace_mutation":False,
          "external_effect_permitted":False,"authority_delta":0,"mass_effect_budget_delta":0,"ttl_hops":4}}
    body["nexus_route"]=route_receipt(env)
    body["receipt_sha256"]=digest(body)
    a.out.write_text(json.dumps(body,ensure_ascii=False,indent=2)+"\n")
    print("SPAWNCH_RESULT",json.dumps(body["calibration"]),flush=True)
if __name__=="__main__":main()
