"""Supplemental local journal-inclusive timing; same fixed synthetic workload."""
import rubicon_r23 as m, tempfile,time,statistics,json
from pathlib import Path
def exam():
    result={}
    for name,items in [('repeated',[(i%16,1024) for i in range(256)]),('unique',[(i,1024) for i in range(256)])]:
        times={k:{'cpu':[],'wall':[]} for k in ('full','cache')}
        for n in range(5):
            for mode in (('full','cache') if n%2==0 else ('cache','full')):
                with tempfile.TemporaryDirectory() as t:
                    w=time.perf_counter_ns();p=time.process_time_ns();j=m.Journal(Path(t)/'log.db');cache={};out=[]
                    for i,x in enumerate(items):
                        if mode=='cache' and x in cache:
                            v,dep=cache[x];j.append('PREDICTED',{'index':i,'input':x,'value':v},[dep])
                        else:
                            v=m.evaluate(x);dep=j.append('OBSERVED',{'index':i,'input':x,'value':v})
                            if mode=='cache':cache[x]=(v,dep)
                        out.append(v)
                    j.close();j=m.Journal(Path(t)/'log.db');rows=j.read();j.close();times[mode]['cpu'].append(time.process_time_ns()-p);times[mode]['wall'].append(time.perf_counter_ns()-w)
                    assert len(rows)==256 and out==[m.oracle(x) for x in items]
        result[name]={k:{metric+'_ns':int(statistics.median(v)) for metric,v in a.items()} for k,a in times.items()}
    return result
if __name__=='__main__':print(json.dumps(exam(),indent=2))
