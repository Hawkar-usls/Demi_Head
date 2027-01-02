"""Frozen offline hypothesis generator. Research only; no JANUS Native weight updates."""
import sys,json,hashlib,time,math
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor, ExtraTreesRegressor, GradientBoostingRegressor

NUM=('bill_length_mm','bill_depth_mm','flipper_length_mm')
CAT=('species','island','sex')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):
 with open(p,'rb') as f:
  b=f.read()
 return json.loads(b),sha(b)
def encode_fit(rows):
 x=np.array([[r[k] for k in NUM] for r in rows],float); mu=x.mean(0); sd=x.std(0); sd[sd==0]=1
 levels={k:sorted({r[k] for r in rows}) for k in CAT}
 groups=sorted({(r['species'],r['sex']) for r in rows})
 def encode(rs):
  z=(np.array([[r[k] for k in NUM] for r in rs],float)-mu)/sd
  result=[]
  for r,v in zip(rs,z):
   cats=[float(r[k]==c) for k in CAT for c in levels[k]]
   group=[float((r['species'],r['sex'])==g) for g in groups]
   slopes=[a*t for a in group for t in v]
   result.append(list(v)+cats+group+slopes)
  return np.array(result,float)
 return encode
def ridge(i):return Ridge(alpha=(0.1,1.,10.,100.)[i])
def tree(i):
 return [RandomForestRegressor(n_estimators=128,min_samples_leaf=2,random_state=771,n_jobs=1),
 RandomForestRegressor(n_estimators=128,min_samples_leaf=5,random_state=771,n_jobs=1),
 ExtraTreesRegressor(n_estimators=128,min_samples_leaf=3,random_state=771,n_jobs=1),
 GradientBoostingRegressor(n_estimators=128,max_depth=2,min_samples_leaf=5,random_state=771)][i]
def mae(y,p):return float(np.mean(np.abs(y-p)))
def claims(rs,p):
 out=[]
 groups=sorted({(r['species'],r['sex']) for r in rs})
 means={}
 for s,g in groups:
  vals=[float(v) for r,v in zip(rs,p) if (r['species'],r['sex'])==(s,g)]
  if len(vals)>=5:
   means[(s,g)]=sum(vals)/len(vals)
   out.append({'kind':'GROUP_MEAN','species':s,'sex':g,'n':len(vals),'estimate_g':means[(s,g)]})
 for s in sorted({g[0] for g in means}):
  if (s,'male') in means and (s,'female') in means:
   out.append({'kind':'SEX_MASS_CONTRAST','species':s,'estimate_g':means[(s,'male')]-means[(s,'female')]})
 return out
def run(mode,charge,queries):
 tr=[r for r in charge['rows'] if r['year']==2007]; va=[r for r in charge['rows'] if r['year']==2008]
 assert len(tr)>=50 and len(va)>=50 and len(queries['rows'])>=50
 assert all('mass_g' not in r for r in queries['rows'])
 assert not ({r['id'] for r in charge['rows']} & {r['id'] for r in queries['rows']})
 y=np.array([r['mass_g'] for r in tr]); vy=np.array([r['mass_g'] for r in va])
 enc=encode_fit(tr); X=enc(tr); V=enc(va)
 choices=[]; fitted=[]; fits=0
 for i in range(4):
  m=ridge(i).fit(X,y);fits+=1
  pred=m.predict(V);fitted.append(m)
  choices.append((mae(vy,pred),i,-1,0.))
 best_ridge=min(choices)[1]
 base=fitted[best_ridge]; base_v=base.predict(V)
 residual=y-base.predict(X)
 for i in range(4):
  m=tree(i).fit(X,residual if mode=='AFTERGLOW' else y);fits+=1
  other=m.predict(V)
  for weight in (.25,.5,.75,1.):
   pred=base_v+weight*other if mode=='AFTERGLOW' else (1-weight)*base_v+weight*other
   choices.append((mae(vy,pred),best_ridge,i,weight))
 valid,ri,ti,weight=min(choices)
 allrows=tr+va; enc=encode_fit(allrows); X=enc(allrows); Q=enc(queries['rows']); Y=np.array([r['mass_g'] for r in allrows])
 base=ridge(ri).fit(X,Y);fits+=1;p=base.predict(Q)
 if ti!=-1:
  other=tree(ti).fit(X,Y-base.predict(X) if mode=='AFTERGLOW' else Y);fits+=1
  op=other.predict(Q)
  p=p+weight*op if mode=='AFTERGLOW' else (1-weight)*p+weight*op
 assert fits<=10 and np.isfinite(p).all()
 return {'predictions':[{'id':r['id'],'estimate_g':float(v)} for r,v in zip(queries['rows'],p)],'claims':claims(queries['rows'],p),'fit_count':fits,'validation_mae_g':valid,'selection':{'ridge':ri,'tree':ti,'weight':weight}}
if __name__=='__main__':
 mode,c,q=sys.argv[1:]
 assert mode in ('AFTERGLOW','CONTROL')
 charge,cs=read(c); query,qs=read(q)
 start=time.process_time()
 result=run(mode,charge,query)
 print(json.dumps({'schema':'NIMB_R2_EMPIRICAL_OUTPUT_V1','arm':mode,'charge_sha256':cs,'query_sha256':qs,**result,'cpu_s':time.process_time()-start,'native_admission':False},allow_nan=False,sort_keys=True))
