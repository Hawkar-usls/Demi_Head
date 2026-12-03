"""Bounded reference apprentice. No network, deployment, or native writes."""
import hashlib,json,sqlite3,subprocess,tempfile,time,re,statistics,random
from pathlib import Path
from contextlib import closing

def canonical(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args],timeout=10)
LEX={'checkpoint':('состояни','восстанов','checkpoint','restore'), 'provenance':('происхожден','provenance','lineage'), 'prediction':('прогноз','предсказ','predict','forecast'), 'learning':('обучен','навык','learning','skill'), 'cost':('ресурс','затрат','budget','cost'), 'failure':('неудач','ошиб','failure','error'), 'conflict':('противореч','conflict','contradiction'), 'history':('истори','опыт','history','experience')}
def concepts(s): return {k for k,words in LEX.items() if any(w in s.lower() for w in words)}
def intake(doc):
    rows=doc.get('dialogue'); assert isinstance(rows,list) and 0<len(rows)<=256
    out=[]; seen=set()
    for r in rows:
        n=r['n']; assert type(n)is int and n>0 and n not in seen;seen.add(n)
        for key in ('selected_text','user_text','addition'):
            s=r.get(key)
            if s is None: continue
            assert isinstance(s,str) and 0<len(s)<=12000
            out.append({'question':n,'field':key,'text':s,'concepts':sorted(concepts(s)),'status':'UNREVIEWED_EVIDENCE_NOT_REQUIREMENT'})
        for i,s in enumerate(r.get('subsequent_answers_in_order',[])):
            assert isinstance(s,str) and len(s)<=12000
            out.append({'question':n,'field':f'correction/{i}','text':s,'concepts':sorted(concepts(s)),'status':'UNREVIEWED_EVIDENCE_NOT_REQUIREMENT'})
    return out

def discover(root,ref,rows):
    head=git(root,'rev-parse',ref).decode().strip(); assert re.fullmatch('[0-9a-f]{40}',head)
    raw=git(root,'ls-tree','-r','-z',head); assert len(raw)<=2_000_000
    files=[]
    for item in raw.split(b'\0'):
        if not item: continue
        meta,path=item.split(b'\t',1);mode,kind,blob=meta.decode().split();path=path.decode()
        if mode not in ('100644','100755') or kind!='blob' or not path.startswith(('tools/','contracts/')) or not path.endswith(('.py','.cjs','.json')): continue
        files.append((path,blob))
    assert len(files)<=512,'DISCOVERY_LIMIT_HOLD'
    wanted=set().union(*(set(r['concepts']) for r in rows));out=[];skipped=[]
    for path,blob in files:
        size=int(git(root,'cat-file','-s',blob));
        if size>65536: skipped.append(path);continue
        data=git(root,'cat-file','blob',blob)
        assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()==blob
        hits=concepts(path+' '+data.decode('utf-8',errors='replace'))&wanted
        if hits: out.append({'path':path,'blob':blob,'concepts':sorted(hits),'score':len(hits),'status':'CANDIDATE_NOT_WIRED'})
    return {'head':head,'eligible':len(files),'skipped':skipped,'candidates':sorted(out,key=lambda x:(-x['score'],x['path']))[:16]}

class Journal:
    def __init__(self,path):
        self.c=sqlite3.connect(path);self.c.execute('PRAGMA journal_mode=WAL');self.c.execute('PRAGMA synchronous=FULL')
        self.c.executescript("CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, body TEXT NOT NULL); CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END; CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END;")
    def read(self):
        out={}
        for ident,body in self.c.execute('SELECT id,body FROM events ORDER BY seq'):
            e=json.loads(body);assert digest(e)==ident and canonical(e)==body
            assert all(dep in out for dep in e['deps']);out[ident]=e
        return out
    def append(self,kind,data,deps=()):
        assert kind in ('OBSERVED','PREDICTED','DEFERRED','REVOKED','REPLAYED')
        e={'kind':kind,'data':data,'deps':list(deps),'admitted':False};ident=digest(e)
        with self.c:
            assert all(self.c.execute('SELECT 1 FROM events WHERE id=?',(d,)).fetchone() for d in deps)
            self.c.execute('INSERT OR IGNORE INTO events(id,body) VALUES(?,?)',(ident,canonical(e)))
        return ident
    def invalid(self):
        rows=self.read();bad=set()
        for e in rows.values():
            if e['kind']=='REVOKED': bad.update(e['deps'])
        for ident,e in rows.items():
            if e['kind']!='REVOKED' and any(d in bad for d in e['deps']):bad.add(ident)
        return bad
    def revoke(self,ident): return self.append('REVOKED',{'reason':'assumption_failed'},[ident])
    def close(self):self.c.close()

