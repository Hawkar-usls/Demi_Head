"""NIMB Adaptive Error Memory: offline model research, no Native checkpoint writes."""
import sys,json,time,math,itertools
from datetime import date
import numpy as np
from sklearn.neighbors import NearestNeighbors
from nimb_r2_crossfit_afterglow import model,read,mae
FIELDS=('date','hour','temp','hum','wind','visibility','dew','solar','rain','snow','holiday')
MODELS=(0,2,3,5,6,7)
KS=(96,192)
def encode(rows):
 out=[]
 for r in rows:
  d=date.fromisoformat(r['date']);h=r['hour'];a=2*math.pi*(d.timetuple().tm_yday-1)/365.25;b=2*math.pi*h/24
  out.append([r['temp'],r['hum'],r['wind'],r['visibility'],r['dew'],r['solar'],r['rain'],r['snow'],r['holiday'],math.sin(a),math.cos(a),math.sin(b),math.cos(b),int(d.weekday()>=5)]+[int(h==i) for i in range(24)])
 return np.array(out,float)
def labels(rs):return np.array([r['cnt'] for r in rs],float)
def fit_pool(x,y,q):
 p=[]
 for i in MODELS:
  m=model(i).fit(x,y);p.append(np.maximum(0,m.predict(q)))
 return np.array(p).T
def blend(p,indices):return np.mean(p[:,indices],axis=1)
def quantile(a,p):return float(np.quantile(a,p))
def conformal_q(scores):
 n=len(scores);return float(np.sort(scores)[min(n-1,math.ceil((n+1)*.9)-1)])
def claims(rs,p):
 out=[]
 for mo in sorted({r['date'][:7] for r in rs}):
  vals=[(r,float(v)) for r,v in zip(rs,p) if r['date'].startswith(mo)]
  wd=[v for r,v in vals if date.fromisoformat(r['date']).weekday()<5 and not r['holiday']]
  we=[v for r,v in vals if date.fromisoformat(r['date']).weekday()>=5 or r['holiday']]
  out.append({'kind':'MONTH_MEAN','month':mo,'n':len(vals),'estimate':float(np.mean([v for r,v in vals]))})
  if min(len(wd),len(we))>=24:out.append({'kind':'WORKDAY_CONTRAST','month':mo,'estimate':float(np.mean(wd)-np.mean(we))})
 return out
