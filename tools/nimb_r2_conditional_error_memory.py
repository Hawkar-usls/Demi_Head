"""Conditional Error Memory, descendant of AEM; no Native training or checkpoint writes."""
import sys,json,time,math,itertools
from datetime import date
import numpy as np
from sklearn.neighbors import NearestNeighbors
from nimb_r2_adaptive_error_memory import model,read,mae,conformal_q,quantile,MODELS,KS
FIELDS=('date','hour','temp','rain','snow','clouds','weather','holiday')
WEATHER=('Clear','Clouds','Rain','Drizzle','Snow','Mist','Fog','Haze','Thunderstorm','Smoke','Squall')
G=(0,1,2,3,4,5,6,7)
def group(r):
 return 4*int(date.fromisoformat(r['date']).weekday()>=5 or r['holiday'])+r['hour']//6
def encode(rs):
 out=[]
 for r in rs:
  d=date.fromisoformat(r['date']);h=r['hour'];a=2*math.pi*(d.timetuple().tm_yday-1)/365.25;b=2*math.pi*h/24
  out.append([r['temp'],math.log1p(r['rain']),math.log1p(r['snow']),r['clouds'],r['holiday'],math.sin(a),math.cos(a),math.sin(b),math.cos(b),int(d.weekday()>=5)]+[int(r['weather']==x) for x in WEATHER]+[int(r['weather'] not in WEATHER)]+[int(h==i) for i in range(24)]+[int(d.weekday()==i) for i in range(7)])
 return np.array(out,float)
def labels(rs):return np.array([r['cnt'] for r in rs],float)
def fit_pool(x,y,q):
 return np.array([np.maximum(0,model(i).fit(x,y).predict(q)) for i in MODELS]).T
def blend(p,inds):return p[:,inds].mean(1)
def grp(rs):return np.array([group(r) for r in rs])
def signp(ds):
 pos=sum(x>1e-9 for x in ds);neg=sum(x< -1e-9 for x in ds);n=pos+neg
 return (sum(math.comb(n,i) for i in range(pos,n+1))/2**n if n else 1.),n
