'use strict';
// Bounded offline deduction on explicit typed facts, not natural-language understanding.
// Unknown/unsupported text abstains; no source I/O, learning or scientific admission.
const crypto=require('node:crypto');
const hash=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const oid=x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x);
function charge(records){
 if(!Array.isArray(records)||records.length<2||records.length>64)throw Error('INSUFFICIENT_OR_UNBOUNDED_RECORDS');
 const seen=new Set();
 const items=records.map(r=>{
  if(!r||typeof r.id!=='string'||!r.id||typeof r.statement!=='string'||!r.statement.trim()||r.statement.length>16000||typeof r.source_sha256!=='string'||!/^[a-f0-9]{64}$/.test(r.source_sha256)||seen.has(r.id))throw Error('INVALID_RECORD');
  seen.add(r.id);return Object.freeze({id:r.id,statement:r.statement,source_sha256:r.source_sha256});
 });
 return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_CHARGE',records:Object.freeze(items),source_digest:hash(items),native_admission:false});
}
function isolate(charged){
 if(charged?.schema!=='NIMB_CODE_LUMINESCENCE_R2_CHARGE'||hash(charged.records)!==charged.source_digest)throw Error('INVALID_CHARGE');
 const records=charged.records.map(r=>Object.freeze({...r}));
 return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_ISOLATED',records:Object.freeze(records),source_digest:hash(records),native_admission:false});
}
function validatedFacts(snapshot,maxCandidates){
 if(snapshot?.schema!=='NIMB_CODE_LUMINESCENCE_R2_ISOLATED'||hash(snapshot.records)!==snapshot.source_digest)throw Error('INVALID_SNAPSHOT');
 if(!Number.isInteger(maxCandidates)||maxCandidates<1||maxCandidates>32)throw Error('INVALID_BUDGET');
 const facts=[];
 for(const r of snapshot.records){
  let f;try{f=JSON.parse(r.statement)}catch{continue;}
  if(f?.predicate==='GIT_PARENT'&&oid(f.child)&&oid(f.parent)&&f.child!==f.parent)facts.push({child:f.child,parent:f.parent,ref:r.id});
 }
 return facts;
}
function claimFrom(a,b){
 if(a.parent!==b.child||a.child===b.parent||a.ref===b.ref)return null;
 return {claim:{predicate:'GIT_ANCESTOR',descendant:a.child,ancestor:b.parent},evidence_refs:[a.ref,b.ref].sort()};
}
function finalize(snapshot,facts,raw,maxCandidates,pairVisits){
 const direct=new Set(facts.map(f=>f.child+':'+f.parent));
 const seen=new Map();
 for(const c of raw){
  const key=c.claim.descendant+':'+c.claim.ancestor;
  if(direct.has(key))continue;
  const old=seen.get(key);if(!old||JSON.stringify(c.evidence_refs)<JSON.stringify(old.evidence_refs))seen.set(key,c);
 }
 const candidates=[...seen.entries()].sort(([a],[b])=>a.localeCompare(b)).slice(0,maxCandidates).map(([,c])=>Object.freeze({id:hash([snapshot.source_digest,c.claim]),claim:Object.freeze(c.claim),evidence_refs:Object.freeze(c.evidence_refs),status:'HYPOTHESIS',admission:false}));
 return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_AFTERGLOW',source_digest:snapshot.source_digest,candidates:Object.freeze(candidates),fact_count:facts.length,pair_visits:pairVisits,evidence_class:'UNVERIFIED_DEDUCTION',native_admission:false,status:candidates.length?'HOLD_INDEPENDENT_VERIFICATION':'ABSTAIN_INSUFFICIENT_SUPPORTED_FACTS'});
}
function afterglow(snapshot,{maxCandidates=16}={}){
 const facts=validatedFacts(snapshot,maxCandidates),raw=[];let pairVisits=0;
 for(const a of facts)for(const b of facts){pairVisits++;const c=claimFrom(a,b);if(c)raw.push(c);}
 return finalize(snapshot,facts,raw,maxCandidates,pairVisits);
}
function pairedExperiment(treatment,control){
 const a=afterglow(isolate(charge(treatment))),b=afterglow(isolate(charge(control)));
 return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_PAIRED',treatment:a,control:b,independent_exam:'PENDING',survive:'HOLD',maat:'HOLD',novelty:'UNVERIFIED',correctness:'UNVERIFIED',leakage:'UNVERIFIED',native_admission:false,result:'HOLD_INDEPENDENT_EXAM'});
}
module.exports={charge,isolate,afterglow,pairedExperiment,validatedFacts,claimFrom,finalize};
