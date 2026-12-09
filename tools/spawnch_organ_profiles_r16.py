"""Two additional original-organ bounded local workload profiles, not remote activation."""
import argparse, json, pathlib, sys, time
from spawnch_poroelastic_r11 import canon, sha, require
TOPA_PIN="b47f5da512cef2c3dd3c57a3b11af5308e607147"
SWARM_PIN="fce61e0d791bd4b206d3d52cac49ea337d76748e"
def topa(root):
    sys.path.insert(0,str(root/"research/mathematics/p-vs-np"))
    from akinator_pf3_syntactic_shannon_probe import DAG,run_x_first
    rows=[]
    for n in (4,8,12,8,4):
        t=time.monotonic();b=run_x_first(n)
        d=DAG();nodes=[d.equality(d.var(i+1),d.var(n+i+1)) for i in range(n)]
        while len(nodes)>1:
            nodes=[d.AND(nodes[i],nodes[i+1]) if i+1<len(nodes) else nodes[i] for i in range(0,len(nodes),2)]
        root=nodes[0]
        for i in range(1,n+1):
            root=d.exists(root,i);root=d.exists(root,n+i)
        require(root==b["final_root"]==1,"finite root")
        rows.append({"n":n,"baseline_nodes":b["d_total"],"candidate_nodes":len(d.keys),"root_verified":True,"seconds":time.monotonic()-t})
    return {"organ":"TOPA","commit":TOPA_PIN,"scope":"local original finite DAG, balanced/interleaved candidate, not P=NP proof","rows":rows,"gain":sum(r["candidate_nodes"] for r in rows)<sum(r["baseline_nodes"] for r in rows),"live_remote":False}
def swarm(root):
    sys.path.insert(0,str(root/"tools"))
    from demiurge_spiral_swarm import SwarmSpiralController
    rows=[]
    for n in (16,32,64,32,16):
        t=time.monotonic();s=SwarmSpiralController(working_window=8)
        for i in range(n):
            k=f"synthetic-profile-{i}";s.integrate(k,{"score":1})
            s.record_failure(k,{"score":0},"bounded negative control")
            require(s.ledger(k).active_state=={"score":1},"regression")
        d=s.to_dict()
        require(len(s.genome.nodes)==2*n and len(d["entities"])==n and len(d["frontier"]["active"])+len(d["frontier"]["archive"])==2*n,"history conservation")
        rows.append({"entities":n,"turns":2*n,"serialized_bytes":len(canon(d)),"seconds":time.monotonic()-t,"retained":True})
    return {"organ":"SWARM","commit":SWARM_PIN,"scope":"original spiral genealogy, synthetic isolated identities; no native resident wake","rows":rows,"gain":None,"live_remote":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("--topa",type=pathlib.Path,required=True);p.add_argument("--swarm",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
    r={"schema":"janus.spawnch.organ.measurement.r16","profiles":[topa(a.topa),swarm(a.swarm)],"production_admission":"HOLD","p_vs_np":"OPEN","automatic_budget_change":False}
    r["receipt_sha256"]=sha(canon(r));a.out.write_bytes(canon(r));print("SPAWNCH_R16_ORGANS",json.dumps(r),flush=True)
if __name__=="__main__":main()
