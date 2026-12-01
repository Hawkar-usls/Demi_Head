'use strict';
function createCore(){
 const VERSION="samurai_r4_scoped_v1", RULE="SCOPED_TRI_STATE_INDEX_V1";
 const fields=["subject","relation","object","context","epoch"];
 const copy=x=>JSON.parse(JSON.stringify(x));
 const req=(x,s)=>{if(!x)throw Error(s)};
 const id=x=>typeof x==="string"&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(x);
 const exact=(x,k)=>x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join("|")===k.slice().sort().join("|");
 const key=a=>{req(exact(a,fields)&&fields.every(k=>id(a[k])),"SCOPE_HOLD");return JSON.stringify(fields.map(k=>a[k]))};
 const short=a=>JSON.stringify(fields.slice(0,3).map(k=>a[k]));
 const value=m=>m===1?"TRUE":m===2?"FALSE":"UNKNOWN";
 function prepare(t){
  req(exact(t,["id","contract","facts","queries"])&&id(t.id)&&t.contract===VERSION,"TASK_HOLD");
  req(Array.isArray(t.facts)&&t.facts.length<=512&&Array.isArray(t.queries)&&t.queries.length>0&&t.queries.length<=256,"SIZE_HOLD");
  const seen=new Set();
  return {facts:t.facts.map(f=>{req(exact(f,["id","atom","polarity","kind"])&&id(f.id)&&!seen.has(f.id)&&typeof f.polarity==="boolean"&&["synthetic","external"].includes(f.kind),"FACT_HOLD");seen.add(f.id);return {key:key(f.atom),short:short(f.atom),bit:f.kind==="synthetic"?(f.polarity?1:2):0}}),queries:t.queries.map(a=>({key:key(a),short:short(a)}))};
 }
 function scan(p,legacy=false){
  let operations=0;
  return {values:p.queries.map(q=>{let m=0;for(const f of p.facts){operations++;if(legacy?f.short===q.short:f.key===q.key)m|=f.bit}return value(m)}),get operations(){return operations}};
 }
 function indexed(p){
  let operations=0;const m=new Map();
  for(const f of p.facts){operations++;m.set(f.key,(m.get(f.key)||0)|f.bit)}
  const values=p.queries.map(q=>{operations++;return value(m.get(q.key)||0)});
  return {values,operations};
 }
 function extract(t){
  const p=prepare(t),old=scan(p,true),ref=scan(p);
  const mismatches=ref.values.flatMap((v,i)=>v===old.values[i]?[]:[{query_index:i,legacy:old.values[i],reference:v}]);
  return {schema:"janus.samurai.r4.lesson.v1",rule:RULE,contract:VERSION,source_case:copy(t),mismatches,status:mismatches.length?"LOCAL_CANDIDATE":"NO_LESSON",native_admission:"HOLD"};
 }
 function admitted(l){try{return l.status==="LOCAL_CANDIDATE"&&l.mismatches.length>0&&JSON.stringify(extract(l.source_case))===JSON.stringify(l)}catch{return false}}
 function run(t,l=null,revoked=false){
  const p=prepare(t),eligible=!revoked&&admitted(l);
  const use=eligible&&p.facts.length+p.queries.length<p.facts.length*p.queries.length;
  const r=use?indexed(p):scan(p);
  return {strategy:use?"SCOPED_INDEX":"EXACT_SCAN",values:r.values,operations:r.operations,anticipated_scope_risk:eligible,native_admission:"HOLD"};
 }
 function baseline(t){return scan(prepare(t))}
 function audit(t,l,c){
  const ref=baseline(t);
  req(c&&Array.isArray(c.values)&&c.values.length===ref.values.length&&c.values.every(v=>["TRUE","FALSE","UNKNOWN"].includes(v)),"AUDIT_HOLD");
  const mismatches=ref.values.flatMap((v,i)=>v===c.values[i]?[]:[i]);
  return {schema:"janus.samurai.r4.audit.v1",source_case:copy(t),candidate:copy(c.values),reference:ref.values,mismatches,status:admitted(l)?mismatches.length?"REVOKE_CANDIDATE":"RETAIN_LOCAL_CANDIDATE":"HOLD",native_admission:"HOLD"};
 }
 return {VERSION,RULE,extract,admitted,run,baseline,audit};
}
module.exports=createCore();
