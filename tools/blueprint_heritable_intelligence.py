"""R2.1 cold weight-only rehearsal on actual R1.2/R1.4 checkpoints.
No Copilot/teacher data, no new learning, no promotion. Prepare outside cold runner.
"""
import argparse, hashlib, json, os, shutil, sys, time, socket
from pathlib import Path

PARENT="a7c12d377ad121234ca15817dfffa29b6679a448c192d8b826a77b132e3959f4"
CANDIDATE="929640d0682d6fcb49f665cb926ad198b9205269d2cbd30e91870a7cca16534b"
R19_HEAD="f12ba1a335850119a54aff833c308b0185b44257"
GOLEM={"teacher":"46a5d13e6d2b23fbddd0c2756acf4dfad371bd94","distillation":"28cb026d0f1d0d76544aba61a5258a9f4a7c8cc6","homeostasis":"6df102e455f57862b77ca01789cc5f44821c03e8"}
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,x):p.write_text(json.dumps(x,sort_keys=True,indent=2,allow_nan=False)+"\n")
def prepare(a):
    import blueprint_visual_discovery as vd
    import blueprint_visual_autodidact as va
    import blueprint_visual_learning as vl
    protect,_,_=vd.setup(a)
    r19=json.loads((a.r19/"settlement.json").read_text())
    assert r19["source_commit"]==R19_HEAD and str(r19["run_id"])=="48639035945"
    assert r19["decision"]=="HOLD_NO_SAFE_CAUSAL_ADVANTAGE" and r19["parent_sha256"]==CANDIDATE
    assert r19["metrics"]["test_counts"]=={"GAIN":0,"NEUTRAL":3,"REGRESSION":9}
    r16=json.loads((a.r16/"report.json").read_text())
    assert r16["selected_sha256"]==CANDIDATE and va.sha(a.r16/"selected.pt")==CANDIDATE
    bank=vd.materialize(vd.build_manifest())
    protect["r15"]=sum([bank[f]["final"] for f in vd.FAMILIES],[])
    d=json.loads((a.r16/"discovery.json").read_text())
    protect["r16"]=va.rows([d["macros"][k]["spec"] for k in ("XOR","NOT_A")])
    assert va.sha(a.r12/"candidate.pt")==PARENT and va.sha(a.prior/"selected.pt")==CANDIDATE
    # Carry only evaluation rows, not the original training examples, retrieval indices, or provider data.
    a.out.mkdir(exist_ok=False)
    (a.out/"tools").mkdir();(a.out/"probes").mkdir()
    for p in ("tools/blueprint_head.py","tools/blueprint_monkey.py","tools/blueprint_visual_learning.py","tools/blueprint_heritable_intelligence.py","probes/patch_proposal_evaluator.py"):
        shutil.copyfile(ROOT/p,a.out/p)
    shutil.copyfile(a.nimb,a.out/"tools/temporal_address.py")
    shutil.copyfile(a.r12/"candidate.pt",a.out/"parent.pt")
    shutil.copyfile(a.prior/"selected.pt",a.out/"candidate.pt")
    put(a.out/"exam.json",protect)
    files={str(p.relative_to(a.out)):sha(p) for p in a.out.rglob("*") if p.is_file()}
    put(a.out/"manifest.json",{"schema":"janus.blueprint.r21.cold_manifest.v1","files":files,
         "source_commit":os.environ["SOURCE_HEAD"],"run_id":os.environ["GITHUB_RUN_ID"],
         "parent_sha256":PARENT,"candidate_sha256":CANDIDATE,"golem_reference_pins":GOLEM,
         "r19_evidence_sha256":sha(a.r19/"settlement.json"),
         "scope":"previously examined graph tasks, historical non-Copilot weights; teacher-specific gate remains HOLD"})
    print("R21_PREPARED",json.dumps({"groups":{k:len(v) for k,v in protect.items()},"manifest":sha(a.out/"manifest.json")}))

