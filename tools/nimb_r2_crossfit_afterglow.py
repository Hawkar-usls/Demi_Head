"""NIMB R2 cross-fitted correction; offline historical holdout, no Native writes."""
import sys,json,time,math
import numpy as np
from nimb_r2_empirical_afterglow import read,sha,tree,ridge,mae
from datetime import date
from sklearn.ensemble import RandomForestRegressor,ExtraTreesRegressor,GradientBoostingRegressor,HistGradientBoostingRegressor
def model(i):
 if i<4:return tree(i)
 return [RandomForestRegressor(n_estimators=128,min_samples_leaf=8,random_state=771,n_jobs=1),ExtraTreesRegressor(n_estimators=128,min_samples_leaf=1,random_state=771,n_jobs=1),GradientBoostingRegressor(n_estimators=128,max_depth=3,min_samples_leaf=5,random_state=771),HistGradientBoostingRegressor(max_iter=128,max_leaf_nodes=15,random_state=771)][i-4]

FIELDS=('date','season','holiday','weekday','workingday','weathersit','temp','atemp','hum','windspeed')
def enc(rs):
 out=[]
 for r in rs:
  d=date.fromisoformat(r['date']); t=(d-date(2011,1,1)).days/365.
  a=2*math.pi*(d.timetuple().tm_yday-1)/365.25
  out.append([t,math.sin(a),math.cos(a),r['temp'],r['atemp'],r['hum'],r['windspeed'],r['holiday'],r['workingday']]+[int(r['weekday']==i) for i in range(7)]+[int(r['season']==i) for i in range(1,5)]+[int(r['weathersit']==i) for i in range(1,5)])
 return np.array(out,float)
def scale(x):
 mu=x.mean(0); sd=x.std(0);sd[sd==0]=1
 return lambda z:(z-mu)/sd
def basefit(x,y,i=2):
 f=scale(x); m=ridge(i).fit(f(x),y)
 return lambda z:m.predict(f(z))
def crossfit(rs):
 x=enc(rs);y=np.array([r['cnt'] for r in rs],float);n=len(rs);start=n*2//5
 bounds=[start+(n-start)*i//4 for i in range(5)]
 pred=[]; trace=[]
 for a,b in zip(bounds,bounds[1:]):
  assert a>0 and b>a and rs[a-1]['date']<rs[a]['date']
  p=basefit(x[:a],y[:a])(x[a:b])
  pred.extend(y[a:b]-p);trace.append({'train_n':a,'train_end':rs[a-1]['date'],'test_start':rs[a]['date'],'test_end':rs[b-1]['date'],'test_n':b-a})
 return x[start:],np.array(pred),trace
def claims(rs,p):
 out=[]
 for month in sorted({r['date'][:7] for r in rs}):
  group=[(r,v) for r,v in zip(rs,p) if r['date'].startswith(month)]
  out.append({'kind':'MONTH_MEAN','month':month,'n':len(group),'estimate':float(np.mean([v for r,v in group]))})
  a=[v for r,v in group if r['workingday']==1];b=[v for r,v in group if r['workingday']==0]
  if min(len(a),len(b))>=5:out.append({'kind':'WORKDAY_CONTRAST','month':month,'estimate':float(np.mean(a)-np.mean(b))})
 return out
def run(mode,c,q):
 rows=c['rows']; qs=q['rows']
 assert all(set(r)==set(FIELDS)|{'id','cnt'} for r in rows) and all(set(r)==set(FIELDS)|{'id'} for r in qs)
 assert len(rows)==639 and len(qs)==92
 assert [r['date'] for r in rows+qs]==sorted({r['date'] for r in rows+qs})
 tr=[r for r in rows if r['date']<='2012-06-30'];va=rows[len(tr):]
 x=enc(tr);v=enc(va);y=np.array([r['cnt'] for r in tr]);vy=np.array([r['cnt'] for r in va]);p=basefit(x,y)(v)
 fits=1;trace=[]; choices=[(mae(vy,p),2,-1,0.)]
 if mode=='AFTERGLOW':
  ox,oy,trace=crossfit(tr);fits+=4
 else:
  ox,oy=x,y
  for ri in (0,1,3):
   bp=basefit(x,y,ri)(v);fits+=1
   choices.append((mae(vy,bp),ri,-1,0.))
 for i in range(4 if mode=='AFTERGLOW' else 8):
  m=model(i).fit(ox,oy);fits+=1;other=m.predict(v)
  for w in (.25,.5,.75,1.):
   h=p+w*other if mode=='AFTERGLOW' else (1-w)*p+w*other
   choices.append((mae(vy,np.maximum(0,h)),2,i,w))
 score,ri,ti,w=min(choices);X=enc(rows);Y=np.array([r['cnt'] for r in rows]);Q=enc(qs)
 p=basefit(X,Y,ri)(Q);fits+=1;final_trace=[]
 if mode=='AFTERGLOW':
  ox,oy,final_trace=crossfit(rows);fits+=4
 else:ox,oy=X,Y
 if ti!=-1:
  other=model(ti).fit(ox,oy).predict(Q);fits+=1
  p=p+w*other if mode=='AFTERGLOW' else (1-w)*p+w*other
 p=np.maximum(0,p)
 assert fits<=20 and np.isfinite(p).all()
 return {'predictions':[{'id':r['id'],'estimate':float(z)} for r,z in zip(qs,p)],'claims':claims(qs,p),'fit_count':fits,'validation_mae':score,'selection':{'ridge':ri,'tree':ti,'weight':w},'fold_trace':{'validation_fit':trace,'final_fit':final_trace}}
if __name__=='__main__':
 mode,c,q=sys.argv[1:];assert mode in ('AFTERGLOW','CONTROL')
 charge,cs=read(c);query,qs=read(q);start=time.process_time()
 result=run(mode,charge,query)
 print(json.dumps({'schema':'NIMB_R2_CROSSFIT_OUTPUT_V1','arm':mode,'charge_sha256':cs,'query_sha256':qs,**result,'cpu_s':time.process_time()-start,'native_admission':False},allow_nan=False,sort_keys=True))
