'use strict';
const {createSpace}=require('./nimb_glow_r1.cjs');
const version='NIMB_GLOW_PREDICT_R1';
function time(s){
  if(typeof s!=='string'||!Number.isFinite(Date.parse(s))||new Date(s).toISOString()!==s) throw Error('INVALID_TIMESTAMP');
  return Date.parse(s);
}
const asc=(a,b)=>a.experiment_id<b.experiment_id?-1:a.experiment_id>b.experiment_id?1:0;
function fit(doc,rows,candidates,asOf){
  const cutoff=time(asOf),space=createSpace(doc),seen=new Set(),groups=new Map(),bands=new Map();
  function accept(r){
    if(!r||typeof r.experiment_id!=='string'||!r.experiment_id||typeof r.family!=='string'||!/^[a-z][a-z0-9_-]{0,39}$/.test(r.family)) throw Error('INVALID_EXPERIMENT');
    if(seen.has(r.experiment_id)) throw Error('DUPLICATE_EXPERIMENT');
    seen.add(r.experiment_id);
    const branch=space.decode(r.rank);
    return {branch,band:branch.distance<=2?'near':'far'};
  }
  const resolved={n:0,w:0};
  for(const r of rows){
    const {band}=accept(r),start=time(r.started_at);
    if(r.resolved_at===null){if(r.useful!==null)throw Error('INVALID_UNRESOLVED');continue;}
    const end=time(r.resolved_at);
    if(start>=end||typeof r.useful!=='boolean')throw Error('INVALID_RESOLUTION');
    if(end>=cutoff)continue;
    resolved.n++;resolved.w+=Number(r.useful);
    for(const [m,k] of [[groups,r.family],[bands,r.family+':'+band]]){
      const c=m.get(k)??{n:0,w:0};c.n++;c.w+=Number(r.useful);m.set(k,c);
    }
  }
  const predictions=candidates.map(r=>{
    const {branch,band}=accept(r),g=groups.get(r.family)??resolved,c=bands.get(r.family+':'+band)??{n:0,w:0};
    const prior=(g.w+1)/(g.n+2);
    return {experiment_id:r.experiment_id,branch_id:branch.id,family:r.family,band,
      probability:(c.w+4*prior)/(c.n+4),baseline_probability:prior,evidence_count:c.n,
      status:c.n<4?'INSUFFICIENT_EVIDENCE':'ADVISORY'};
  });
  predictions.sort((a,b)=>Number(b.status==='ADVISORY')-Number(a.status==='ADVISORY')||b.probability-a.probability||asc(a,b));
  return {version,as_of:asOf,training_count:resolved.n,native_admission:false,predictions};
}
function evaluate(doc,rows){
  const sorted=[...rows].sort((a,b)=>time(a.started_at)-time(b.started_at)),scores=[],choices=[];
  for(let i=0;i<sorted.length;){
    const now=sorted[i].started_at;let j=i+1;
    while(j<sorted.length&&sorted[j].started_at===now)j++;
    const batch=sorted.slice(i,j),byId=new Map(batch.map(r=>[r.experiment_id,r]));
    const f=fit(doc,sorted.slice(0,i),batch.map(({experiment_id,family,rank})=>({experiment_id,family,rank})),now);
    for(const p of f.predictions){
      const o=byId.get(p.experiment_id);
      if(o.resolved_at===null){if(o.useful!==null)throw Error('INVALID_UNRESOLVED');continue;}
      if(time(o.resolved_at)<=time(now)||typeof o.useful!=='boolean')throw Error('INVALID_RESOLUTION');
      const y=Number(o.useful);
      scores.push({...p,as_of:now,training_count:f.training_count,brier:(p.probability-y)**2,baseline_brier:(p.baseline_probability-y)**2});
    }
    if(batch.length>1&&batch.every(r=>r.resolved_at!==null)){
      const [a]=f.predictions,[b]=[...f.predictions].sort((x,y)=>y.baseline_probability-x.baseline_probability||asc(x,y));
      choices.push({predictor:Number(byId.get(a.experiment_id).useful),baseline:Number(byId.get(b.experiment_id).useful),oracle:Number(batch.some(r=>r.useful))});
    }
    i=j;
  }
  const avg=(a,k)=>a.length?a.reduce((s,x)=>s+x[k],0)/a.length:null;
  const advisory=scores.filter(p=>p.status==='ADVISORY'),p=avg(choices,'predictor'),b=avg(choices,'baseline'),o=avg(choices,'oracle');
  return {version,scored:scores.length,advisory:advisory.length,
    brier:avg(scores,'brier'),baseline_brier:avg(scores,'baseline_brier'),
    advisory_brier:avg(advisory,'brier'),advisory_baseline_brier:avg(advisory,'baseline_brier'),
    unit_budget_top1:{batches:choices.length,predictor_yield:p,baseline_yield:b,predictor_regret:o===null?null:o-p,baseline_regret:o===null?null:o-b},
    native_admission:false,scores};
}
module.exports={fit,evaluate};
if(require.main===module){
  const fs=require('node:fs'),[mode,space,rows,candidates,asOf]=process.argv.slice(2);
  const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
  if(mode==='evaluate')console.log(JSON.stringify(evaluate(read(space),read(rows)),null,2));
  else if(mode==='forecast')console.log(JSON.stringify(fit(read(space),read(rows),read(candidates),asOf),null,2));
  else throw Error('Usage: node tools/nimb_glow_predict_r1.cjs evaluate SPACE ROWS | forecast SPACE ROWS CANDIDATES AS_OF');
}
