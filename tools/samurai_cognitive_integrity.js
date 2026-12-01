'use strict';
// SAMURAI R2: exact finite arithmetic, never external fact admission.
function examine(input) {
  const assert=(v,code)=>{if(!v)throw new Error(code)};
  const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const keys=(x,k)=>obj(x)&&Object.keys(x).sort().join("|")===k.slice().sort().join("|");
  const ident=x=>typeof x==="string"&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(x);
  const integer=x=>Number.isSafeInteger(x)&&Math.abs(x)<=1000000;
  const clone=x=>JSON.parse(JSON.stringify(x));
  assert(keys(input,["identity","claims","observations"]),"INPUT_SCHEMA");
  assert(ident(input.identity),"IDENTITY");
  assert(Array.isArray(input.claims)&&input.claims.length>0&&input.claims.length<=128,"CLAIM_LIMIT");
  assert(Array.isArray(input.observations)&&input.observations.length<=256,"OBS_LIMIT");
  const seen=new Set(), states=new Map(), history=[], observations=[], before=clone(input), roots=new Map(), obsIds=new Set();
  for(const o of input.observations){
    assert(keys(o,["id","claim","declared_root","asserted_value"]),"OBS_SCHEMA");
    assert(ident(o.id)&&!obsIds.has(o.id)&&ident(o.claim)&&ident(o.declared_root)&&integer(o.asserted_value),"OBS_VALUE");
    obsIds.add(o.id); observations.push(clone(o));
    if(!roots.has(o.claim))roots.set(o.claim,new Set());
    roots.get(o.claim).add(o.declared_root);
  }
  for(const c of input.claims){
    assert(keys(c,["id","value","expression"]),"CLAIM_SCHEMA");
    assert(ident(c.id)&&!seen.has(c.id)&&integer(c.value),"CLAIM_VALUE");
    seen.add(c.id);
    const e=c.expression;
    assert(obj(e)&&typeof e.op==="string","EXPRESSION");
    let expected=null, reason="", deps=[];
    if(e.op==="external"){
      assert(keys(e,["op"]),"EXTERNAL_SCHEMA");reason="EXTERNAL_EVIDENCE_UNVERIFIED";
    }else if(e.op==="const"){
      assert(keys(e,["op","n"])&&integer(e.n),"CONST_SCHEMA");expected=e.n;
    }else{
      assert(["add","sub","mul"].includes(e.op)&&keys(e,["op","args"])&&Array.isArray(e.args)&&e.args.length===2,"OP_SCHEMA");
      for(const id of e.args)assert(ident(id)&&states.has(id),"UNKNOWN_OR_FORWARD_DEPENDENCY");
      deps=e.args.slice();
      const [a,b]=deps.map(id=>states.get(id));
      if(a.value===null||b.value===null)reason="DEPENDENCY_UNRESOLVED";
      else {
        const z=e.op==="add"?a.value+b.value:e.op==="sub"?a.value-b.value:a.value*b.value;
        if(integer(z))expected=z;else reason="ARITHMETIC_BOUND";
      }
    }
    const state=expected===null?"HOLD":expected===c.value?"RETAINED":"CORRECTED";
    const entry={claim_id:c.id,previous_value:c.value,active_value:expected,status:state,reason:reason||(state==="RETAINED"?"EXACT_MATCH":"EXACT_COUNTEREXAMPLE"),dependencies:deps,declared_root_count:roots.get(c.id)?.size??0,verified_independent_root_count:0,original:clone(c)};
    states.set(c.id,{value:expected,status:state}); history.push(entry);
  }
  for(const o of observations)assert(seen.has(o.claim),"UNKNOWN_OBSERVATION_CLAIM");
  const counts={RETAINED:0,CORRECTED:0,HOLD:0};
  for(const h of history)counts[h.status]++;
  return {schema:"janus.demihead.samurai.cognitive_integrity.v1",mode:"LOCAL_SYNTHETIC_REFERENCE",identity:input.identity,original:before,history,observations,counts,active:Object.fromEntries([...states].map(([id,s])=>[id,s.value])),boundary:{external_truth_verified:false,native_model_exam:false,active_memory_write:false,weight_update:false,authority_delta:0}};
}
module.exports = { examine };
