// RUBICON voice intake reference; never connect caller-controlled verified flag to production.
const pin={"repository":"Hawkar-usls/-Terminal-for-Janus","workflow":".github/workflows/janus-voice-native.yml","workflow_blob":"bfeb6b94a5cd054d5aaff35ab957c413317db46b","source_commit":"cbca8c18fd7df6959c3b3ea792fe2d0ba1549dfd","checkpoint_sha256":"06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"};
const targets=["LUCK_R1","NIMB_JOURNAL","TACHYON_REVOCATION","I0_METROLOGY","SNAP_REVIEW"];
function classify(text,targets){
 if(typeof text!=="string"||!text.length||text.length>512)return {status:"HOLD_TEXT",proposal:null};
 if(text==="DECLINE")return {status:"DECLINED",proposal:null};
 const m=/^PROPOSE ([A-Z][A-Z0-9_]{0,63})$/.exec(text);
 if(!m||m[0]!==text)return {status:"DIALOGUE_ONLY",proposal:null};
 if(!targets.includes(m[1]))return {status:"HOLD_UNKNOWN_TARGET",proposal:null};
 return {status:"REVIEW_ONLY",proposal:{target:m[1],native_admission:false,execution_authority:false}};
}
function gate(r,verified,targets){
 const hold=reason=>({status:reason,proposal:null,automatic_execution:false,authority_delta:0});
 if(verified!==true)return hold("HOLD_UNVERIFIED_RECEIPT");
 if(!r||r.schema!=="janus.voice.native.v1"||r.source_commit!==pin.source_commit||r.checkpoint_sha256!==pin.checkpoint_sha256||r.external_llm!==false||r.training!==false||r.authority_delta!==0||!Array.isArray(r.results)||r.results.length!==1)return hold("HOLD_LINEAGE");
 const x=r.results[0];if(x.status!=="NATIVE_RAW_OUTPUT"||typeof x.raw_text!=="string")return hold("HOLD_NATIVE_OUTPUT");
 return {...classify(x.raw_text,targets),request_id:r.request_id,run_id:r.run_id,receipt_sha256:r.receipt_sha256,automatic_execution:false,authority_delta:0};
}
module.exports={classify,gate,targets};
