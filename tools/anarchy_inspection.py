"""Read-only inspection of ANARCHY R1.1 shadow reports.
Schema checks are not evidence authentication. No action is dispatched.
"""
import json
import sys

def inspect(report):
    if not isinstance(report,dict) or report.get("schema")!="janus.anarchy.shadow.v1.1":
        raise ValueError("unsupported schema")
    if report.get("mode")!="SHADOW_ONLY" or report.get("admission")!="HOLD" or report.get("native_admission") is not False:
        raise ValueError("authority escalation")
    for field in ("paid_calls","external_effects","gs_delta"):
        if type(report.get(field)) is not int or report[field]!=0:
            raise ValueError("nonzero effect: "+field)
    if report.get("budget_authority")!="NONE" or report.get("repair_candidates")!=[] or report.get("quarantine_proposals")!=[]:
        raise ValueError("unexpected execution authority")
    debt=report.get("system_debt")
    coverage=report.get("coverage")
    if type(debt) is not int or debt<0 or type(coverage) not in (float,int) or not 0<=coverage<=1:
        raise ValueError("invalid metric")
    for field in ("unknown","critical","flow"):
        if not isinstance(report.get(field),list) or not all(isinstance(v,str) for v in report[field]):
            raise ValueError("invalid organ inventory")
    if set(report["unknown"]) & set(report["critical"]):
        raise ValueError("unknown must not be counted as critical")
    return {"schema":"janus.demihead.anarchy.inspection.v1","authority":"READ_ONLY",
        "evidence_authentication":"NOT_PERFORMED","admission":"HOLD",
        "reported_debt":debt,"reported_coverage":coverage,
        "reported_unknown":report["unknown"],"reported_critical":report["critical"],
        "external_effects":0,"note":"Reported metrics are unverified until bound to a trusted journal receipt."}

def self_test():
    r=dict(schema="janus.anarchy.shadow.v1.1",mode="SHADOW_ONLY",admission="HOLD",
        native_admission=False,paid_calls=0,external_effects=0,gs_delta=0,
        budget_authority="NONE",repair_candidates=[],quarantine_proposals=[],
        system_debt=2,coverage=.5,unknown=["B"],critical=["A"],flow=[])
    assert inspect(r)["reported_debt"]==2
    for k,v in [("native_admission",True),("paid_calls",1),("unknown",["A"]),("budget_authority","KEY"),("quarantine_proposals",["A"])]:
        try: inspect(dict(r,**{k:v}))
        except ValueError: pass
        else: raise AssertionError(k)
    print("DemiHead ANARCHY read-only exam PASS")

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:
        self_test()
    elif len(sys.argv)==2:
        with open(sys.argv[1],encoding="utf-8") as f:
            print(json.dumps(inspect(json.load(f)),indent=2))
    else:
        raise SystemExit("usage: anarchy_inspection.py REPORT.json | --self-test")