def run(mode,charge,queries):
 rows=charge['rows'];q=queries['rows']
 assert all(set(r)==set(FIELDS)|{'id','cnt'} for r in rows) and all(set(r)==set(FIELDS)|{'id'} for r in q)
 assert len({r['id'] for r in rows+q})==len(rows)+len(q)
 tr=[r for r in rows if r['date']<='2018-06-30'];val=[r for r in rows if '2018-07-01'<=r['date']<='2018-07-31'];cal=[r for r in rows if '2018-08-01'<=r['date']<='2018-08-31']
 assert len(tr)+len(val)+len(cal)==len(rows) and min(len(tr),len(val),len(cal),len(q))>=192 and all(r['date']>='2018-09-01' for r in q)
 X=encode(tr);Y=labels(tr);V=encode(val);C=encode(cal);Q=encode(q)
 # Chronological whole-day folds: every OOF prediction is made strictly before its day.
 dates=sorted({r['date'] for r in tr});start=len(dates)*2//5
 bounds=[start+(len(dates)-start)*i//4 for i in range(5)]
 oof=[];ix=[];trace=[]
 for a,b in zip(bounds,bounds[1:]):
  past=np.array([r['date']<dates[a] for r in tr]);test=np.array([dates[a]<=r['date']<=dates[b-1] for r in tr])
  assert past.sum()>0 and test.sum()>0 and not (past&test).any()
  oof.append(fit_pool(X[past],Y[past],X[test]));ix.extend(np.flatnonzero(test))
  trace.append({'train_end':max(r['date'] for r,z in zip(tr,past) if z),'test_start':dates[a],'test_end':dates[b-1],'train_n':int(past.sum()),'test_n':int(test.sum())})
 O=np.concatenate(oof);ix=np.array(ix)
 full=fit_pool(X,Y,np.concatenate([V,C,Q]));pv,pc,pq=np.split(full,[len(V),len(V)+len(C)])
 # Same strong direct model and ensemble selection for both arms.
 choices=[(i,) for i in range(len(MODELS))]+list(itertools.combinations(range(len(MODELS)),2))
 base=min(choices,key=lambda inds:(mae(labels(val),blend(pv,inds)),inds))
 vb,cb,qb=(blend(m,base) for m in (pv,pc,pq));res=Y[ix]-blend(O,base)
 # Memory consists of out-of-fold errors, never in-sample errors or holdout outcomes.
 ox=X[ix];mu=ox.mean(0);sd=ox.std(0);sd[sd<1e-8]=1
 # One-hot hour indicators already represented cyclically; reduce their distance weight.
 sd[14:]=np.maximum(1.,sd[14:])*2
 nn=NearestNeighbors(n_neighbors=max(KS),algorithm='kd_tree',n_jobs=1).fit((ox-mu)/sd)
 def stats(z,k):
  dist,ids=nn.kneighbors((z-mu)/sd,n_neighbors=k)
  e=res[ids];med=np.median(e,axis=1);mad=np.median(np.abs(e-med[:,None]),axis=1)
  agreement=np.mean(np.sign(e)==np.sign(med[:,None]),axis=1)
  scale=np.maximum(25.,np.median(np.abs(e),axis=1))
  return med,mad,agreement,dist[:,-1],scale
 # Baseline interval scale uses identical OOF memory, not a deliberately weak comparator.
 vs,cs,qs=[{k:stats(z,k) for k in KS} for z in (V,C,Q)]
 def correction(s,limit,weight,agreement_min):
  med,mad,agree,dist,_=s
  reliability=np.minimum(1.,np.maximum(0.,2*agree-1))*np.minimum(1.,np.abs(med)/(mad+25.))
  good=(agree>=agreement_min)&(dist<=limit)&(np.abs(med)>=25.)
  return np.where(good,weight*reliability*np.clip(med,-cap,cap),0.)
 cap=quantile(np.abs(res),.90);base_mae=mae(labels(val),vb)
 options=[(base_mae,0,0.,0.)]
 for k in KS:
  lim=quantile(vs[k][3],.90)
  for w in (.5,1.):
   for ag in (.65,.75):
    opt=np.maximum(0,vb+correction(vs[k],lim,w,ag))
    options.append((mae(labels(val),opt),k,w,ag))
 selected=min(options)
 if mode=='CONTROL' or selected[1]==0 or selected[0]>base_mae*.99:selected=options[0]
 valid,k,w,ag=selected
 if k:
  limit=quantile(vs[k][3],.90)
  vc,cc,qc=(correction(s[k],limit,w,ag) for s in (vs,cs,qs))
 else:
  limit=0.;vc=np.zeros(len(V));cc=np.zeros(len(C));qc=np.zeros(len(Q))
 # Separate calibration month; same local scale and nominal 90% interval for both arms.
 calp=np.maximum(0,cb+cc);p=np.maximum(0,qb+qc)
 cscale=cs[96][4];qscale=qs[96][4];factor=conformal_q(np.abs(labels(cal)-calp)/cscale)
 lo=np.maximum(0,p-factor*qscale);hi=p+factor*qscale
 assert np.isfinite(p).all() and np.isfinite(hi).all() and (hi>=lo).all()
 return {'predictions':[{'id':r['id'],'estimate':float(v),'lower':float(l),'upper':float(h)} for r,v,l,h in zip(q,p,lo,hi)],'claims':claims(q,p),'fit_count':len(MODELS)*5,'validation_mae':valid,'base_validation_mae':base_mae,'selection':{'base_models':[MODELS[i] for i in base],'k':k,'weight':w,'agreement_min':ag,'distance_limit':limit,'clip':cap},'fold_trace':trace,'memory_rows':len(res),'calibration_rows':len(cal),'interval_factor':factor,'corrected_query_count':int(np.count_nonzero(qc)),'corrected_validation_count':int(np.count_nonzero(vc))}
if __name__=='__main__':
 mode,c,q=sys.argv[1:];assert mode in ('AFTERGLOW','CONTROL')
 charge,cs=read(c);queries,qs=read(q);start=time.process_time()
 result=run(mode,charge,queries)
 print(json.dumps({'schema':'NIMB_R2_AEM_OUTPUT_V1','arm':mode,'charge_sha256':cs,'query_sha256':qs,**result,'cpu_s':time.process_time()-start,'native_admission':False},allow_nan=False,sort_keys=True))
