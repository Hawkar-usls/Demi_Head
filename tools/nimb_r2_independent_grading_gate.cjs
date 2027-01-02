'use strict';
// Cryptographic custody verification relative to externally configured trusted keys.
// No keys are provisioned by this module. Signatures alone do not prove source independence.
const crypto=require('node:crypto');
const roots=require('../protocol/NIMB_R2_TRUST_ROOTS.json');
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const when=x=>typeof x==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(x)&&Number.isFinite(Date.parse(x));
function requireThat(condition,code){if(!condition)throw Error(code);}
function keyFingerprint(pem){
 const key=crypto.createPublicKey(pem);
 requireThat(key.asymmetricKeyType==='ed25519','INVALID_TRUST_KEY');
 return crypto.createHash('sha256').update(key.export({type:'spki',format:'der'})).digest('hex');
}
// For fixtures, a verifier can be constructed with ephemeral keys. Its result is always
// signature verification only, never a scientific PASS or native admission.
function createVerifier(trust){
 const roles=['holdout','custodian','grader'];
 const keys=roles.map(role=>trust?.[role]);
 requireThat(keys.every(k=>typeof k==='string'&&k.length),'TRUST_ROOTS_NOT_PROVISIONED');
 requireThat(new Set(keys.map(keyFingerprint)).size===3,'TRUST_ROLES_NOT_DISTINCT');
 function verified(envelope,role,schema){
  requireThat(envelope&&envelope.payload?.schema===schema&&typeof envelope.signature==='string'&&/^[a-f0-9]{128}$/.test(envelope.signature),'SIGNED_RECEIPT_REQUIRED');
  requireThat(crypto.verify(null,Buffer.from(JSON.stringify(envelope.payload)),keys[roles.indexOf(role)],Buffer.from(envelope.signature,'hex')),'INVALID_RECEIPT_SIGNATURE');
  return envelope.payload;
 }
 function freezeHoldout(envelope){
  const h=verified(envelope,'holdout','NIMB_R2_HOLDOUT_ATTESTATION_V2');
  requireThat(hex(h.source_sha256)&&hex(h.charge_manifest_sha256)&&hex(h.disjoint_evidence_sha256)&&typeof h.source_id==='string'&&h.source_id.length>0&&when(h.frozen_at)&&h.verdict==='PASS_INDEPENDENT_PROVENANCE','UNQUALIFIED_HOLDOUT');
  return Object.freeze({...h});
 }
 function verifyCustody(packet,custody,holdoutEnvelope,commitEnvelope){
  const h=freezeHoldout(holdoutEnvelope);
  requireThat(packet?.schema==='NIMB_R2_BLIND_PACKET_V2'&&Array.isArray(packet.A)&&Array.isArray(packet.B)&&packet.A.length>0&&packet.A.length===packet.B.length&&hex(packet.source_digest),'INVALID_BLIND_PACKET');
  requireThat(custody?.packet_sha256===digest(packet)&&hex(custody.mapping_commitment_sha256),'INVALID_CUSTODY');
  const c=verified(commitEnvelope,'custodian','NIMB_R2_CUSTODY_ATTESTATION_V2');
  requireThat(c.packet_sha256===digest(packet)&&c.mapping_commitment_sha256===custody.mapping_commitment_sha256&&c.holdout_attestation_sha256===digest(holdoutEnvelope)&&c.source_digest===packet.source_digest&&h.charge_manifest_sha256===packet.source_digest&&when(c.committed_at)&&Date.parse(h.frozen_at)<=Date.parse(c.committed_at),'CUSTODY_BINDING_MISMATCH');
  return {h,c};
 }
 function sealGrades(packet,custody,holdoutEnvelope,commitEnvelope,gradeEnvelope){
  const {c}=verifyCustody(packet,custody,holdoutEnvelope,commitEnvelope);
  const g=verified(gradeEnvelope,'grader','NIMB_R2_GRADE_ATTESTATION_V2');
  requireThat(g.packet_sha256===digest(packet)&&g.custody_attestation_sha256===digest(commitEnvelope)&&g.holdout_attestation_sha256===digest(holdoutEnvelope)&&when(g.graded_at)&&Date.parse(g.graded_at)>Date.parse(c.committed_at),'GRADE_BINDING_MISMATCH');
  requireThat(Array.isArray(g.grades)&&g.grades.length===packet.A.length+packet.B.length,'INCOMPLETE_GRADES');
  const expected=new Set(['A','B'].flatMap(a=>packet[a].map((_,i)=>a+':'+i)));
  for(const item of g.grades){
   requireThat(item&&expected.delete(item.id)&&[0,1,2].includes(item.novelty)&&[0,1,2].includes(item.usefulness)&&hex(item.evidence_sha256),'INVALID_GRADE');
  }
  requireThat(expected.size===0,'INCOMPLETE_GRADES');
  return Object.freeze({schema:'NIMB_R2_SIGNATURE_CHECKED_GRADES_V2',grade_attestation_sha256:digest(gradeEnvelope),status:'VERIFIED_SIGNATURES_AWAIT_REVEAL',native_admission:false});
 }
 function reveal(packet,custody,holdoutEnvelope,commitEnvelope,gradeEnvelope,{mapping,nonce}={}){
  const sealed=sealGrades(packet,custody,holdoutEnvelope,commitEnvelope,gradeEnvelope);
  requireThat(typeof nonce==='string'&&/^[a-f0-9]{64}$/.test(nonce)&&['A','B'].includes(mapping),'INVALID_REVEAL');
  const swap=parseInt(digest([packet.source_digest,nonce]).slice(0,2),16)%2===1;
  requireThat(mapping===(swap?'B':'A'),'MAPPING_MISMATCH');
  requireThat(digest([packet.source_digest,digest(packet),nonce,swap])===custody.mapping_commitment_sha256,'MAPPING_COMMITMENT_MISMATCH');
  const totals={A:{novelty:0,usefulness:0},B:{novelty:0,usefulness:0}};
  for(const g of gradeEnvelope.payload.grades){totals[g.id[0]].novelty+=g.novelty;totals[g.id[0]].usefulness+=g.usefulness;}
  return Object.freeze({schema:'NIMB_R2_REVEAL_V2',grade_attestation_sha256:sealed.grade_attestation_sha256,treatment:totals[mapping],control:totals[mapping==='A'?'B':'A'],status:'HOLD_EXTERNAL_TIMESTAMP_PROVENANCE_SURVIVE_MAAT_REPLICATION',scientific_pass:false,native_admission:false,survive:'HOLD',maat:'HOLD'});
 }
 return Object.freeze({freezeHoldout,sealGrades,reveal});
}
function configuredVerifier(){return createVerifier(roots.keys);}
module.exports={createVerifier,configuredVerifier,digest};
