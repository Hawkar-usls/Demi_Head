"""SAMURAI R5.2: resident symbolic lookup benchmark; no native effects."""
import argparse
import hashlib
import json
import random
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

MODES = ('scan', 'index', 'shape', 'adaptive')
ARMOR_BLOB = '37da812307efc8c9ffeb1ec866b9cb102facf352'
VERSION = 'samurai_r52_v1'

def seal(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def decode(mask):
    return ('UNKNOWN', 'TRUE', 'FALSE', 'UNKNOWN')[mask]

def scan(facts, queries):
    out = []
    for q in queries:
        mask = 0
        for a, p, kind in facts:
            if kind == 'synthetic' and a == q:
                mask |= 1 if p else 2
        out.append(decode(mask))
    return out

def build(facts):
    idx = {}
    for a, p, kind in facts:
        if kind == 'synthetic':
            idx[a] = idx.get(a, 0) | (1 if p else 2)
    return idx

def session(facts, batches, mode):
    """Facts are immutable tuples local to one snapshot; index never crosses snapshots."""
    if mode not in MODES:
        raise ValueError('MODE_HOLD')
    idx = None
    out, routes = [], {'scan': 0, 'index': 0, 'build': 0}
    work = 0
    n = len(facts)
    for queries in batches:
        q = len(queries)
        # Shape knows only the current batch; adaptive tracks cumulative work.
        use = mode == 'index' or (mode == 'shape' and n*q > n+q)
        if mode == 'adaptive':
            use = n*q > n+q or work+n*q > 2*(n+q)
        if idx is None and use:
            idx = build(facts)
            routes['build'] += 1
        if idx is not None:
            out.extend(decode(idx.get(a, 0)) for a in queries)
            routes['index'] += 1
        else:
            out.extend(scan(facts, queries))
            routes['scan'] += 1
            work += n*q
    return out, routes

def workload(seed, count):
    rng = random.Random(seed)
    for i in range(count):
        n = (8, 32, 96, 192)[i%4]
        family = i%3
        atoms = [(j, 'has', 'permit', j%3, j%5) for j in range(max(2,n//2))]
        facts = tuple((rng.choice(atoms), bool(rng.randrange(2)), 'external' if j%11==0 else 'synthetic') for j in range(n))
        batches = []
        for b in range((1, 4, 12)[family]):
            q = (1, 2, 16, 48)[(i+b)%4] if family == 2 else 1
            queries = []
            for k in range(q):
                a = rng.choice(atoms)
                if k%7==0 and b%2==0:
                    a = (*a[:4],99)
                queries.append(a)
            batches.append(tuple(queries))
        yield facts, tuple(batches)

def checks():
    a=(1,'has','permit',0,0); b=(*a[:4],1); c=(2,'has','permit',0,0)
    facts=((a,True,'synthetic'),(a,False,'synthetic'),(b,True,'external'))
    count=0
    for m in MODES:
        assert session(facts,((a,b,c),),m)[0]==['UNKNOWN']*3; count+=1
        assert session(((a,True,'synthetic'),),((a,),),m)[0]==['TRUE']; count+=1
        assert session(((a,False,'synthetic'),),((a,),),m)[0]==['FALSE']; count+=1
    for f,batches in workload(52,120):
        ref=session(f,batches,'scan')[0]
        for m in MODES[1:]:
            assert session(f,batches,m)[0]==ref; count+=1
    assert session(((a,True,'synthetic'),),((a,),),'adaptive')[1]['build']==0;count+=1
    assert session(facts,((a,b,c),)*8,'adaptive')[1]['build']==1;count+=1
    return count

def worker(mode, seed, count):
    c=time.process_time_ns(); w=time.perf_counter_ns()
    h=hashlib.sha256(); routes={'scan':0,'index':0,'build':0}; answers=cycles=0
    for f,b in workload(seed,count):
        out,r=session(f,b,mode)
        h.update(json.dumps(out,separators=(',',':')).encode()+b'\n')
        answers+=len(out);cycles+=len(b)
        for k in routes: routes[k]+=r[k]
    return {'mode':mode,'seed':seed,'snapshots':count,'cycles':cycles,'answers':answers,'digest':h.hexdigest(),'routes':routes,'resident_cpu_ms':(time.process_time_ns()-c)/1e6,'resident_wall_ms':(time.perf_counter_ns()-w)/1e6,'max_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'native_admission':'HOLD'}

def main(count,repeats):
    passed=checks();runs=[]
    for i in range(repeats):
        for m in MODES[i%4:]+MODES[:i%4]:
            start=time.perf_counter_ns()
            r=json.loads(subprocess.check_output([sys.executable,__file__,'--worker',m,'52002',str(count)]))
            r.update(repeat=i,parent_wall_ms=(time.perf_counter_ns()-start)/1e6);runs.append(r)
    assert len({r['digest'] for r in runs})==1
    med={m:{k:statistics.median(r[k] for r in runs if r['mode']==m) for k in ('resident_cpu_ms','resident_wall_ms','parent_wall_ms','max_rss_kib')} for m in MODES}
    print(json.dumps({'schema':VERSION,'checks':passed,'runs':runs,'medians':med,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'armor_authority_blob':ARMOR_BLOB,'independent':False,'native_admission':'HOLD','scope':'Authored synthetic held-out seeds; fixed prewritten policies, no neural training. CPU includes fixture generation, routing, index builds, lookups and output hashing within one resident process; excludes interpreter startup; parent wall includes launch/exit. No external truth or effects.'},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',nargs=3);p.add_argument('--count',type=int,default=600);p.add_argument('--repeats',type=int,default=3);a=p.parse_args()
    if a.worker:
        m,s,n=a.worker;print(json.dumps(worker(m,int(s),int(n))))
    else:main(a.count,a.repeats)
