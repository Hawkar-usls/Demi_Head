"""Predictive Utility Memory, descendant of CEM; actual OOF utility labels only, no Native writes."""
import sys,json,time,math,itertools
from datetime import date
import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import ExtraTreesRegressor,HistGradientBoostingRegressor,GradientBoostingRegressor
from nimb_r2_conditional_error_memory import model,read,mae,conformal_q,quantile,evidence
FIELDS=('date','hour','dew','temp','pressure','wind','wind_speed','snow_hours','rain_hours')
MODELS=(0,2,3,5,6,7,8,9)
ACTIONS=np.array([-60.,-30.,-15.,-5.,5.,15.,30.,60.])
BETAS=(.5,1.,1.645,2.)
MINS=(0.,2.5)
G=range(8)
def group(r):return 4*int(date.fromisoformat(r['date']).weekday()>=5)+r['hour']//6
def grp(rs):return np.array([group(r) for r in rs])
def encode(rs):
 out=[]
 for r in rs:
  d=date.fromisoformat(r['date']);h=r['hour'];a=2*math.pi*(d.timetuple().tm_yday-1)/365.25;b=2*math.pi*h/24
  out.append([r['dew'],r['temp'],r['pressure'],math.log1p(r['wind_speed']),math.log1p(r['snow_hours']),math.log1p(r['rain_hours']),math.sin(a),math.cos(a),math.sin(b),math.cos(b),int(d.weekday()>=5)]+[int(r['wind']==z) for z in ('NW','NE','SE','cv')]+[int(h==i) for i in range(24)]+[int(d.weekday()==i) for i in range(7)])
 return np.array(out,float)
def labels(rs):return np.array([r['cnt'] for r in rs],float)
def est(i):
 if i==8:return HistGradientBoostingRegressor(loss='absolute_error',max_iter=128,max_leaf_nodes=15,random_state=771)
 if i==9:return GradientBoostingRegressor(loss='absolute_error',n_estimators=96,max_depth=2,min_samples_leaf=5,random_state=771)
 return model(i)
def fit_pool(x,y,q):return np.array([np.maximum(0,est(i).fit(x,y).predict(q)) for i in MODELS]).T
def blend(p,inds):return p[:,inds].mean(1)
def utility(y,b):
 alt=np.maximum(0,b[:,None]+ACTIONS)
 return np.abs(y-b)[:,None]-np.abs(y[:,None]-alt)
def claims(rs,p):
 out=[]
 for mo in sorted({r['date'][:7] for r in rs}):
  vals=[(r,float(v)) for r,v in zip(rs,p) if r['date'].startswith(mo)]
  wd=[v for r,v in vals if date.fromisoformat(r['date']).weekday()<5];we=[v for r,v in vals if date.fromisoformat(r['date']).weekday()>=5]
  out.append({'kind':'MONTH_MEAN','month':mo,'n':len(vals),'estimate':float(np.mean([v for r,v in vals]))})
  if min(len(wd),len(we))>=24:out.append({'kind':'WORKDAY_CONTRAST','month':mo,'estimate':float(np.mean(wd)-np.mean(we))})
 return out
def block_stats(values,days):
 _,inv=np.unique(days,return_inverse=True);n=int(inv.max())+1
 sums=np.zeros((n,values.shape[1]));np.add.at(sums,inv,values);means=sums/np.bincount(inv)[:,None]
 return means.mean(0),means.std(0,ddof=1)/math.sqrt(n) if n>1 else np.full(values.shape[1],100.),n
