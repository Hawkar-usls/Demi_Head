"""NIMB R2 isolated reference: SQLite journal, branching, synthetic forecast exam."""
import hashlib, json, sqlite3, random, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

LIMIT = 1237183127957274624

def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

class Journal:
    def __init__(self, path):
        self.path = str(path)
        with closing(self.connect()) as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript('''CREATE TABLE IF NOT EXISTS states(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS branches(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, key TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_key ON events(key);''')
            for t in ('states','branches','events'):
                for op in ('UPDATE','DELETE'):
                    c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_{op} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'append only'); END")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=15,isolation_level=None)
        c.execute('PRAGMA synchronous=FULL')
        return c
    def put(self, table, body, key=None):
        assert table in ('states','branches','events')
        s=canonical(body); ident=digest(body)
        with closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            if table=='branches':
                for t,k in (('states','state'),('branches','parent')):
                    if body[k] is not None and not c.execute(f'SELECT 1 FROM {t} WHERE id=?',(body[k],)).fetchone():
                        raise ValueError('missing '+k)
            if table=='events' and not c.execute('SELECT 1 FROM branches WHERE id=?',(body['branch'],)).fetchone():
                raise ValueError('missing branch')
            if table=='events': c.execute('INSERT OR IGNORE INTO events VALUES (?,?,?)',(ident,key,s))
            else: c.execute(f'INSERT OR IGNORE INTO {table} VALUES (?,?)',(ident,s))
            if c.execute(f'SELECT body FROM {table} WHERE id=?',(ident,)).fetchone()[0]!=s: raise ValueError('digest collision')
            c.commit()
        return ident
    def state(self, value): return self.put('states',value)
    def fork(self, rank, state, parent=None, nonce='initial'):
        if type(rank) is not int or not 0<=rank<LIMIT or not isinstance(state,str) or not state or not isinstance(nonce,str) or not nonce: raise ValueError('invalid fork')
        return self.put('branches',{'rank':str(rank),'state':state,'parent':parent,'nonce':nonce})
    def record(self, branch, attempt, status, result):
        if not isinstance(attempt,str) or not attempt or status not in ('SUCCESS','FAILURE','TIMEOUT','ABORTED','DEFERRED'): raise ValueError('invalid event')
        body={'branch':branch,'attempt':attempt,'status':status,'result':result,'evidence_class':'SIMULATION','admission':False}
        return self.put('events',body,digest([branch,attempt]))
    def memory(self):
        with closing(self.connect()) as c:
            rows=c.execute('SELECT id,key,body FROM events ORDER BY id').fetchall()
        return {'events':[{'id':i,**json.loads(b)} for i,k,b in rows], 'conflicts':sorted(k for k in {r[1] for r in rows} if sum(r[1]==k for r in rows)>1)}
    def restore(self, branch, checkpoint, nonce):
        with closing(self.connect()) as c:
            row=c.execute('SELECT body FROM branches WHERE id=?',(branch,)).fetchone()
        if row is None: raise ValueError('missing branch')
        # Restore only a checkpoint on this branch's ancestry.
        b=json.loads(row[0]); cur=b
        while cur['state']!=checkpoint:
            if cur['parent'] is None: raise ValueError('checkpoint outside ancestry')
            with closing(self.connect()) as c:
                cur=json.loads(c.execute('SELECT body FROM branches WHERE id=?',(cur['parent'],)).fetchone()[0])
        return self.fork(int(b['rank']),checkpoint,branch,nonce)

