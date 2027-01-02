"""NIMB time-drift and OOD uncertainty calibration; inherited PUM, no Native writes."""
import sys,json,time,math,itertools
from datetime import date
import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import ExtraTreesRegressor
from nimb_r2_predictive_utility_memory import est,read,mae,conformal_q,quantile,evidence,MODELS,BETAS
FIELDS=('date','hour','temp','hum','wind','general','diffuse')
ACTIONS=np.array([-4000.,-2000.,-1000.,-500.,500.,1000.,2000.,4000.])
MINS=(0.,250.)
G=range(8)
def group(r):return 4*int(date.fromisoformat(r['date']).weekday()>=5)+r['hour']//6
def grp(rs):return np.array([group(r) for r in rs])
def encode(rs):
 out=[]
 for r in rs:
  d=date.fromisoformat(r['date']);h=r['hour'];a=2*math.pi*(d.timetuple().tm_yday-1)/365.25;b=2*math.pi*h/24
  out.append([r['temp'],r['hum'],r['wind'],math.log1p(r['general']),math.log1p(r['diffuse']),math.sin(a),math.cos(a),math.sin(b),math.cos(b),int(d.weekday()>=5)]+[int(h==i) for i in range(24)]+[int(d.weekday()==i) for i in range(7)])
 return np.array(out,float)
def labels(rs):return np.array([r['cnt'] for r in rs],float)
def fit_pool(x,y,q):return np.array([np.maximum(0,est(i).fit(x,y).predict(q)) for i in MODELS]).T
def blend(p,inds):return p[:,inds].mean(1)
def utility(y,b):return np.abs(y-b)[:,None]-np.abs(y[:,None]-np.maximum(0,b[:,None]+ACTIONS))
def ords(rs):return np.array([date.fromisoformat(r['date']).toordinal() for r in rs])
def claims(rs,p):
 out=[]
 for mo in sorted({r['date'][:7] for r in rs}):
  vals=[(r,float(v)) for r,v in zip(rs,p) if r['date'].startswith(mo)]
  wd=[v for r,v in vals if date.fromisoformat(r['date']).weekday()<5];we=[v for r,v in vals if date.fromisoformat(r['date']).weekday()>=5]
  out.append({'kind':'MONTH_MEAN','month':mo,'n':len(vals),'estimate':float(np.mean([v for r,v in vals]))})
  if min(len(wd),len(we))>=24:out.append({'kind':'WORKDAY_CONTRAST','month':mo,'estimate':float(np.mean(wd)-np.mean(we))})
 return out
def block_stats(values,days,weights=None):
 _,inv=np.unique(days,return_inverse=True);n=int(inv.max())+1
 if weights is None:weights=np.ones(len(days))
 sums=np.zeros((n,values.shape[1]));np.add.at(sums,inv,values*weights[:,None]);w=np.bincount(inv,weights=weights);means=sums/w[:,None]
 # Day-balanced, recency-weighted expected-error bias and heuristic standard error.
 dw=np.array([weights[inv==i].mean() for i in range(n)]);avg=np.average(means,axis=0,weights=dw);neff=dw.sum()**2/(dw@dw)
 se=np.sqrt(np.average((means-avg)**2,axis=0,weights=dw)/max(1.,neff)) if n>1 else np.full(values.shape[1],4000.)
 return avg,se,n