def run(mode,charge,queries):
 rows=charge['rows'];q=queries['rows']
 assert all(set(r)==set(FIELDS)|{'id','cnt'} for r in rows) and all(set(r)==set(FIELDS)|{'id'} for r in q)
 assert len({r['id'] for r in rows+q})==len(rows)+len(q)
 tr=[r for r in rows if r['date']<='2013-12-31'];sel=[r for r in rows if '2014-01-01'<=r['date']<='2014-02-28'];conf=[r for r in rows if '2014-03-01'<=r['date']<='2014-04-30'];cal=[r for r in rows if '2014-05-01'<=r['date']<='2014-06-30']
 assert len(tr)+len(sel)+len(conf)+len(cal)==len(rows) and min(len(tr),len(sel),len(conf),len(cal),len(q))>=384 and all(r['date']>='2014-07-01' for r in q)
 X=encode(tr);Y=labels(tr);V=encode(sel);F=encode(conf);C=encode(cal);Q=encode(q)
 dates=sorted({r['date'] for r in tr});start=len(dates)*2//5;bounds=[start+(len(dates)-start)*i//4 for i in range(5)]
 oof=[];ix=[];trace=[]
 for a,b in zip(bounds,bounds[1:]):
  past=np.array([r['date']<dates[a] for r in tr]);test=np.array([dates[a]<=r['date']<=dates[b-1] for r in tr])
  assert past.sum()>0 and test.sum()>0 and not (past&test).any()
  oof.append(fit_pool(X[past],Y[past],X[test]));ix.extend(np.flatnonzero(test))
  trace.append({'train_end':max(r['date'] for r,z in zip(tr,past) if z),'test_start':dates[a],'test_end':dates[b-1],'train_n':int(past.sum()),'test_n':int(test.sum())})
 O=np.concatenate(oof);ix=np.array(ix);full=fit_pool(X,Y,np.concatenate([V,F,C,Q]));pv,pf,pc,pq=np.split(full,[len(V),len(V)+len(F),len(V)+len(F)+len(C)])
 groups=[grp(rs) for rs in (sel,conf,cal,q)];vg,fg,cg,qg=groups;orows=[tr[i] for i in ix];og=grp(orows)
 choices=[(i,) for i in range(len(MODELS))]+list(itertools.combinations(range(len(MODELS)),2));vy=labels(sel);fy=labels(conf)
 global_base=min(choices,key=lambda z:(mae(vy,blend(pv,z)),z));direct={}
 for g in G:
  mask=vg==g;assert mask.sum()>=32
  best=min(choices,key=lambda z:(mae(vy[mask],blend(pv[mask],z)),z))
  direct[g]=best if mae(vy[mask],blend(pv[mask],best))<=.99*mae(vy[mask],blend(pv[mask],global_base)) else global_base
 def predict(p,gs):
  out=np.zeros(len(gs))
  for g in G:
   mask=gs==g;out[mask]=blend(p[mask],direct[g])
  return out
 vb,fb,cb,qb=[predict(p,gs) for p,gs in zip((pv,pf,pc,pq),groups)];ob=predict(O,og)
 # Utility labels are counterfactual errors on actual OOF observations, not fabricated observations.
 U=utility(Y[ix],ob);ux=np.column_stack((X[ix],np.log1p(ob)));days=np.array([r['date'] for r in orows]);cut=len(ix)-trace[-1]['test_n']
 assert cut>0 and days[cut-1]<days[cut]
 um=ExtraTreesRegressor(n_estimators=96,min_samples_leaf=24,max_features=.8,random_state=772,n_jobs=1).fit(ux[:cut],U[:cut])
 ucal=ux[cut:];ug=og[cut:];ud=days[cut:];uy=U[cut:];ures=uy-um.predict(ucal)
 mu=ucal.mean(0);sd=ucal.std(0);sd[sd<1e-8]=1;sd[11:-1]=np.maximum(sd[11:-1],1.)*2
 nn=NearestNeighbors(n_neighbors=160,algorithm='kd_tree',n_jobs=1).fit((ucal-mu)/sd)
 # Same direct OOF residual-based interval scale for both arms.
 ox=X[ix];rabs=np.abs(Y[ix]-ob);xm=ox.mean(0);xs=ox.std(0);xs[xs<1e-8]=1;xs[11:]=np.maximum(xs[11:],1.)*2
 rn=NearestNeighbors(n_neighbors=96,n_jobs=1).fit((ox-xm)/xs)
 def scale(x):return np.maximum(10.,np.median(rabs[rn.kneighbors((x-xm)/xs,return_distance=False)],axis=1))
 def bound(b,mean,lo,hi,se):
  lim=np.abs(np.maximum(0,b[:,None]+ACTIONS)-b[:,None])
  mean=np.clip(mean,-lim,lim);lo=np.minimum(mean,np.clip(lo,-lim,lim));hi=np.maximum(mean,np.clip(hi,-lim,lim))
  return mean,lo,hi,se
 def utility_stats(x,b,gs):
  z=np.column_stack((x,np.log1p(b)));raw=um.predict(z);dist,ids=nn.kneighbors((z-mu)/sd)
  means=[];los=[];his=[];ses=[];nds=[]
  for v,i in zip(raw,ids):
   e=ures[i];bias,se,n=block_stats(e,ud[i]);means.append(v+bias);los.append(v+np.quantile(e,.05,axis=0));his.append(v+np.quantile(e,.95,axis=0));ses.append(se);nds.append(n)
  mean,lo,hi,se=bound(b,np.array(means),np.array(los),np.array(his),np.array(ses))
  return {'mean':mean,'lo':lo,'hi':hi,'se':se,'days':np.array(nds),'dist':dist[:,-1]}
 def control_stats(b,gs):
  mean=np.zeros((len(b),len(ACTIONS)));lo=mean.copy();hi=mean.copy();se=mean.copy()
  for g in G:
   k=ug==g;mask=gs==g;assert k.sum()>=10
   bm,bs,_=block_stats(uy[k],ud[k]);mean[mask]=bm;se[mask]=bs;lo[mask]=np.quantile(uy[k],.05,axis=0);hi[mask]=np.quantile(uy[k],.95,axis=0)
  mean,lo,hi,se=bound(b,mean,lo,hi,se)
  return {'mean':mean,'lo':lo,'hi':hi,'se':se}
 vs,fs,cs,qs=[utility_stats(x,b,gs) for x,b,gs in zip((V,F,C,Q),(vb,fb,cb,qb),groups)]
 def proposal(s,b,beta,min_gain,limit):
  lower=s['mean']-beta*s['se'];idx=np.argmax(lower,axis=1);best=lower[np.arange(len(b)),idx]
  good=(best>min_gain)&(s['dist']<=limit)&(s['days']>=10)
  return np.where(good,np.maximum(0,b+ACTIONS[idx]),b)
 ledger=[];vproposal=vb.copy();fproposal=fb.copy();cpred=cb.copy();pred=qb.copy()
 for g in G:
  vm=vg==g;fm=fg==g;cm=cg==g;qm=qg==g;sr=[r for r,z in zip(sel,vm) if z];fr=[r for r,z in zip(conf,fm) if z]
  limit=quantile(vs['dist'][vm],.90);opts=[]
  for beta in BETAS:
   for mg in MINS:
    v=proposal(vs,vb,beta,mg,limit)[vm];ev=evidence(sr,vy[vm],vb[vm],v)
    opts.append({'beta':beta,'min_gain':mg,'distance_limit':limit,'discovery':ev})
  eligible=[o for o in opts if o['discovery']['relative_gain']>=.01 and o['discovery']['nonzero']>=32]
  chosen=min(eligible,key=lambda o:(o['discovery']['proposal_mae'],o['beta'],o['min_gain'])) if eligible else None
  confirm=None;admit=False
  if chosen:
   be=chosen['beta'];mg=chosen['min_gain']
   vproposal[vm]=proposal(vs,vb,be,mg,limit)[vm];fproposal[fm]=proposal(fs,fb,be,mg,limit)[fm]
   confirm=evidence(fr,fy[fm],fb[fm],fproposal[fm]);admit=confirm['relative_gain']>=.01 and confirm['nonzero']>=32 and confirm['day_blocks_nonzero']>=10 and confirm['one_sided_day_sign_p']<=.05/8
   if admit and mode=='AFTERGLOW':
    cpred[cm]=proposal(cs,cb,be,mg,limit)[cm];pred[qm]=proposal(qs,qb,be,mg,limit)[qm]
  ledger.append({'group':g,'direct_models':[MODELS[i] for i in direct[g]],'discovery_candidates':opts,'selected':chosen,'confirmation':confirm,'admit':bool(admit)})
 cscale=scale(C);qscale=scale(Q);factor=conformal_q(np.abs(labels(cal)-cpred)/cscale);lo=np.maximum(0,pred-factor*qscale);hi=pred+factor*qscale
 assert np.isfinite(pred).all() and np.isfinite(hi).all() and (hi>=lo).all()
 s=qs if mode=='AFTERGLOW' else control_stats(qb,qg)
 uf=[{'id':r['id'],'base':float(b),'mean':[float(v) for v in s['mean'][i]],'lower':[float(v) for v in s['lo'][i]],'upper':[float(v) for v in s['hi'][i]],'mean_se':[float(v) for v in s['se'][i]]} for i,(r,b) in enumerate(zip(q,qb))]
 def audit(rs,b,z):return [{'id':r['id'],'group':group(r),'base':float(x),'proposal':float(y)} for r,x,y in zip(rs,b,z)]
 return {'predictions':[{'id':r['id'],'estimate':float(v),'lower':float(l),'upper':float(h)} for r,v,l,h in zip(q,pred,lo,hi)],'claims':claims(q,pred),'utility_forecasts':uf,'fit_count':len(MODELS)*5+1,'selection_mae':mae(vy,vb),'global_base_models':[MODELS[i] for i in global_base],'fold_trace':trace,'memory_rows':len(ix),'utility_fit_rows':cut,'utility_calibration_rows':len(ix)-cut,'utility_fit_end':str(days[cut-1]),'utility_calibration_start':str(days[cut]),'calibration_rows':len(cal),'interval_factor':factor,'condition_ledger':ledger,'admitted_groups':[z['group'] for z in ledger if z['admit'] and mode=='AFTERGLOW'],'corrected_query_count':int(np.count_nonzero(np.abs(pred-qb)>1e-9)),'selection_audit':audit(sel,vb,vproposal),'confirmation_audit':audit(conf,fb,fproposal),'query_audit':audit(q,qb,pred)}
if __name__=='__main__':
 mode,c,q=sys.argv[1:];assert mode in ('AFTERGLOW','CONTROL')
 charge,cs=read(c);queries,qs=read(q);start=time.process_time()
 result=run(mode,charge,queries)
 print(json.dumps({'schema':'NIMB_R2_PUM_OUTPUT_V1','arm':mode,'charge_sha256':cs,'query_sha256':qs,**result,'cpu_s':time.process_time()-start,'native_admission':False},allow_nan=False,sort_keys=True))