def evaluate(x):
    a,steps=x;assert type(a)is int and 0<=a<4096 and type(steps)is int and 0<=steps<=4096
    y=7
    for _ in range(steps): y=(y*17+a)%65521
    return y

def oracle(x):
    a,n=x;return (7*pow(17,n,65521)+a*((pow(17,n,65521)-1)*pow(16,-1,65521)%65521))%65521

def run(items,cache_on):
    cache={};out=[]
    for x in items:
        if not cache_on or x not in cache:
            v=evaluate(x)
            if cache_on:cache[x]=v
        else:v=cache[x]
        out.append(v)
    return out

def exam():
    checks={}
    def ck(k,v):checks[k]=bool(v);assert v,k
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);git(root,'init','-q');(root/'tools').mkdir();(root/'tools'/'opaque.py').write_text('# checkpoint lineage prediction cost\n');(root/'tools'/'other.py').write_text('# irrelevant\n');git(root,'add','.');git(root,'-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','fixture')
        raw={'dialogue':[{'n':1,'selected_text':'Сохранять опыт и происхождение, прогнозировать затраты.'},{'n':2,'user_text':'восстановить состояние','subsequent_answers_in_order':['ошибка']}]}
        rows=intake(raw);ck('raw_without_summary',len(rows)==3);d=discover(root,'HEAD',rows);ck('discover_unknown_filename',d['candidates'][0]['path']=='tools/opaque.py');ck('irrelevant_excluded',len(d['candidates'])==1)
        db=root/'journal.db';j=Journal(db);a=j.append('OBSERVED',{'input':[3,17],'value':evaluate((3,17))});b=j.append('PREDICTED',{'input':[3,17],'value':evaluate((3,17))},[a]);c=j.append('PREDICTED',{'input':[3,17],'value':evaluate((3,17)),'child':True},[b]);q=j.append('OBSERVED',{'input':[4,17],'value':evaluate((4,17))});f=j.append('OBSERVED',{'input':[0,0],'value':7,'negative':True});z=j.append('DEFERRED',{'input':[6,17]});j.close();j=Journal(db)
        ck('reopen',len(j.read())==6);ck('idempotence',j.append('OBSERVED',{'input':[3,17],'value':evaluate((3,17))})==a and len(j.read())==6);j.revoke(a);ck('transitive_revoke',j.invalid()=={a,b,c});ck('unrelated_retained',q not in j.invalid());ck('negative_retained',j.read()[f]['data']['negative']);ck('deferred_retained',j.read()[z]['kind']=='DEFERRED');r=j.append('REPLAYED',{'input':[3,17],'value':evaluate((3,17)),'supersedes':b});ck('replay_not_rewrite',r not in j.invalid() and j.read()[b]['kind']=='PREDICTED');
        try:j.c.execute('DELETE FROM events');removed=True
        except sqlite3.DatabaseError:removed=False
        ck('delete_blocked',not removed);j.close()
    rng=random.Random(2307);cases=[(rng.randrange(4096),rng.randrange(4097)) for _ in range(256)];ck('oracle_256',all(evaluate(x)==oracle(x) for x in cases))
    bench={}
    for label,items in [('repeated',[(i%16,1024) for i in range(256)]),('unique',[(i,1024) for i in range(256)])]:
        timings={k:[] for k in ('full','cache')};cpu={k:[] for k in timings};expected=[oracle(x) for x in items]
        for n in range(7):
            for k in (('full','cache') if n%2==0 else ('cache','full')):
                w=time.perf_counter_ns();p=time.process_time_ns();out=run(items,k=='cache');cpu[k].append(time.process_time_ns()-p);timings[k].append(time.perf_counter_ns()-w);assert out==expected
        bench[label]={'tasks':len(items),'repetitions':7,'wall_ns':{k:int(statistics.median(v)) for k,v in timings.items()},'cpu_ns':{k:int(statistics.median(v)) for k,v in cpu.items()}}
    ck('matched_complete_results',True)
    return {'checks':checks,'benchmark':bench,'scope':'local synthetic fixtures; timing includes evaluation/cache and output creation, excludes journal, discovery, oracle and process startup','native_admission':False,'independent_exam':False}
if __name__=='__main__':print(json.dumps(exam(),indent=2))
