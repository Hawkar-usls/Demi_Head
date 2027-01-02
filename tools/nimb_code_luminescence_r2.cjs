'use strict';
// NIMB CODE LUMINESCENCE R2 — experimental, offline, deterministic afterglow.
// No I/O, no native training, no scientific claims. A candidate generator, not an examiner.
const crypto=require('node:crypto');
const hash=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function charge(records){
  if(!Array.isArray(records)||records.length<2)throw Error('INSUFFICIENT_RECORDS');
  const seen=new Set();
  const items=records.map(r=>{
    if(!r||typeof r.id!=='string'||!r.id||typeof r.statement!=='string'||!r.statement.trim()||typeof r.source_sha256!=='string'||!/^[a-f0-9]{64}$/.test(r.source_sha256)||seen.has(r.id))throw Error('INVALID_RECORD');
    seen.add(r.id);
    return Object.freeze({id:r.id,statement:r.statement,source_sha256:r.source_sha256});
  });
  return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_CHARGE',records:Object.freeze(items),source_digest:hash(items),native_admission:false});
}
function isolate(charged){
  if(!charged||charged.schema!=='NIMB_CODE_LUMINESCENCE_R2_CHARGE')throw Error('INVALID_CHARGE');
  // Snapshot copied into a sealed immutable value. Subsequent calls accept no external data.
  const records=charged.records.map(r=>Object.freeze({...r}));
  return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_ISOLATED',records:Object.freeze(records),source_digest:hash(records),native_admission:false});
}
function afterglow(snapshot,{maxCandidates=16}={}){
  if(!snapshot||snapshot.schema!=='NIMB_CODE_LUMINESCENCE_R2_ISOLATED'||hash(snapshot.records)!==snapshot.source_digest)throw Error('INVALID_SNAPSHOT');
  if(!Number.isInteger(maxCandidates)||maxCandidates<1||maxCandidates>32)throw Error('INVALID_BUDGET');
  const candidates=[];
  for(let i=0;i<snapshot.records.length&&candidates.length<maxCandidates;i++){
    for(let j=i+1;j<snapshot.records.length&&candidates.length<maxCandidates;j++){
      const a=snapshot.records[i],b=snapshot.records[j];
      // Explicitly labeled juxtaposition, not a factual inference or validated knowledge.
      candidates.push(Object.freeze({id:hash([snapshot.source_digest,a.id,b.id]),kind:'UNVERIFIED_RELATIONSHIP',
        question:`What independently verifiable relationship, if any, connects [${a.id}] and [${b.id}]?`,
        evidence_refs:Object.freeze([a.id,b.id]),status:'HYPOTHESIS',admission:false}));
    }
  }
  return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_AFTERGLOW',source_digest:snapshot.source_digest,
    candidates:Object.freeze(candidates),evidence_class:'HYPOTHESIS',native_admission:false});
}
function pairedExperiment(treatment,control){
  const a=afterglow(isolate(charge(treatment)));
  const b=afterglow(isolate(charge(control)));
  return Object.freeze({schema:'NIMB_CODE_LUMINESCENCE_R2_PAIRED',
    treatment:a,control:b,independent_exam:'PENDING',survive:'HOLD',maat:'HOLD',
    novelty:'UNVERIFIED',correctness:'UNVERIFIED',leakage:'UNVERIFIED',native_admission:false,
    result:'HOLD_INDEPENDENT_EXAM'});
}
module.exports={charge,isolate,afterglow,pairedExperiment};
