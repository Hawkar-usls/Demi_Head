'use strict';
// Independent custody and reveal gate. This code never grades its own candidates.
const crypto=require('node:crypto');
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function freezeHoldout({source_sha256,source_id,cutoff,disjoint_evidence}){
 if(typeof source_sha256!=='string'||!/^[a-f0-9]{64}$/.test(source_sha256)||typeof source_id!=='string'||!source_id||typeof cutoff!=='string'||!cutoff||disjoint_evidence!==true)throw Error('UNQUALIFIED_HOLDOUT');
 return Object.freeze({schema:'NIMB_R2_HOLDOUT_CUSTODY',source_sha256,source_id,cutoff,disjoint_evidence:true,qualified:'PENDING_INDEPENDENT_PROVENANCE',native_admission:false});
}
function sealGrades(packet,holdout,grades){
 if(!packet||packet.schema!=='NIMB_R2_BLIND_PACKET_V1'||!holdout||holdout.schema!=='NIMB_R2_HOLDOUT_CUSTODY'||holdout.qualified!=='PASS_INDEPENDENT_PROVENANCE')throw Error('UNQUALIFIED_EXAM');
 if(!Array.isArray(grades)||grades.length!==packet.A.length+packet.B.length)throw Error('INCOMPLETE_GRADES');
 const expected=['A','B'].flatMap(arm=>packet[arm].map((_,index)=>arm+':'+index));
 const ids=new Set();
 for(const g of grades){
  if(!g||!expected.includes(g.id)||ids.has(g.id)||![0,1,2].includes(g.novelty)||![0,1,2].includes(g.usefulness)||typeof g.evidence_ref!=='string'||!g.evidence_ref)throw Error('INVALID_GRADE');
  ids.add(g.id);
 }
 if(ids.size!==expected.length)throw Error('INCOMPLETE_GRADES');
 const sorted=[...grades].sort((a,b)=>a.id.localeCompare(b.id));
 return Object.freeze({schema:'NIMB_R2_SEALED_GRADES',packet_sha256:digest(packet),holdout_sha256:digest(holdout),
  grade_digest:digest(sorted),grades:Object.freeze(sorted.map(x=>Object.freeze({...x}))),status:'SEALED_AWAIT_REVEAL',native_admission:false});
}
function reveal(packet,holdout,sealed,{mapping,nonce,source_digest}={}){
 if(!sealed||sealed.schema!=='NIMB_R2_SEALED_GRADES'||sealed.packet_sha256!==digest(packet)||sealed.holdout_sha256!==digest(holdout)||sealed.grade_digest!==digest(sealed.grades))throw Error('UNSEALED_GRADES');
 if(typeof nonce!=='string'||nonce.length<16||source_digest!==packet.source_digest||!['A','B'].includes(mapping))throw Error('INVALID_REVEAL');
 const swap=parseInt(digest([source_digest,nonce]).slice(0,2),16)%2===1;
 if(mapping!==(swap?'B':'A'))throw Error('MAPPING_MISMATCH');
 const totals={A:{novelty:0,usefulness:0},B:{novelty:0,usefulness:0}};
 for(const g of sealed.grades){const arm=g.id[0];totals[arm].novelty+=g.novelty;totals[arm].usefulness+=g.usefulness;}
 const t=totals[mapping],c=totals[mapping==='A'?'B':'A'];
 return Object.freeze({schema:'NIMB_R2_REVEAL',sealed_grade_digest:sealed.grade_digest,
  treatment:t,control:c,novelty_advantage:t.novelty>c.novelty,usefulness_advantage:t.usefulness>c.usefulness,
  survive:'HOLD',maat:'HOLD',scientific_pass:false,native_admission:false,status:'HOLD_SURVIVE_MAAT_AND_REPLICATION'});
}
module.exports={freezeHoldout,sealGrades,reveal};