def evidence(rs,y,base,proposed):
 d=np.abs(y-base)-np.abs(y-proposed);days={}
 for r,z in zip(rs,d):days[r['date']]=days.get(r['date'],0.)+float(z)
 p,n=signp(list(days.values()));bm=mae(y,base);pm=mae(y,proposed)
 return {'n':len(rs),'base_mae':bm,'proposal_mae':pm,'relative_gain':1-pm/bm if bm>0 else 0.,'nonzero':int(np.count_nonzero(np.abs(proposed-base)>1e-9)),'day_blocks_nonzero':n,'one_sided_day_sign_p':p}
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
 tr=[r for r in rows if r['date']<='2017-12-31'];sel=[r for r in rows if '2018-01-01'<=r['date']<='2018-02-28'];conf=[r for r in rows if '2018-03-01'<=r['date']<='2018-04-30'];cal=[r for r in rows if '2018-05-01'<=r['date']<='2018-06-30']
 assert len(tr)+len(sel)+len(conf)+len(cal)==len(rows) and min(len(tr),len(sel),len(conf),len(cal),len(q))>=384 and all(r['date']>='2018-07-01' for r in q)
 X=encode(tr);Y=labels(tr);V=encode(sel);F=encode(conf);C=encode(cal);Q=encode(q)
 dates=sorted({r['date'] for r in tr});start=len(dates)*2//5;bounds=[start+(len(dates)-start)*i//4 for i in range(5)]
 oof=[];ix=[];trace=[]
 for a,b in zip(bounds,bounds[1:]):
  past=np.array([r['date']<dates[a] for r in tr]);test=np.array([dates[a]<=r['date']<=dates[b-1] for r in tr])
  assert past.sum()>0 and test.sum()>0 and not (past&test).any()
  oof.append(fit_pool(X[past],Y[past],X[test]));ix.extend(np.flatnonzero(test))
  trace.append({'train_end':max(r['date'] for r,z in zip(tr,past) if z),'test_start':dates[a],'test_end':dates[b-1],'train_n':int(past.sum()),'test_n':int(test.sum())})
 O=np.concatenate(oof);ix=np.array(ix)
 full=fit_pool(X,Y,np.concatenate([V,F,C,Q]));pv,pf,pc,pq=np.split(full,[len(V),len(V)+len(F),len(V)+len(F)+len(C)])
 groups=[grp(rs) for rs in (sel,conf,cal,q)];vg,fg,cg,qg=groups;yg=grp([tr[i] for i in ix])
 choices=[(i,) for i in range(len(MODELS))]+list(itertools.combinations(range(len(MODELS)),2))
 vy=labels(sel);fy=labels(conf);global_base=min(choices,key=lambda z:(mae(vy,blend(pv,z)),z))
 # CONTROL is also conditional: choose among 21 strong direct models / blends within each regime.
 direct={}
 for g in G:
  mask=vg==g
  assert mask.sum()>=32
  best=min(choices,key=lambda z:(mae(vy[mask],blend(pv[mask],z)),z))
  direct[g]=best if mae(vy[mask],blend(pv[mask],best))<=.99*mae(vy[mask],blend(pv[mask],global_base)) else global_base
 def predict(p,gs):
  out=np.zeros(len(gs))
  for g in G:
   mask=gs==g;out[mask]=blend(p[mask],direct[g])
  return out
 vb,fb,cb,qb=[predict(p,gs) for p,gs in zip((pv,pf,pc,pq),groups)]
 res=Y[ix]-predict(O,yg);ox=X[ix];mu=ox.mean(0);sd=ox.std(0);sd[sd<1e-8]=1;sd[10:]=np.maximum(1.,sd[10:])*2
 nn=NearestNeighbors(n_neighbors=max(KS),algorithm='kd_tree',n_jobs=1).fit((ox-mu)/sd)
 def stats(z,k):
  dist,ids=nn.kneighbors((z-mu)/sd,n_neighbors=k);e=res[ids];med=np.median(e,axis=1);mad=np.median(np.abs(e-med[:,None]),axis=1)
  agree=np.mean(np.sign(e)==np.sign(med[:,None]),axis=1);scale=np.maximum(50.,np.median(np.abs(e),axis=1))
  return med,mad,agree,dist[:,-1],scale
 vs,fs,cs,qs=[{k:stats(z,k) for k in KS} for z in (V,F,C,Q)]
 cap=quantile(np.abs(res),.90)
 def corr(s,limit,w,ag):
  med,mad,agree,dist,_=s
  reliability=np.minimum(1.,np.maximum(0.,2*agree-1))*np.minimum(1.,np.abs(med)/(mad+50.))
  good=(agree>=ag)&(dist<=limit)&(np.abs(med)>=50.)
  return np.where(good,w*reliability*np.clip(med,-cap,cap),0.)
 ledger=[];vproposal=vb.copy();fproposal=fb.copy();cc=np.zeros(len(C));qc=np.zeros(len(Q))
 for g in G:
  vm=vg==g;fm=fg==g;cm=cg==g;qm=qg==g
  sr=[r for r,z in zip(sel,vm) if z];fr=[r for r,z in zip(conf,fm) if z];opts=[]
  for k in KS:
   lim=quantile(vs[k][3][vm],.90)
   for w in (.5,1.):
    for ag in (.65,.75):
     vp=np.maximum(0,vb[vm]+corr(vs[k],lim,w,ag)[vm])
     ev=evidence(sr,vy[vm],vb[vm],vp)
     opts.append({'k':k,'weight':w,'agreement_min':ag,'distance_limit':lim,'discovery':ev})
  eligible=[o for o in opts if o['discovery']['relative_gain']>=.01 and o['discovery']['nonzero']>=32]
  chosen=min(eligible,key=lambda o:(o['discovery']['proposal_mae'],o['k'],o['weight'],o['agreement_min'])) if eligible else None
  confirm=None;admit=False
  if chosen:
   k=chosen['k'];w=chosen['weight'];ag=chosen['agreement_min'];lim=chosen['distance_limit']
   vproposal[vm]=np.maximum(0,vb[vm]+corr(vs[k],lim,w,ag)[vm])
   fproposal[fm]=np.maximum(0,fb[fm]+corr(fs[k],lim,w,ag)[fm])
   confirm=evidence(fr,fy[fm],fb[fm],fproposal[fm])
   admit=confirm['relative_gain']>=.01 and confirm['nonzero']>=32 and confirm['day_blocks_nonzero']>=10 and confirm['one_sided_day_sign_p']<=.05/8
   if admit and mode=='AFTERGLOW':
    cc[cm]=corr(cs[k],lim,w,ag)[cm];qc[qm]=corr(qs[k],lim,w,ag)[qm]
  ledger.append({'group':g,'direct_models':[MODELS[i] for i in direct[g]],'discovery_candidates':opts,'selected':chosen,'confirmation':confirm,'admit':bool(admit)})
 calp=np.maximum(0,cb+cc);p=np.maximum(0,qb+qc)
 cscale=cs[96][4];qscale=qs[96][4];factor=conformal_q(np.abs(labels(cal)-calp)/cscale);lo=np.maximum(0,p-factor*qscale);hi=p+factor*qscale
 assert np.isfinite(p).all() and np.isfinite(hi).all() and (hi>=lo).all()
 def audit(rs,b,z):return [{'id':r['id'],'group':group(r),'base':float(x),'proposal':float(y)} for r,x,y in zip(rs,b,z)]
 return {'predictions':[{'id':r['id'],'estimate':float(v),'lower':float(l),'upper':float(h)} for r,v,l,h in zip(q,p,lo,hi)],'claims':claims(q,p),'fit_count':len(MODELS)*5,'selection_mae':mae(vy,vb),'global_base_models':[MODELS[i] for i in global_base],'fold_trace':trace,'memory_rows':len(res),'calibration_rows':len(cal),'interval_factor':factor,'condition_ledger':ledger,'admitted_groups':[z['group'] for z in ledger if z['admit'] and mode=='AFTERGLOW'],'corrected_query_count':int(np.count_nonzero(np.abs(p-qb)>1e-9)),'selection_audit':audit(sel,vb,vproposal),'confirmation_audit':audit(conf,fb,fproposal),'query_audit':audit(q,qb,p)}
if __name__=='__main__':
 mode,c,q=sys.argv[1:];assert mode in ('AFTERGLOW','CONTROL')
 charge,cs=read(c);queries,qs=read(q);start=time.process_time()
 result=run(mode,charge,queries)
 print(json.dumps({'schema':'NIMB_R2_CEM_OUTPUT_V1','arm':mode,'charge_sha256':cs,'query_sha256':qs,**result,'cpu_s':time.process_time()-start,'native_admission':False},allow_nan=False,sort_keys=True))