def benchmark():
    # Synthetic only. Forecast fitted on separate seed; exact same evaluation quota.
    train=random.Random(1202); xs=[(train.random(),train.random()) for _ in range(512)]
    # Coefficients learned by ordinary one-variable least squares from training outcomes.
    ys=[0.75*x+0.25*z for x,z in xs]; mx=sum(x for x,z in xs)/len(xs); my=sum(ys)/len(ys)
    slope=sum((x-mx)*(y-my) for (x,z),y in zip(xs,ys))/sum((x-mx)**2 for x,z in xs)
    intercept=my-slope*mx
    rng=random.Random(1203); totals={p:0.0 for p in ('forecast','random','oracle')}; errors=[]
    for _ in range(128):
        rows=[(rng.random(),rng.random()) for j in range(32)]
        truth=[0.75*x+0.25*z for x,z in rows]; pred=[intercept+slope*x for x,z in rows]
        ix={'forecast':sorted(range(32),key=lambda i:-pred[i])[:8], 'random':rng.sample(range(32),8), 'oracle':sorted(range(32),key=lambda i:-truth[i])[:8]}
        for p,idx in ix.items(): totals[p]+=sum(truth[i] for i in idx)
        errors.extend((a-b)**2 for a,b in zip(pred,truth))
    return {'episodes':128,'candidates_per_episode':32,'evaluations_per_policy':1024,'training_rows':512,'forecast_mse':sum(errors)/len(errors),'utility':totals,'regret':{p:totals['oracle']-v for p,v in totals.items()},'cost_scope':'equal number of selected synthetic evaluations only; fitting and scoring overhead not equalized; oracle diagnostic only'}

def exam():
    checks={}
    def check(name, condition):
        checks[name]=bool(condition)
        if not condition: raise AssertionError(name)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'nimb.db'; j=Journal(path); s0=j.state({'x':0}); s1=j.state({'x':1}); root=j.fork(0,s0); child=j.fork(0,s1,root)
        check('content_addressed',j.state({'x':0})==s0 and s0!=s1)
        check('branch_addressed',j.fork(0,s0)==root and child!=root)
        def work(i):
            k=Journal(path); b=k.fork(i,s1,root); return k.record(b,'try','FAILURE' if i%2 else 'SUCCESS',{'i':i})
        with ThreadPoolExecutor(max_workers=4) as pool: ids=list(pool.map(work,range(64)))
        check('parallel_64_unique',len(set(ids))==64 and len(j.memory()['events'])==64)
        with ThreadPoolExecutor(max_workers=4) as pool: replay=list(pool.map(work,range(64)))
        check('replay_idempotent',ids==replay and len(j.memory()['events'])==64)
        check('negative_preserved',sum(e['status']=='FAILURE' for e in j.memory()['events'])==32)
        before=j.memory(); restored=j.restore(child,s0,'restore-1'); check('restore_keeps_memory',restored!=root and j.memory()==before)
        check('reopen_persistent',Journal(path).memory()==before)
        branch=j.fork(0,s1,root); j.record(branch,'try','FAILURE',{'different':True})
        check('conflict_retained',len(j.memory()['events'])==65 and len(j.memory()['conflicts'])==1)
        with closing(j.connect()) as c:
            c.execute('BEGIN IMMEDIATE'); c.execute('INSERT INTO states VALUES (?,?)',('uncommitted','{}'))
        with closing(j.connect()) as c: check('uncommitted_rollback',c.execute('SELECT 1 FROM states WHERE id=?',('uncommitted',)).fetchone() is None)
        def reject(fn):
            try: fn(); return False
            except (ValueError,sqlite3.DatabaseError): return True
        check('bounds',reject(lambda:j.fork(LIMIT,s0)))
        check('missing_state',reject(lambda:j.fork(1,'missing')))
        check('missing_parent',reject(lambda:j.fork(1,s0,'missing')))
        check('missing_event_branch',reject(lambda:j.record('missing','try','SUCCESS',{})))
        check('foreign_checkpoint',reject(lambda:j.restore(root,s1,'bad')))
        with closing(j.connect()) as c: check('append_only_trigger',reject(lambda:c.execute('DELETE FROM events')))
        check('no_admission',all(not e['admission'] and e['evidence_class']=='SIMULATION' for e in j.memory()['events']))
    b=benchmark(); check('forecast_vs_random_synthetic',b['utility']['forecast']>b['utility']['random']); check('oracle_bound',b['regret']['forecast']>=0)
    return {'checks':checks,'passed':sum(checks.values()),'total':len(checks),'benchmark':b,'status':'LOCAL_REFERENCE_PASS__ARCHIVE_HOLD__NATIVE_HOLD'}

if __name__=='__main__': print(json.dumps(exam(),indent=2))