def run(mode,charge,queries):
 rows=charge['rows'];q=queries['rows'];assert all(set(r)==set(FIELDS)|{'id','cnt'} for r in rows) and all(set(r)==set(FIELDS)|{'id'} for r in q)
 assert len({r['id'] for r in rows+q})==len(rows)+len(q)
 ranges=(('2017-01-01','2017-04-30'),('2017-05-01','2017-05-15'),('2017-05-16','2017-05-31'),('2017-06-01','2017-06-30'),('2017-07-01','2017-07-31'),('2017-08-01','2017-08-15'),('2017-08-16','2017-08-31'))
 parts=[[r for r in rows if a<=r['date']<=b] for a,b in ranges];tr,directsel,adapt,sel,conf,ical,cal=parts
 assert sum(map(len,parts))==len(rows) and min(map(len,parts))>=240 and all('2017-09-01'<=r['date']<='2017-11-30' for r in q)
 X=encode(tr);Y=labels(tr);xs=[encode(rs) for rs in parts[1:]+[q]];D,U,V,F,I,C,Q=xs
 dates=sorted({r['date'] for r in tr});start=len(dates)*2//5;bounds=[start+(len(dates)-start)*i//4 for i in range(5)]
 oof=[];ix=[];trace=[]
 for a,b in zip(bounds,bounds[1:]):
  past=np.array([r['date']<dates[a] for r in tr]);test=np.array([dates[a]<=r['date']<=dates[b-1] for r in tr])
  assert past.sum()>0 and test.sum()>0 and not (past&test).any()
  oof.append(fit_pool(X[past],Y[past],X[test]));ix.extend(np.flatnonzero(test));trace.append({'train_end':max(r['date'] for r,z in zip(tr,past) if z),'test_start':dates[a],'test_end':dates[b-1],'train_n':int(past.sum()),'test_n':int(test.sum())})
 O=np.concatenate(oof);ix=np.array(ix);full=fit_pool(X,Y,np.concatenate(xs));preds=np.split(full,np.cumsum([len(x) for x in xs])[:-1]);rslist=parts[1:]+[q];groups=[grp(rs) for rs in rslist];dg,ug,vg,fg,ig,cg,qg=groups;orows=[tr[i] for i in ix];og=grp(orows)
 choices=[(i,) for i in range(len(MODELS))]+list(itertools.combinations(range(len(MODELS)),2));dy=labels(directsel);vy=labels(sel);fy=labels(conf);pd=preds[0];global_base=min(choices,key=lambda z:(mae(dy,blend(pd,z)),z));direct={}
 for g in G:
  mask=dg==g
  if mask.sum()<32:direct[g]=global_base;continue
  best=min(choices,key=lambda z:(mae(dy[mask],blend(pd[mask],z)),z))
  direct[g]=best if mae(dy[mask],blend(pd[mask],best))<=.99*mae(dy[mask],blend(pd[mask],global_base)) else global_base
 def predict(p,gs):
  out=np.zeros(len(gs))
  for g in G:
   mask=gs==g;out[mask]=blend(p[mask],direct[g])
  return out
 db,ub,vb,fb,ib,cb,qb=[predict(p,gs) for p,gs in zip(preds,groups)];ob=predict(O,og);ox=X[ix]
 util=utility(Y[ix],ob);ux=lambda x,b:np.column_stack((x,np.log1p(b)));ou=ux(ox,ob);od=ords(orows);cut=len(ix)-trace[-1]['test_n'];assert od[cut-1]<od[cut]
 um=ExtraTreesRegressor(n_estimators=96,min_samples_leaf=24,max_features=.8,random_state=772,n_jobs=1).fit(ou[:cut],util[:cut])
 au=ux(U,ub);actual_adapt=utility(labels(adapt),ub);pool=np.concatenate((ou[cut:],au));pooldays=np.concatenate((od[cut:],ords(adapt)));residual=np.concatenate((util[cut:]-um.predict(ou[cut:]),actual_adapt-um.predict(au)))
 anchor=date(2017,5,31).toordinal();age=np.maximum(0,anchor-pooldays);weight=np.exp(-age*math.log(2)/30)
 pm=pool.mean(0);ps=pool.std(0);ps[ps<1e-8]=1;ps[10:-1]=np.maximum(ps[10:-1],1.)*2
 nn=NearestNeighbors(n_neighbors=96,n_jobs=1).fit((pool-pm)/ps)
 # OOD support excludes seasonal date angle and target; uses measured weather, hour and weekday.
 cols=(0,1,2,3,4,7,8,9);support=ox[:cut][:,cols];sm=support.mean(0);ss=support.std(0);ss[ss<1e-8]=1;sn=NearestNeighbors(n_neighbors=32,n_jobs=1).fit((support-sm)/ss)
 def distance(x):return sn.kneighbors((x[:,cols]-sm)/ss,return_distance=True)[0][:,-1]
 dlimit=max(1e-9,quantile(distance(U),.95));slo=support[:,:5].min(0);shi=support[:,:5].max(0)
 def ood(x):
  d=distance(x);flag=(d>dlimit)|np.any((x[:,:5]<slo)|(x[:,:5]>shi),axis=1)
  return d,flag
 # Strong comparator: observed recent per-condition utility, same labels and OOD/conformal protection.
 gs={}
 for g in G:
  k=ug==g;assert k.sum()>=10
  mu,se,n=block_stats(actual_adapt[k],ords(adapt)[k]);gs[g]=(mu,se,np.quantile(actual_adapt[k],.05,axis=0),np.quantile(actual_adapt[k],.95,axis=0),n)
 def bound(b,mean,lo,hi,se,flag):
  lim=np.abs(np.maximum(0,b[:,None]+ACTIONS)-b[:,None]);mean=np.clip(mean,-lim,lim)
  lo=np.minimum(mean,np.clip(lo,-lim,lim));hi=np.maximum(mean,np.clip(hi,-lim,lim))
  lo[flag]=-lim[flag];hi[flag]=lim[flag]
  return mean,lo,hi,se
 def stats(x,b,rs,gg,control=False):
  z=ux(x,b);raw=um.predict(z);dis,ids=nn.kneighbors((z-pm)/ps);dd,flag=ood(x);elapsed=np.maximum(0,ords(rs)-anchor);means=[];los=[];his=[];ses=[];nds=[]
  for j,(v,idx) in enumerate(zip(raw,ids)):
   gm,gse,gl,gh,gn=gs[int(gg[j])];wgt=weight[idx]/(1+dis[j]);e=residual[idx];bias,lse,n=block_stats(e,pooldays[idx],wgt)
   w=0. if control or flag[j] else math.exp(-float(elapsed[j])/120)/(1+(dd[j]/dlimit)**2)
   adj=v+bias;mu=w*adj+(1-w)*gm;se=(w*lse+(1-w)*gse+np.abs(adj-gm)*w*(1-w))*(1+float(elapsed[j])/180)
   means.append(mu);ses.append(se);los.append(w*(v+np.quantile(e,.05,axis=0))+(1-w)*gl);his.append(w*(v+np.quantile(e,.95,axis=0))+(1-w)*gh);nds.append(n)
  mean,lo,hi,se=bound(b,np.array(means),np.array(los),np.array(his),np.array(ses),flag)
  return {'mean':mean,'lo':lo,'hi':hi,'se':se,'days':np.array(nds),'dist':dd,'ood':flag,'elapsed':elapsed}
 vs,fs,ics,cs,qs=[stats(x,b,rs,gg) for x,b,rs,gg in zip((V,F,I,C,Q),(vb,fb,ib,cb,qb),(sel,conf,ical,cal,q),(vg,fg,ig,cg,qg))]
 def proposal(s,b,beta,min_gain,limit):
  lower=s['mean']-beta*s['se'];idx=np.argmax(lower,axis=1);best=lower[np.arange(len(b)),idx]
  good=(best>min_gain)&(s['dist']<=limit)&(s['days']>=10)&(~s['ood'])
  return np.where(good,np.maximum(0,b+ACTIONS[idx]),b)
 ledger=[];vproposal=vb.copy();fproposal=fb.copy();cpred=cb.copy();pred=qb.copy()
 for g in G:
  vm=vg==g;fm=fg==g;cm=cg==g;qm=qg==g;sr=[r for r,z in zip(sel,vm) if z];fr=[r for r,z in zip(conf,fm) if z];limit=quantile(vs['dist'][vm],.90);opts=[]
  for beta in BETAS:
   for mg in MINS:
    v=proposal(vs,vb,beta,mg,limit)[vm];ev=evidence(sr,vy[vm],vb[vm],v);opts.append({'beta':beta,'min_gain':mg,'distance_limit':limit,'discovery':ev})
  eligible=[o for o in opts if o['discovery']['relative_gain']>=.01 and o['discovery']['nonzero']>=32];chosen=min(eligible,key=lambda o:(o['discovery']['proposal_mae'],o['beta'],o['min_gain'])) if eligible else None;confirm=None;admit=False
  if chosen:
   be=chosen['beta'];mg=chosen['min_gain'];vproposal[vm]=proposal(vs,vb,be,mg,limit)[vm];fproposal[fm]=proposal(fs,fb,be,mg,limit)[fm];confirm=evidence(fr,fy[fm],fb[fm],fproposal[fm])
   admit=confirm['relative_gain']>=.01 and confirm['nonzero']>=32 and confirm['day_blocks_nonzero']>=10 and confirm['one_sided_day_sign_p']<=.05/8
   if admit and mode=='AFTERGLOW':cpred[cm]=proposal(cs,cb,be,mg,limit)[cm];pred[qm]=proposal(qs,qb,be,mg,limit)[qm]
  ledger.append({'group':g,'direct_models':[MODELS[i] for i in direct[g]],'discovery_candidates':opts,'selected':chosen,'confirmation':confirm,'admit':bool(admit)})
 # August utility interval calibration only: cannot change utility mean, confirmed policy or actions.
 si,sq=(ics,qs) if mode=='AFTERGLOW' else (stats(I,ib,ical,ig,True),stats(Q,qb,q,qg,True))
 def uscale(s,b):return np.maximum(1.,np.maximum(.1*np.abs(np.maximum(0,b[:,None]+ACTIONS)-b[:,None]),(s['hi']-s['lo'])/2))
 yiu=utility(labels(ical),ib);isc=uscale(si,ib);score=np.maximum(0,np.maximum(si['lo']-yiu,yiu-si['hi']))/isc
 tail=ords(ical)>=date(2017,8,9).toordinal();baseq=np.array([max(conformal_q(score[:,j]),conformal_q(score[tail,j])) for j in range(len(ACTIONS))])
 factors=[]
 for g in G:
  k=ig==g;f=np.maximum(baseq,np.array([conformal_q(score[k,j]) for j in range(len(ACTIONS))])) if k.sum()>=24 else baseq
  factors.append(f)
 fac=np.array(factors)[qg];future=np.maximum(0,ords(q)-date(2017,8,15).toordinal());infl=1+np.minimum(1.,future/90)+.25*np.minimum(1.,sq['dist']/dlimit)
 expand=fac*uscale(sq,qb)*infl[:,None]
 mean,ul,uh,se=bound(qb,sq['mean'],sq['lo']-expand,sq['hi']+expand,sq['se'],sq['ood'])
 uf=[{'id':r['id'],'base':float(b),'mean':mean[i].tolist(),'lower':ul[i].tolist(),'upper':uh[i].tolist(),'mean_se':se[i].tolist(),'ood':bool(sq['ood'][i]),'distance':float(sq['dist'][i]),'drift_days':int(future[i]),'pre_lower':sq['lo'][i].tolist(),'pre_upper':sq['hi'][i].tolist()} for i,(r,b) in enumerate(zip(q,qb))]
 # Concentration interval calibration is a separate later block, same rule for both arms.
 xm=ox.mean(0);xsd=ox.std(0);xsd[xsd<1e-8]=1;xsd[10:]=np.maximum(xsd[10:],1.)*2;rn=NearestNeighbors(n_neighbors=96,n_jobs=1).fit((ox-xm)/xsd);rabs=np.abs(Y[ix]-ob)
 def scale(x):return np.maximum(100.,np.median(rabs[rn.kneighbors((x-xm)/xsd,return_distance=False)],axis=1))
 ccscale=scale(C);qscale=scale(Q);cscore=np.abs(labels(cal)-cpred)/ccscale;ctail=ords(cal)>=date(2017,8,25).toordinal();factor=max(conformal_q(cscore),conformal_q(cscore[ctail]))
 cfuture=np.maximum(0,ords(q)-date(2017,8,31).toordinal());ci=factor*qscale*(1+np.minimum(.5,cfuture/180))*np.where(sq['ood'],1.25,1.);lo=np.maximum(0,pred-ci);hi=pred+ci
 assert np.isfinite(pred).all() and np.isfinite(hi).all() and (hi>=lo).all()
 def audit(rs,b,z,s):return [{'id':r['id'],'group':group(r),'base':float(x),'proposal':float(y),'ood':bool(f)} for r,x,y,f in zip(rs,b,z,s['ood'])]
 return {'predictions':[{'id':r['id'],'estimate':float(v),'lower':float(l),'upper':float(h)} for r,v,l,h in zip(q,pred,lo,hi)],'claims':claims(q,pred),'utility_forecasts':uf,'fit_count':len(MODELS)*5+1,'selection_mae':mae(vy,vb),'global_base_models':[MODELS[i] for i in global_base],'fold_trace':trace,'memory_rows':len(ix),'utility_fit_rows':cut,'utility_calibration_rows':len(ix)-cut,'utility_fit_end':str(date.fromordinal(int(od[cut-1]))),'utility_calibration_start':str(date.fromordinal(int(od[cut]))),'direct_selection_rows':len(directsel),'utility_adaptation_rows':len(adapt),'utility_interval_calibration_rows':len(ical),'calibration_rows':len(cal),'interval_factor':factor,'utility_interval_factors':[z.tolist() for z in factors],'ood_distance_limit':dlimit,'ood_query_count':int(sq['ood'].sum()),'utility_interval_calibration_audit':[{'id':r['id'],'base':float(b),'lower':si['lo'][i].tolist(),'upper':si['hi'][i].tolist()} for i,(r,b) in enumerate(zip(ical,ib))],'concentration_calibration_audit':[{'id':r['id'],'prediction':float(v),'scale':float(s)} for r,v,s in zip(cal,cpred,ccscale)],'query_concentration_scale':[float(z) for z in qscale],'condition_ledger':ledger,'admitted_groups':[z['group'] for z in ledger if z['admit'] and mode=='AFTERGLOW'],'corrected_query_count':int(np.count_nonzero(np.abs(pred-qb)>1e-9)),'selection_audit':audit(sel,vb,vproposal,vs),'confirmation_audit':audit(conf,fb,fproposal,fs),'query_audit':audit(q,qb,pred,sq)}
if __name__=='__main__':
 mode,c,q=sys.argv[1:];assert mode in ('AFTERGLOW','CONTROL')
 charge,cs=read(c);queries,qs=read(q);start=time.process_time()
 result=run(mode,charge,queries)
 print(json.dumps({'schema':'NIMB_R2_UC_OUTPUT_V1','arm':mode,'charge_sha256':cs,'query_sha256':qs,**result,'cpu_s':time.process_time()-start,'native_admission':False},allow_nan=False,sort_keys=True))
