const {nextRubiconCycle}=require("./rubicon_builder_r1.cjs");
function compileStorage(m){
 const hold={status:"HOLD",queue:[],authority_delta:0};
 if(!m||m.schema!=="janus.spawnch.storage.request.r16"||!/^[a-f0-9]{64}$/.test(m.evidence_sha256||"")||!Number.isSafeInteger(m.raw_bytes)||m.raw_bytes<=0||m.authority_delta!==0)return hold;
 const c={key:m.evidence_sha256+":LOSSLESS_ZLIB_CHECKPOINT",mechanism_id:"SPAWNCH.LOSSLESS_ZLIB_CHECKPOINT",organ:"MEMORY",template:"LOSSLESS_ZLIB_CHECKPOINT",state:"PROPOSAL_ONLY"};
 return {...nextRubiconCycle({status:"COMPILED_PROPOSALS",candidates:[c]},[],1),source_evidence_sha256:m.evidence_sha256,authority_delta:0,automatic_merge:false};
}
if(require.main===module){let s="";process.stdin.on("data",c=>{s+=c;if(s.length>16384)process.exit(2)});process.stdin.on("end",()=>console.log(JSON.stringify(compileStorage(JSON.parse(s)))))}
module.exports={compileStorage};
