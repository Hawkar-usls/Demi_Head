"""R5.1 isolated synthetic strategy benchmark, not native JANUS."""
import hashlib, json, os, platform, random, resource, statistics, subprocess, sys, tempfile, time
from pathlib import Path

MODES = ('scan', 'index', 'shape', 'reuse')
VERSION = 'samurai_r51_v1'

def seal(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def environment():
    return [VERSION, platform.machine(), platform.release(), sys.version.split()[0], hashlib.sha256(Path(__file__).read_bytes()).hexdigest()]

def fixture(seed, family, n, q):
    rng = random.Random(seed)
    atoms = [(i, 'has', 'permit', i % 3, i % 5) for i in range(max(2, n // 2))]
    facts = []
    for i in range(n):
        a = atoms[i % len(atoms)] if family == 'pilot' else rng.choice(atoms)
        facts.append((a, bool(rng.randrange(2)), i % 11 != 0))
    queries = []
    for i in range(q):
        a = rng.choice(atoms)
        if family == 'shift' and i % 3 == 0:
            a = (*a[:4], 99)
        if family == 'repeat' and i % 4 != 0 and queries:
            a = queries[0]
        queries.append(a)
    return facts, queries

def decode(mask):
    return {1: 'TRUE', 2: 'FALSE'}.get(mask, 'UNKNOWN')

def solve(data, mode):
    facts, queries = data
    if mode == 'shape':
        mode = 'index' if len(facts) * len(queries) > len(facts) + len(queries) else 'scan'
    if mode == 'index':
        idx = {}
        for a, p, admitted in facts:
            if admitted:
                idx[a] = idx.get(a, 0) | (1 if p else 2)
        return [decode(idx.get(a, 0)) for a in queries]
    out = []
    for q in queries:
        mask = 0
        for a, p, admitted in facts:
            if admitted and a == q:
                mask |= 1 if p else 2
        out.append(decode(mask))
    return out

SIZES = ((8, 1), (32, 4), (128, 24), (384, 96))

def timed(fn):
    t = time.process_time_ns(); w = time.perf_counter_ns()
    result = fn()
    return result, (time.process_time_ns()-t)/1e6, (time.perf_counter_ns()-w)/1e6

def calibrate():
    routes, samples = {}, {}
    for j, (n, q) in enumerate(SIZES):
        batch = [fixture(100+i, 'pilot', n, q) for i in range(16)]
        costs = {m: [] for m in ('scan', 'index')}
        for i in range(5):
            for m in (('scan','index') if i%2==0 else ('index','scan')):
                _, cpu, _ = timed(lambda: [solve(t,m) for t in batch])
                costs[m].append(cpu/len(batch))
        med = {m: statistics.median(v) for m,v in costs.items()}
        routes[str(j)] = 'index' if med['index'] < 0.85*med['scan'] else 'scan'
        samples[str(j)] = med
    return {'environment':environment(),'routes':routes,'samples_ms_per_task':samples,'generation':0}

def load_policy(p, expected, age):
    if not isinstance(age,int) or isinstance(age,bool) or not 0 <= age <= 10:
        return None
    try:
        x=json.loads(p.read_text())
        if seal(x)!=expected or x['environment']!=environment() or x['generation']!=0:
            return None
        if set(x['routes'])!={str(i) for i in range(4)} or not all(m in ('scan','index') for m in x['routes'].values()):
            return None
        return x
    except (OSError, ValueError, KeyError, TypeError):
        return None

def workload():
    return [(j,fixture(10000+i,('shift','repeat','mixed')[i%3],*SIZES[j])) for i in range(120) for j in [i%4]]

def worker(mode,p,expected):
    start=time.perf_counter_ns()
    policy=load_policy(p,expected,0) if mode=='reuse' else None
    def run():
        out=[]
        for j,t in workload():
            chosen=policy['routes'][str(j)] if policy else ('shape' if mode=='reuse' else mode)
            out.extend(solve(t,chosen))
        return out
    out, batch_cpu, batch_wall=timed(run)
    result={'mode':mode,'count':len(out),'digest':seal(out),'batch_cpu_ms':batch_cpu,'batch_wall_ms':batch_wall,'worker_wall_ms':(time.perf_counter_ns()-start)/1e6,'cpu_ms':time.process_time()*1000,'max_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'policy_loaded':policy is not None}
    return result

def checks(p,expected):
    assert load_policy(p,expected,0) is not None
    assert load_policy(p,expected,11) is None
    assert load_policy(p,expected,True) is None
    assert load_policy(p,'0'*64,0) is None
    a=(1,'has','permit',0,0); b=(*a[:4],1)
    t=([(a,True,True),(a,False,True),(b,True,False)],[a,b])
    assert solve(t,'scan')==solve(t,'index')==['UNKNOWN','UNKNOWN']
    for _,t in workload():
        assert solve(t,'scan')==solve(t,'index')==solve(t,'shape')
    return 125

def main():
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'policy.json'
        def setup():
            x=calibrate()
            with p.open('x') as f:
                json.dump(x,f); f.flush(); os.fsync(f.fileno())
            return x
        policy,cal_cpu,cal_wall=timed(setup)
        expected=seal(policy); passed=checks(p,expected)
        runs=[]
        for i in range(3):
            for m in MODES[i:]+MODES[:i]:
                start=time.perf_counter_ns()
                r=json.loads(subprocess.check_output([sys.executable,__file__,'worker',m,str(p),expected]))
                r.update(repeat=i,parent_wall_ms=(time.perf_counter_ns()-start)/1e6); runs.append(r)
        assert len({r['digest'] for r in runs})==1
        assert all(r['policy_loaded'] for r in runs if r['mode']=='reuse')
        med={m:{k:statistics.median(r[k] for r in runs if r['mode']==m) for k in ('cpu_ms','parent_wall_ms','max_rss_kib','batch_cpu_ms')} for m in MODES}
        delta=min(med[m]['cpu_ms'] for m in ('scan','index','shape'))-med['reuse']['cpu_ms']
        result={'schema':VERSION,'environment':environment(),'checks':passed,'policy':policy,'policy_sha256':expected,'calibration_cpu_ms':cal_cpu,'calibration_wall_ms':cal_wall,'runs':runs,'medians':med,'break_even_batches_estimate':cal_cpu/delta if delta>0 else None,'native_admission':'HOLD','independent_holdout':False,'scope':'authored synthetic workloads; standalone Python prototype, not R4 JS runtime; worker CPU includes process startup and policy read; parent wall includes launch/exit; calibration measured separately; peak RSS not allocation delta'}
        print(json.dumps(result,indent=2))

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='worker':
        print(json.dumps(worker(sys.argv[2],Path(sys.argv[3]),sys.argv[4])))
    else:
        main()
