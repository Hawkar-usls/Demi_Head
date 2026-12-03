"""NIMB R2.1: isolated continuity reference; standard library only."""
import hashlib, json, sqlite3, subprocess, sys, tempfile, random, time, os
from pathlib import Path
from contextlib import closing

LIMIT = 1237183127957274624

def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def connect(path):
    c=sqlite3.connect(path, timeout=10, isolation_level=None)
    c.execute('PRAGMA synchronous=FULL')
    return c

def init(path):
    with closing(connect(path)) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript("CREATE TABLE IF NOT EXISTS log(id TEXT PRIMARY KEY, body TEXT NOT NULL); CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT,'immutable'); END; CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT,'immutable'); END;")

def validate(e):
    if set(e)!={'cell','rank','attempt','phase','value','class','admitted'} or not isinstance(e['cell'],str) or not e['cell'] or type(e['rank']) is not int or not 0<=e['rank']<LIMIT or not isinstance(e['attempt'],str) or not e['attempt'] or e['phase'] not in ('START','SUCCESS','FAILURE','INTERRUPTED') or e['class']!='SIMULATION' or e['admitted'] is not False:
        raise ValueError('invalid receipt')
    canonical(e)

def event(cell,rank,attempt,phase,value=None):
    return dict(cell=cell,rank=rank,attempt=attempt,phase=phase,value=value,**{'class':'SIMULATION','admitted':False})

def insert(c,e):
    validate(e); h=digest(e); body=canonical(e)
    c.execute('INSERT OR IGNORE INTO log VALUES (?,?)',(h,body))
    if c.execute('SELECT body FROM log WHERE id=?',(h,)).fetchone()[0]!=body: raise ValueError('collision')
    return h

def append(path,e):
    with closing(connect(path)) as c:
        c.execute('BEGIN IMMEDIATE'); h=insert(c,e); c.commit(); return h

def read(path):
    with closing(connect(path)) as c: rows=c.execute('SELECT id,body FROM log ORDER BY id').fetchall()
    out={}
    for h,b in rows:
        e=json.loads(b); validate(e)
        if digest(e)!=h or canonical(e)!=b: raise ValueError('corrupt receipt')
        out[h]=e
    return out

def merge(dst, packets):
    # Atomic import of validated, content-addressed records, preserving conflicts.
    with closing(connect(dst)) as c:
        c.execute('BEGIN IMMEDIATE')
        for h,e in packets.items():
            if digest(e)!=h: raise ValueError('digest mismatch')
            insert(c,e)
        c.commit()

def summarize(records):
    groups={}
    for e in records.values(): groups.setdefault((e['cell'],e['rank'],e['attempt']),[]).append(e)
    return {'pending':sum(any(e['phase']=='START' for e in es) and not any(e['phase']!='START' for e in es) for es in groups.values()),'conflicts':sum(len([e for e in es if e['phase']!='START'])>1 for es in groups.values()),'negative':sum(e['phase']=='FAILURE' for e in records.values())}

def cell(path,name,rank,attempt,mode):
    init(path); append(path,event(name,rank,attempt,'START'))
    e=event(name,rank,attempt,'FAILURE' if rank%2 else 'SUCCESS',{'synthetic':rank%7})
    with closing(connect(path)) as c:
        c.execute('BEGIN IMMEDIATE'); insert(c,e)
        if mode=='before': os._exit(71)
        c.commit()
        if mode=='after': os._exit(72)

def fair_order(scores):
    # Reserve every third selection for oldest pending item; no removal of unevaluated jobs.
    pending=list(range(len(scores))); out=[]
    while pending:
        i=pending[0] if len(out)%3==2 else max(pending,key=lambda j:(scores[j],-j))
        pending.remove(i); out.append(i)
    return out

