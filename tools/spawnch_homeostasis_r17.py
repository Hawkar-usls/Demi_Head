"""R1.7: measured homeostasis recommendations, not execution authority.
Use actual archived log records and original native-world report. No new training."""
import argparse, json, pathlib, hashlib, math
def require(ok,msg):
    if not ok:raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(x):return hashlib.sha256(canon(x)).hexdigest()
def read(p):return json.loads(p.read_bytes())
def calibrate(rows):
    require(rows and all(r["population"]>0 for r in rows),"empty population")
    accepted=[]
    for r in rows:
        if r["status"]!="PASS_TIER" or r["false_sat_claims"] or r["verified_sat"]/r["population"]<.99:break
        accepted.append(r)
    require(accepted,"no measured capacity")
    p=accepted[-1]
    return {"max_observed":p["population"],"suggested_reference_population":p["population"]//2,
       "quality":p["verified_sat"]/p["population"],"wall_seconds":p["wall_seconds"],
       "peak_rss_kib":p["peak_rss_kib"],"absolute_limit":"UNKNOWN","automatic_budget_change":False}
def main():
    a=argparse.ArgumentParser();a.add_argument("--registry",type=pathlib.Path,required=True);a.add_argument("--world",type=pathlib.Path,required=True);a.add_argument("--out",type=pathlib.Path,required=True);p=a.parse_args()
    entries=[];parts=[]
    for i in range(1,4):
        path=p.registry/f"{i:03d}_stress_chronicle.json";d=read(path)
        require(d["part"]==i and d["schema"]=="janus.spawnch.stress.chronicle.r17","chronicle schema")
        parts.append({"part":i,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()});entries+=d["entries"]
    runs=[x["run_id"] for x in entries]
    require(len(runs)==10 and runs==sorted(set(runs)),"ordered unique runs")
    def records(run,marker):
        return [r["data"] for e in entries if e["run_id"]==run for j in e["jobs"] for r in j["records"] if r["marker"]==marker]
    world=read(p.world)
    rows=records(48279311680,"NATIVE_WORLD_TIER");logged=records(48279311680,"NATIVE_WORLD_CAPACITY")[0]
    require(len(rows)==9 and world["maximum_verified_population"]==logged["maximum_verified_population"],"world evidence")
    require(len(world["tiers"])==len(rows),"tiers")
    for a,b in zip(world["tiers"],rows):
        require(all(a[k]==v for k,v in b.items()),"tier log mismatch")
    inventory=world["inventory"];observed=[m["path"] for m in inventory if m["runtime_observed"]]
    require(len(inventory)==logged["inventory_count"] and len(observed)==logged["runtime_modules_observed"],"coverage mismatch")
    last=world["tiers"][-1];calls=last["observed_module_calls"]
    modules=[{"path":m["path"],"status":"CALL_OBSERVED" if m["runtime_observed"] else "UNKNOWN_NOT_OBSERVED",
       "max_tier_recorded_calls":calls.get(m["path"],0)} for m in inventory]
    r16=records(48286984136,"SPAWNCH_R16_RESULT")[0];organs=records(48286984136,"SPAWNCH_R16_ORGANS")[0]
    profiles=[]
    for o in organs["profiles"]:
        key="n" if o["organ"]=="TOPA" else "entities"
        profiles.append({"organ":o["organ"],"max_observed":max(r[key] for r in o["rows"]),
            "unit":key,"measurements":o["rows"],"scope":o["scope"],"live_remote":False,"production_capacity":"UNKNOWN"})
    result={"schema":"janus.spawnch.homeostasis.r17","status":"PASS_REFERENCE_TELEMETRY",
      "registry_parts":parts,"source_runs":runs,"registry_record_count":sum(len(j["records"]) for e in entries for j in e["jobs"]),
      "world":{"run":48279311680,"calibration":calibrate(rows),"inventory_count":len(inventory),
        "observed_modules":len(observed),"modules":modules,"module_scope":"recorded calls, not independent module exams; agent and np_task counters include explicit solver instrumentation",
        "attempts":sum(r["solver_calls"] for r in rows),"verified_sat":sum(r["verified_sat"] for r in rows),
        "social_attempts":sum(r["social_attempts"] for r in rows),"social_changes":sum(r["social_changes"] for r in rows),
        "individual_gs":"UNKNOWN","neural_weight_updates":0},
      "profiles":profiles,"storage":r16["archive"],"rss_admitted":r16["rss_reference_admission"],
      "next_parent_manifest":r16["next_parent_manifest"],"population":r16["population"],
      "recommendations":{"KEY":"compare matching workload budgets only","DEMIURGE":"use conservative reference ceiling; not production admission",
        "RUBICON":"retain lossless checkpoint candidate; independently test runtime cost","ANARCHY":"unknown profiles remain unknown",
        "TACHYON":"last-rate baseline retained","NIMB":"durable checkpoint storage HOLD"},
      "production_admission":"HOLD","automatic_budget_change":False,"p_vs_np":"OPEN","gs_delta":0}
    result["receipt_sha256"]=sha(result);p.out.write_bytes(canon(result))
    print("SPAWNCH_R17_SUMMARY",json.dumps({k:v for k,v in result.items() if k not in ("profiles","world")}))
    print("SPAWNCH_R17_WORLD",json.dumps({k:v for k,v in result["world"].items() if k!="modules"}))
    print("SPAWNCH_R17_MODULES",json.dumps([m for m in modules if m["status"]=="CALL_OBSERVED"]))
if __name__=="__main__":main()
