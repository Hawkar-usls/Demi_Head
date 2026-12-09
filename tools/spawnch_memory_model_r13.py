"""SPAWNCH R1.3: real historical measurements and a bounded online fatigue predictor.
Local TACHYON/ANARCHY/AUTODIDACT reference adapters; no production claims."""
import math
SCALE=.0005
CAP=4096
def feature(n,phase,history):
    last=history[-1]
    return [1.,n/CAP,float(phase=="CONTRACT"),min(2.,last["solver_seconds"]/last["active"]/SCALE),
            min(1.,last["rss_kib"]/(512*1024)),min(1.,last["cooldown_seconds"]/1.5)]
def inference(w,x,n):
    return n*SCALE*min(4.,max(.05,sum(a*b for a,b in zip(w,x))))
def update(w,x,n,actual):
    target=actual/n/SCALE
    pred=sum(a*b for a,b in zip(w,x))
    grad=max(-2.,min(2.,pred-target))
    return [max(-4.,min(4.,a-.025*(grad*b+.001*a))) for a,b in zip(w,x)]
def seed(history):
    if len(history)<2:raise ValueError("history required")
    w=[.6,0.,0.,0.,0.,0.]
    for _ in range(16):
        for i in range(1,len(history)):
            r=history[i];x=feature(r["active"],r["phase"],history[:i])
            w=update(w,x,r["active"],r["solver_seconds"])
    return w
def fatigue(rows):
    peaks=[r for r in rows if r["phase"]=="EXPAND" and r["active"]==CAP]
    if not peaks:return {"status":"UNKNOWN","peaks":[]}
    base=peaks[0]["solver_seconds"]/CAP
    values=[{"cycle":r["cycle"],"rate_seconds_per_agent":r["solver_seconds"]/CAP,
             "slowdown_ratio":r["solver_seconds"]/CAP/base,
             "rss_kib":r["rss_kib"],"cooldown_seconds":r["cooldown_seconds"],
             "quality":r["valid_sat"]/CAP} for r in peaks]
    alert=any(v["slowdown_ratio"]>1.10 or v["quality"]<.99 for v in values)
    return {"status":"ALERT_REFERENCE" if alert else "NO_THRESHOLD_BREACH_REFERENCE",
            "peaks":values,"threshold":1.10,"scope":"within-run repeated equal-size SAT workload; not causal proof of fatigue"}
def admission(errors,baselines):
    if not errors or len(errors)!=len(baselines):raise ValueError("paired forecasts required")
    a=sum(errors)/len(errors);b=sum(baselines)/len(baselines)
    return {"candidate_mae_seconds":a,"baseline_mae_seconds":b,
            "reference_gain":a<b,"production_admission":"HOLD",
            "independent_exam_required":True}