def forecast_exam():
    # Predefined synthetic regimes; training and evaluation seeds disjoint.
    rng=random.Random(2101); train=[]
    for _ in range(512):
        x,z=rng.random(),rng.random(); train.append((x,z,0.5*x+0.5*z))
    # Fit weights using grid search, with cost included in forecast CPU accounting.
    start=time.process_time_ns(); w=min((i/20 for i in range(21)),key=lambda w:sum((w*x+(1-w)*z-y)**2 for x,z,y in train)); fit_ns=time.process_time_ns()-start
    result={}
    for regime in ('matched','shifted','null'):
        rng=random.Random(2102); r=random.Random(2103); totals={k:0.0 for k in ('forecast','greedy','random','oracle')}; cost={k:0 for k in ('forecast','greedy','random')}
        for _ in range(128):
            rows=[(rng.random(),rng.random(),rng.random()) for j in range(32)]
            truth=[(0.5*x+0.5*z if regime=='matched' else x if regime=='shifted' else n) for x,z,n in rows]
            for k in cost:
                t=time.process_time_ns()
                ids=(sorted(range(32),key=lambda i:-(w*rows[i][0]+(1-w)*rows[i][1]))[:8] if k=='forecast' else sorted(range(32),key=lambda i:-rows[i][0])[:8] if k=='greedy' else r.sample(range(32),8))
                totals[k]+=sum(truth[i] for i in ids); cost[k]+=time.process_time_ns()-t
            totals['oracle']+=sum(sorted(truth,reverse=True)[:8])
        result[regime]={'utility':totals,'regret':{k:totals['oracle']-v for k,v in totals.items()},'selection_cpu_ns':cost,'evaluations_per_policy':1024}
    return {'train_rows':512,'fit_cpu_ns':fit_ns,'weight':w,'regimes':result,'scope':'synthetic; equal evaluation count, measured selection CPU but not equal total resource budget'}

def exam():
    checks={}
    def check(k,v):
        checks[k]=bool(v)
        if not v: raise AssertionError(k)
    with tempfile.TemporaryDirectory() as tmp:
        a,b,d,e=[str(Path(tmp)/x) for x in ('a.db','b.db','union.db','reverse.db')]
        for p in (a,b,d,e): init(p)
        def launch(path,name,rank,attempt,mode): return subprocess.Popen([sys.executable,__file__,'cell',path,name,str(rank),attempt,mode])
        ps=[launch(a,'A',0,'one','before'),launch(b,'B',1,'one','after')]
        codes=[p.wait(timeout=10) for p in ps]; check('process_exit_codes',codes==[71,72])
        A,B=read(a),read(b); check('before_commit_rollback',len(A)==1 and summarize(A)['pending']==1)
        check('after_commit_survives',len(B)==2 and summarize(B)['negative']==1)
        check('separate_cells',all(x['cell']=='A' for x in A.values()) and all(x['cell']=='B' for x in B.values()))
        check('resume',launch(a,'A',0,'one','normal').wait(timeout=10)==0 and len(read(a))==2)
        check('replay',launch(b,'B',1,'one','normal').wait(timeout=10)==0 and read(b)==B)
        A=read(a); merge(d,A); merge(d,B); merge(e,B); merge(e,A)
        check('union_exact',read(d)==A|B and len(read(d))==4)
        check('order_independent',read(d)==read(e)); merge(d,A); check('idempotent',len(read(d))==4)
        conflict=event('B',1,'one','SUCCESS',{'contradiction':True}); append(b,conflict); merge(d,read(b))
        check('conflict_retention',len(read(d))==5 and summarize(read(d))['conflicts']==1)
        before=read(d); valid=event('C',2,'one','START'); invalid={**valid,'admitted':True}
        try: merge(d,{digest(valid):valid,digest(invalid):invalid}); rejected=False
        except ValueError: rejected=True
        check('atomic_invalid_import',rejected and read(d)==before)
        try: merge(d,{'wrong':valid}); rejected=False
        except ValueError: rejected=True
        check('hash_rejection',rejected and read(d)==before)
        check('reopen',read(d)==before and summarize(before)['pending']==0)
        with closing(connect(d)) as c:
            try: c.execute('DELETE FROM log'); rejected=False
            except sqlite3.DatabaseError: rejected=True
        check('delete_rejected',rejected and read(d)==before)
    scores=list(range(99)); order=fair_order(scores)
    check('fair_complete',len(order)==99 and set(order)==set(range(99)))
    check('fair_oldest',order[2]==0 and order[5]==1)
    check('fair_no_duplicate',len(set(order))==len(order))
    bench=forecast_exam(); m=bench['regimes']['matched']; s=bench['regimes']['shifted']
    check('forecast_matched',m['utility']['forecast']>m['utility']['greedy'])
    check('shift_negative_retained',s['utility']['forecast']<s['utility']['greedy'])
    return {'checks':checks,'passed':sum(checks.values()),'total':len(checks),'benchmark':bench,'status':'LOCAL_PROCESS_REFERENCE_PASS__DISTRIBUTED_HOST_HOLD__NATIVE_HOLD'}

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='cell': cell(sys.argv[2],sys.argv[3],int(sys.argv[4]),sys.argv[5],sys.argv[6])
    else: print(json.dumps(exam(),indent=2))
