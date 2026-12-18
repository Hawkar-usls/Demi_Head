"""R6I: exhaustive diagnostic ablations + bounded AIFC-inspired post-freeze random challenge."""
import copy, hashlib, itertools, json, math, os, random, statistics as st, sys, time
from collections import Counter
from fractions import Fraction
from pathlib import Path
from tools import tachyon_r6h_conditional_regret as h
from tools import tachyon_r6g_juxtapose_spear as g
from tools import tachyon_r6f_pareto_spear as f
from tools import tachyon_r6e_adaptive_spear as e
from tools import tachyon_r6d_osiris_directed as d
from tools import tachyon_r6c_fractal_adaptive as c
from tools import tachyon_r6b_temporal_generalization as b

N=128; BITS=256; POLICY=(.03,.05)
AIFC="e349642eba1c5d2b39b841d85ce4be0e2836761e"
ROOT=Path("out/tachyon/r6i");ROOT.mkdir(parents=True,exist_ok=True)
KINDS=h.OLD+h.NEW
def enc(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return hashlib.sha256(enc(x)).hexdigest()
def save(name,x):
    p=ROOT/name;p.write_bytes(enc(x)+b"\n");return hashlib.sha256(p.read_bytes()).hexdigest()
def model():
    return h.train(h.bank(5000,140,h.OLD))
def stress(r,i):
    r=copy.deepcopy(r);rng=random.Random(2026113019+i);r["period"]*=rng.choice((.65,1.35))
    r["rows"]=[dict(v,receipt=v["receipt"]+rng.uniform(0,5)) for v in r["rows"] if rng.random()>.18]
    return r
def factorial(x):
    x=c.public(x);rows=b.admit(x["rows"],x["cutoff"]);out={};work=Counter()
    for horizon,strict in itertools.product((4,9),(False,True)):
        k=min(horizon,max(0,len(rows)-5));pre=rows[:-k] if k else rows;hold=rows[-k:] if k else []
        past=[r for r in pre if r["receipt"]<=pre[-1]["t"]] if strict and pre else pre
        truth=[r["value"] for r in hold];j=(len(hold)+2)//3
        cache={}
        for i in range(6):
            mode=("trend","fixed","trend","fixed","adaptive","adaptive")[i];local=i in (2,3,5)
            def fit(rr):
                if local:rr=rr[-max(4,(len(rr)+1)//2):]
                work["fit_calls"]+=1
                if len(rr)>=3:work["grid_fits"]+=18 if mode=="adaptive" else 1
                return c.fit(rr,x["period"],mode,rr[-1]["t"] if rr else x["target"])
            a=fit(past);z=fit(rows);cache[i]=([a(r["t"]) for r in hold],z(x["target"]))
        for six,third in itertools.product((False,True),repeat=2):
            ids=range(6) if six else (0,4,2,5)
            key=f"{'six' if six else 'four'}_hold{horizon}_{'strict' if strict else 'legacy'}_{'third' if third else 'all'}"
            out[key]=e.combine([cache[i] for i in ids],truth,slice(0,j) if third else slice(None))[1]
    return out,work
def diagnose(rows,m,bounds):
    p={};work=Counter();shadow=Counter();oracles=Counter();regret=Counter();counts=Counter();start=time.perf_counter()
    for r in rows:
        x=c.public(r);y=r["gold"]
        base,_=c.candidates(x);base=base["flat"]
        vals,w=factorial(x);work.update(w)
        assert abs(vals["four_hold4_legacy_all"]-base)<1e-10
        live,z=h.live(x,m,bounds,80,POLICY)
        vals["r6c"]=base;vals["r6h80"]=live["flat"]
        for k,v in vals.items():p.setdefault(k,[]).append(v)
        before=Counter(z.work)
        # Future gold used strictly after frozen predictions.
        loss={s:abs(y-z.merge(s)[1]) for s in g.SUBSETS}
        shadow.update(z.work-before)
        live_loss=abs(y-live["flat"])
        for cap in (8,44,80):
            allowed=[s for s in g.SUBSETS if len(s)<=(cap-8)//36]
            best=min(allowed,key=lambda s:(loss[s],len(s),s))
            oracles[str(cap)]+=loss[best]
            counts[str(cap)+":"+str(best)]+=1
        regret["selection80"]+=live_loss-min(loss.values())
        regret["full_six_minus_r6c"]+=loss[(4,5)]-abs(y-base)
        regret["oracle80_minus_r6c"]+=min(loss.values())-abs(y-base)
    scores={k:{"mae":b.mae(rows,v),"paired_vs_r6c":b.ci(rows,p["r6c"],v)} for k,v in p.items()}
    n=len(rows)
    return {"n":n,"scores":scores,"oracle_mae":{k:v/n for k,v in oracles.items()},"regret":{k:v/n for k,v in regret.items()},"oracle_routes":dict(counts),"factorial_work":dict(work),"oracle_extra_work":dict(shadow),"seconds":time.perf_counter()-start}
def oracle():
    m,bo,training=model();replay=h.bank(5500,60,h.OLD)+h.bank(5560,40,h.NEW)
    fresh=h.bank(6000,100,KINDS)
    assert not ({r["family"] for r in replay}&{r["family"] for r in fresh})
    result={"replay":diagnose(replay,m,bo),"fresh":diagnose(fresh,m,bo),"stress":diagnose([stress(r,i) for i,r in enumerate(fresh)],m,bo),"training":training}
    assert abs(result["replay"]["scores"]["r6c"]["mae"]-.5352227528817216)<1e-9
    assert abs(result["replay"]["scores"]["r6h80"]["mae"]-.5671044335203781)<1e-9
    save("oracle.json",result);print("R6I_ORACLE="+json.dumps(result,sort_keys=True),flush=True)
def freeze():
    m,bo,training=model();run=os.environ.get("GITHUB_RUN_ID","local");attempt=os.environ.get("GITHUB_RUN_ATTEMPT","0")
    # Local slot declaration; not an external certificate.
    slots=[{"trial":i,"state":"CREATED","run":run,"attempt":attempt} for i in range(1,N+1)]
    slot_hash=save("slots.json",slots)
    candidates=[];work=Counter();pos=0;start=time.perf_counter()
    # Fresh histories. Structured targets are only a positive control, not random targets.
    histories=iter(h.bank(10000,math.ceil(N*BITS/6),KINDS))
    for slot in slots:
        bits=0
        for j in range(BITS):
            r=next(histories);out,_=h.live(c.public(r),m,bo,80,POLICY)
            bit=int(out["flat"]>=0);bits=(bits<<1)|bit
            pos+=int(bit==int(r["gold"]>=0));work.update(out["work"])
        candidates.append({"trial":slot["trial"],"candidate":bits.to_bytes(32,"big").hex(),"K":1,"created_hash":digest(slot)})
    manifest={"id":"R6I_LOCAL_PRE_RETURN","run":run,"attempt":attempt,"aifc_ref":AIFC,"source_commit":os.environ.get("GITHUB_SHA","local"),"slots_file_sha256":slot_hash,"candidates":candidates,"bits":BITS,"N":N,"positive_control_correct_bits":pos,"positive_control_total_bits":N*BITS,"work":dict(work),"training":training,"seconds":time.perf_counter()-start,"external_quorum":False}
    sha=save("freeze.json",manifest);print("R6I_FREEZE="+json.dumps({"sha256":sha,"N":N,"bits":BITS,"positive_control_correct_bits":pos,"work":dict(work)},sort_keys=True),flush=True)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"],"a") as ff:ff.write("freeze_sha="+sha+"\n")
def challenge():
    # Import actual source-pinned AIFC frontier. No fake external evidence.
    sys.path.insert(0,str(Path("aifc/reference/verifier").resolve()))
    from frontier import exact_hit_cap, validate_canonical_rational, validate_candidate_generation_profile, zero_cap_outcome
    path=ROOT/"freeze.json";raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    assert sha==os.environ["EXPECTED_FREEZE_SHA"]
    m=json.loads(raw);slots=json.loads((ROOT/"slots.json").read_bytes())
    assert hashlib.sha256((ROOT/"slots.json").read_bytes()).hexdigest()==m["slots_file_sha256"]
    assert m["run"]==os.environ["GITHUB_RUN_ID"] and m["attempt"]==os.environ["GITHUB_RUN_ATTEMPT"]
    assert len(m["candidates"])==len(slots)==N and m["bits"]==BITS
    for i,(r,s) in enumerate(zip(m["candidates"],slots),1):
        assert r["trial"]==s["trial"]==i and r["K"]==1 and r["created_hash"]==digest(s)
        assert len(bytes.fromhex(r["candidate"]))==32 and r["candidate"]==bytes.fromhex(r["candidate"]).hex()
    # No targets generated before all manifest checks pass. Separate runner, common controller.
    target_rows=[];matches=0;agreement=0
    for r in m["candidates"]:
        target=os.urandom(32);cand=bytes.fromhex(r["candidate"]);hit=cand==target
        eq=BITS-(int.from_bytes(cand,"big")^int.from_bytes(target,"big")).bit_count()
        matches+=hit;agreement+=eq
        target_rows.append({"trial":r["trial"],"target":target.hex(),"candidate":r["candidate"],"exact_match":hit,"equal_bits":eq,"terminal":"LOCAL_DIAGNOSTIC_ONLY__NOT_ADMITTED"})
    check,p=validate_canonical_rational({"numerator_dec":"1","denominator_dec":str(2**BITS),"canonical_reduced":True})
    assert check.ok and p==Fraction(1,2**BITS)
    assert exact_hit_cap(1,p)==p and exact_hit_cap(2,p)==2*p
    assert not zero_cap_outcome(Fraction(0),True).ok
    blocked=validate_candidate_generation_profile({"schema":"AIFC/candidate-generation-profile/v1","created_slot_certificate_hash":"0"*64,"candidate_set_cardinality_upper_bound":1,"selection_freedom":{"hidden_pool_exclusion_basis":"Local only"},"unresolved_assumptions":["No external certified slot, no independent witness, no certified entropy"],"external_evidence":[],"admission_status":"NOT_ADMITTED"})
    assert not blocked.ok
    # Hypothetical scale only; not admitted p_i. Fixed horizon, one candidate per target.
    union=Fraction(N,2**BITS)
    summary={"N":N,"bits":BITS,"exact_matches":matches,"equal_bits":agreement,"total_bits":N*BITS,"freeze_sha256":sha,"conditional_iid_uniform_union_bound":str(union),"conditional_bound_float":float(union),"external_quorum":False,"entropy_certified":False,"aifc_frontier_profile_rejection":blocked.code,"adapter_grade":"NOT_ADMITTED","physical_interpretation":"NO_AUTOMATIC_PHYSICAL_RETROCAUSALITY_CLAIM","source":"OS CSPRNG, common GitHub controller","targets":target_rows}
    save("challenge.json",summary);print("R6I_AIFC="+json.dumps({k:v for k,v in summary.items() if k!="targets"},sort_keys=True),flush=True)
if __name__=="__main__":
    {"oracle":oracle,"freeze":freeze,"challenge":challenge}[sys.argv[1]]()
