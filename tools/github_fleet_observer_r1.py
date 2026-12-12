"""Read-only bounded public GitHub Actions fleet observation.
Counts visible jobs, not physical hosts or account quota. Unknown stays unknown.
"""
import datetime,json,os,subprocess,time
from pathlib import Path
from github_runner_guardian_r1 import sample,seal
REPOS=("Janus-Demiurge","Janus_Genesis","janus-lapis","Demi_Head","Janus-HELIOS","janus-meta-registry","Hrain","Janus-Organism")
STATES=("queued","in_progress","requested","waiting","pending")
def api(path):
    p=subprocess.run(["gh","api","--method","GET",path],capture_output=True,text=True,timeout=15)
    if p.returncode:raise RuntimeError("API_UNAVAILABLE")
    return json.loads(p.stdout)
def main():
    rows=[];budget=24
    for repo in REPOS:
        r={"repository":"Hawkar-usls/"+repo,"complete":False,"active_runs":None,"observed_jobs":None}
        try:
            runs={}
            for status in STATES:
                x=api(f"repos/Hawkar-usls/{repo}/actions/runs?status={status}&per_page=30")
                if x["total_count"]>len(x["workflow_runs"]):raise RuntimeError("RUN_PAGE_TRUNCATED")
                for v in x["workflow_runs"]:runs[v["id"]]=v["status"]
            r["active_runs"]=len(runs)
            jobs={};complete=True
            for run in sorted(runs):
                if budget<=0:complete=False;break
                budget-=1
                x=api(f"repos/Hawkar-usls/{repo}/actions/runs/{run}/jobs?per_page=100")
                if x["total_count"]>len(x["jobs"]):complete=False
                for j in x["jobs"]:jobs[j["id"]]=j["status"]
            r["observed_jobs"]={s:sum(x==s for x in jobs.values()) for s in STATES}
            if runs and not sum(r["observed_jobs"].values()):
                complete=False;r["reason"]="ACTIVE_RUNS_BUT_NO_ACTIVE_JOBS__TRANSITION_OR_NOT_MATERIALIZED"
            r["complete"]=complete
            if not complete and "reason" not in r:r["reason"]="BOUNDED_JOB_CENSUS_INCOMPLETE"
        except RuntimeError as e:r["reason"]=str(e) if str(e) in ("API_UNAVAILABLE","RUN_PAGE_TRUNCATED") else "API_OR_PAGE_UNAVAILABLE"
        except (KeyError,ValueError,subprocess.TimeoutExpired):r["reason"]="API_OR_PAGE_UNAVAILABLE"
        rows.append(r)
    result=seal({"schema":"janus.demihead.github_fleet_observer.r1","observed_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"run":os.environ.get("GITHUB_RUN_ID"),"repositories":rows,"observer_guest":sample(),"scope":"bounded sequential public repository snapshot, not atomic; other repos/private workloads/account concurrency unknown","account_total":None,"account_free_slots":None,"physical_host_count":None,"authority_delta":0})
    out=Path("runtime/demihead-fleet");out.mkdir(parents=True,exist_ok=True)
    (out/"receipt.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print("DEMIHEAD_FLEET",json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
