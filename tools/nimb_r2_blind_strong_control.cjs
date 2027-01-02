'use strict';
// Matched-source equal-pair-budget comparator; protocol scaffolding only.
const crypto=require('node:crypto');
const {charge,isolate,afterglow}=require('./nimb_code_luminescence_r2.cjs');
const sha=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function strongControl(snapshot,{maxCandidates=16}={}){
 if(!snapshot||snapshot.schema!=='NIMB_CODE_LUMINESCENCE_R2_ISOLATED'||sha(snapshot.records)!==snapshot.source_digest)throw Error('INVALID_SNAPSHOT');
 if(!Number.isInteger(maxCandidates)||maxCandidates<1||maxCandidates>32)throw Error('INVALID_BUDGET');
 const out=[];
 for(let i=0;i<snapshot.records.length&&out.length<maxCandidates;i++)
  for(let j=i+1;j<snapshot.records.length&&out.length<maxCandidates;j++){
   const a=snapshot.records[i],b=snapshot.records[j];
   out.push(Object.freeze({id:sha([snapshot.source_digest,a.id,b.id,'control']),
     question:`Compare the independently checkable evidence and limitations of [${a.id}] versus [${b.id}]; identify a falsifiable disagreement, if any.`,
     evidence_refs:Object.freeze([a.id,b.id]),status:'HYPOTHESIS',admission:false}));
  }
 return Object.freeze({candidates:Object.freeze(out),source_digest:snapshot.source_digest,native_admission:false});
}
function blindPacket(records,{maxCandidates=16,blindingNonce}={}){
 if(typeof blindingNonce!=='string'||blindingNonce.length<16)throw Error('BLINDING_NONCE_REQUIRED');
 const snapshot=isolate(charge(records));
 const a=afterglow(snapshot,{maxCandidates});
 const b=strongControl(snapshot,{maxCandidates});
 const arms=[a.candidates,b.candidates];
 const swap=parseInt(sha([snapshot.source_digest,blindingNonce]).slice(0,2),16)%2===1;
 const packet=Object.freeze({schema:'NIMB_R2_BLIND_PACKET_V1',source_digest:snapshot.source_digest,
   A:Object.freeze(arms[swap?1:0].map(c=>({question:c.question,evidence_refs:c.evidence_refs}))),
   B:Object.freeze(arms[swap?0:1].map(c=>({question:c.question,evidence_refs:c.evidence_refs}))),
   arm_count_equal:a.candidates.length===b.candidates.length,
   independent_novelty:'PENDING',independent_usefulness:'PENDING',
   survive:'HOLD',maat:'HOLD',native_admission:false,status:'HOLD_BLIND_HOLDOUT'});
 const custody=Object.freeze({packet_sha256:sha(packet),mapping_commitment_sha256:sha([snapshot.source_digest,blindingNonce,swap]),
   // Reveal only after sealed independent grader receipt.
   reveal_required:true});
 return Object.freeze({packet,custody});
}
module.exports={strongControl,blindPacket};
