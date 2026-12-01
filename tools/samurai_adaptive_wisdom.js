'use strict';
// Explicit scoped, three-valued synthetic semantic revision. Not natural language inference.
function adaptive(input){
  const fail=(s)=>{throw Error(s)};
  const ensure=(v,s)=>{if(!v)fail(s)};
  const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const keys=(x,k)=>obj(x)&&Object.keys(x).sort().join("|")===k.slice().sort().join("|");
  const ident=x=>typeof x==="string"&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(x);
  const copy=x=>JSON.parse(JSON.stringify(x));
  const T="TRUE",F="FALSE",U="UNKNOWN";
  const atomKeys=["subject","relation","object","context","epoch"];
  const atomKey=a=>{ensure(keys(a,atomKeys)&&atomKeys.every(k=>ident(a[k])),"ATOM_SCOPE_HOLD");return JSON.stringify(atomKeys.map(k=>a[k]))};
  const validFact=f=>{ensure(keys(f,["id","atom","polarity","kind"])&&ident(f.id)&&typeof f.polarity==="boolean"&&["synthetic","external"].includes(f.kind),"FACT_SCHEMA_HOLD");return atomKey(f.atom)};
  ensure(keys(input,["identity","facts","claims","updates"])&&ident(input.identity),"INPUT_SCHEMA_HOLD");
  for(const [name,max] of [["facts",256],["claims",128],["updates",256]])ensure(Array.isArray(input[name])&&input[name].length<=max,"SIZE_HOLD");
  ensure(input.claims.length>0,"EMPTY_CLAIMS_HOLD");
  const before=copy(input),allIds=new Set(),active=new Map(),eventHistory=[];
  for(const f of input.facts){validFact(f);ensure(!allIds.has(f.id),"DUPLICATE_FACT_HOLD");allIds.add(f.id);active.set(f.id,copy(f))}
  const deps=new Map(),atoms=new Map(),claims=new Map();
  function validateExpr(e,depth,a,d){
    ensure(depth<=8&&obj(e),"EXPRESSION_DEPTH_HOLD");
    if(e.op==="atom"){ensure(keys(e,["op","atom"]),"EXPR_SCHEMA_HOLD");a.add(atomKey(e.atom))}
    else if(e.op==="ref"){ensure(keys(e,["op","id"])&&claims.has(e.id),"DEPENDENCY_ORDER_HOLD");d.add(e.id)}
    else if(e.op==="not"){ensure(keys(e,["op","arg"]),"EXPR_SCHEMA_HOLD");validateExpr(e.arg,depth+1,a,d)}
    else if(e.op==="and"||e.op==="or"){ensure(keys(e,["op","args"])&&Array.isArray(e.args)&&e.args.length===2,"EXPR_SCHEMA_HOLD");for(const x of e.args)validateExpr(x,depth+1,a,d)}
    else fail("OP_HOLD");
  }
  for(const c of input.claims){
    ensure(keys(c,["id","expr"])&&ident(c.id)&&!claims.has(c.id),"CLAIM_SCHEMA_HOLD");
    const a=new Set(),d=new Set();validateExpr(c.expr,0,a,d);claims.set(c.id,c.expr);atoms.set(c.id,a);deps.set(c.id,d);
  }
  function evaluate(facts){
    const index=new Map(),results=new Map();
    for(const f of facts.values()){
      if(f.kind!=="synthetic")continue;
      const k=atomKey(f.atom);if(!index.has(k))index.set(k,new Set());index.get(k).add(f.polarity);
    }
    function ev(e){
      if(e.op==="atom"){const v=index.get(atomKey(e.atom));return !v||v.size!==1?U:v.has(true)?T:F}
      if(e.op==="ref")return results.get(e.id);
      if(e.op==="not"){const a=ev(e.arg);return a===U?U:a===T?F:T}
      const [a,b]=e.args.map(ev);
      if(e.op==="and")return a===F||b===F?F:a===T&&b===T?T:U;
      return a===T||b===T?T:a===F&&b===F?F:U;
    }
    for(const [id,e] of claims)results.set(id,ev(e));
    return results;
  }
  const initial=evaluate(active);
  // Predict conservative scope of potentially affected claims before evaluating the revised graph.
  const touched=new Set(),next=new Map(active),updateIds=new Set();
  for(const u of input.updates){
    ensure(obj(u)&&ident(u.id)&&!updateIds.has(u.id),"UPDATE_ID_HOLD");updateIds.add(u.id);
    if(u.op==="add"){
      ensure(keys(u,["id","op","fact"]),"UPDATE_SCHEMA_HOLD");
      const k=validFact(u.fact);ensure(!allIds.has(u.fact.id),"FACT_REUSE_HOLD");allIds.add(u.fact.id);
      next.set(u.fact.id,copy(u.fact));if(u.fact.kind==="synthetic")touched.add(k);
      eventHistory.push({event:copy(u),previous:null});
    }else if(u.op==="retract"){
      ensure(keys(u,["id","op","fact_id"])&&next.has(u.fact_id),"RETRACT_TARGET_HOLD");
      const f=next.get(u.fact_id);if(f.kind==="synthetic")touched.add(atomKey(f.atom));next.delete(u.fact_id);
      eventHistory.push({event:copy(u),previous:copy(f)});
    }else fail("UPDATE_OP_HOLD");
  }
  const predicted=new Set();
  for(const id of claims.keys())if([...atoms.get(id)].some(k=>touched.has(k))||[...deps.get(id)].some(k=>predicted.has(k)))predicted.add(id);
  const revised=evaluate(next),history=[],lessons=[];
  for(const id of claims.keys()){
    const old=initial.get(id),now=revised.get(id);
    const status=old===now?"RETAINED":now===U?"WITHHELD":old===U?"RESOLVED_IN_MODEL":"REVISED_IN_MODEL";
    history.push({id,before:old,after:now,status,expression:copy(claims.get(id)),dependencies:[...deps.get(id)]});
    if(old!==now)lessons.push({claim_id:id,previous:old,revised:now,classification:"SYNTHETIC_LESSON_CANDIDATE",admission:"HOLD",principle:now===U?"DO_NOT_CONFLATE_UNKNOWN_WITH_FALSE":"RECHECK_SCOPE_AND_DEPENDENCIES"});
  }
  const actual=history.filter(x=>x.before!==x.after).map(x=>x.id);
  return {schema:"janus.samurai.r3.result.v1",mode:"SYNTHETIC_REFERENCE_ONLY",identity:input.identity,original:before,event_history:eventHistory,active_facts:[...next.values()].map(copy),history,lesson_candidates:lessons,prediction:{kind:"STATIC_DEPENDENCY_IMPACT_NOT_NATIVE_TACHYON",predicted:[...predicted],actual,missed:actual.filter(x=>!predicted.has(x)),overpredicted:[...predicted].filter(x=>!actual.includes(x)),all_claims_baseline:claims.size},boundary:{authority_delta:0,external_truth_verified:false,native_inference:false,persistent_memory_write:false,weight_update:false,independent_exam:false}};
}
module.exports={adaptive};