def cold(a):
    import torch
    import blueprint_visual_learning as vl
    import temporal_address as nimb
    root=ROOT
    m=json.loads((root/"manifest.json").read_text())
    assert m["schema"]=="janus.blueprint.r21.cold_manifest.v1"
    files={str(p.relative_to(root)):sha(p) for p in root.rglob("*") if p.is_file() and p.name!="manifest.json"}
    assert files==m["files"]
    assert sha(root/"parent.pt")==m["parent_sha256"]==PARENT
    assert sha(root/"candidate.pt")==m["candidate_sha256"]==CANDIDATE
    # GitHub runner creates a new network namespace, stripped environment and a clean staging directory.
    interfaces=sorted(name for _,name in socket.if_nameindex())
    assert set(interfaces)=={"lo"}, "NETWORK_NAMESPACE_REQUIRED"
    assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","COPILOT_TOKEN","OPENAI_API_KEY"))
    assert not (root/"training.json").exists()
    groups=json.loads((root/"exam.json").read_text())
    assert set(groups)=={"r12","r13","r14","r15","r16"}
    vl.seed()
    model=vl.GraphNet()
    def eval_weights(path):
        model.load_state_dict(torch.load(path,weights_only=True));model.eval()
        t=time.process_time()
        out={k:vl.assess(model,v) for k,v in groups.items()}
        return out,time.process_time()-t
    b,tb=eval_weights(root/"parent.pt")
    c,tc=eval_weights(root/"candidate.pt")
    restored,tr=eval_weights(root/"parent.pt")
    assert restored==b and sha(root/"parent.pt")==PARENT and sha(root/"candidate.pt")==CANDIDATE
    parent=torch.load(root/"parent.pt",weights_only=True);child=torch.load(root/"candidate.pt",weights_only=True)
    changed=sum(int((v!=parent[k]).sum()) for k,v in child.items());assert changed>0
    losses={k:sum(x and not y for x,y in zip(b[k]["per_case"],c[k]["per_case"])) for k in b}
    assert b["r14"]["correct"]==110 and c["r14"]["correct"]==126 and c["r14"]["total"]==128
    # Retention claims apply only to the named historical protected cohorts.
    success=not any(losses[k] for k in ("r12","r13","r14"))
    result={"schema":"janus.blueprint.r21.cold_result.v1","manifest_sha256":sha(root/"manifest.json"),
            "source_commit":m["source_commit"],"run_id":m["run_id"],"scope":m["scope"],
            "parent_sha256":PARENT,"candidate_sha256":CANDIDATE,"changed_parameters":changed,
            "before":b,"after":c,"losses":losses,"rollback_exact_scores":restored==b,
            "cpu_seconds":{"parent":tb,"candidate":tc,"restored":tr},
            "network_interfaces":interfaces,"optimizer_updates":0,
            "teacher_calls":0,"teacher_derived_skill_verified":False,"native_weights_reproduced":True,
            "decision":"HISTORICAL_WEIGHT_ONLY_REPLAY" if success else "HOLD_RETENTION",
            "production":False,"gs_delta":0}
    a.out.mkdir(exist_ok=False)
    put(a.out/"report.json",result)
    ledger=nimb.Ledger()
    p=ledger.append("GENESIS","r12-parent",{"parents":[],"checkpoint_sha256":PARENT,"evidence_sha256":result["manifest_sha256"],"outcome":"OBSERVED"})
    q=ledger.append("ADVANCE","r14-reload",{"parents":[p["id"]],"checkpoint_sha256":CANDIDATE,"evidence_sha256":sha(a.out/"report.json"),"outcome":"OBSERVED"})
    ledger.append("FORK","r12-exact-restoration",{"parents":[p["id"]],"checkpoint_sha256":PARENT,"evidence_sha256":sha(a.out/"report.json"),"outcome":"OBSERVED"})
    journal=ledger.document();assert nimb.verified(journal) and nimb.Ledger(journal["events"]).document()==journal
    put(a.out/"nimb.json",journal)
    print("R21_COLD",json.dumps({k:v for k,v in result.items() if k not in ("before","after")},sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["prepare","cold"])
    for name in ("prior","r12","r13","r16","r19","catalog","journal","ego","nimb","out"):
        p.add_argument("--"+name,type=Path,required=name=="out")
    a=p.parse_args();(prepare if a.mode=="prepare" else cold)(a)
