'use strict';
// Independent read-only paired experiment on two pinned real Meta Registry source receipts.
// No scientific scoring shortcut: question counts are not verified novelty or usefulness.
const fs=require('node:fs');
const crypto=require('node:crypto');
const assert=require('node:assert/strict');
const {charge,isolate,afterglow}=require('../tools/nimb_code_luminescence_r2.cjs');
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const files=process.argv.slice(2);
assert.equal(files.length,2,'TWO_PINNED_SOURCES_REQUIRED');
const expected=[
 {blob:'5d768dcdb0b9a953d4dd3a237952a9958605fb16',id:'JANUS-SIT0-HAWKING-REAL-DERIVED-RADIO-PROVENANCE-2026-11-22'},
 {blob:'5d66ca59c19bf66849959de821192c86568256e5',id:'JANUS-SIT2-REAL-GBT-WEAK-INJECTION-2026-11-22'}
];
const {execFileSync}=require('node:child_process');
const inputs=files.map((f,i)=>{
 const blob=execFileSync('git',['hash-object',f],{encoding:'utf8'}).trim();
 assert.equal(blob,expected[i].blob,'SOURCE_BLOB_MISMATCH');
 const bytes=fs.readFileSync(f);
 const doc=JSON.parse(bytes);
 assert.equal(doc.id,expected[i].id,'SOURCE_ID_MISMATCH');
 return {id:doc.id,statement:doc.status,source_sha256:sha(bytes)};
});
const treatment=afterglow(isolate(charge(inputs)));
const controlInputs=inputs.map((r,i)=>({...r,id:'CONTROL_'+i,statement:'SOURCE_WITHHELD'}));
const control=afterglow(isolate(charge(controlInputs)));
assert.equal(treatment.candidates.length,0);
assert.equal(control.candidates.length,0);
assert.equal(treatment.native_admission,false);
assert.equal(control.native_admission,false);
const receipt={
 schema:'NIMB_CODE_LUMINESCENCE_R2_REAL_CORPUS_PAIRED_RECEIPT',
 source_git_blobs:expected.map(x=>x.blob),
 source_sha256:inputs.map(x=>x.source_sha256),
 isolation:'SNAPSHOT_NO_EXTERNAL_INPUT_AFTER_CHARGE',
 treatment_candidate_count:treatment.candidates.length,
 control_candidate_count:control.candidates.length,
 comparison:'ABSTAIN_UNTYPED_STATUS_ONLY',
 control_limit:'LEGACY_CORPUS_STATUS_ONLY_NEGATIVE_REGRESSION_NOT_A_SEMANTIC_EXAM',
 independent_novelty:'NOT_ESTABLISHED',
 independent_usefulness:'NOT_ESTABLISHED',
 survive:'HOLD',maat:'HOLD',native_admission:false,
 status:'HOLD_NO_VERIFIED_NEW_KNOWLEDGE'
};
console.log(JSON.stringify(receipt,null,2));
