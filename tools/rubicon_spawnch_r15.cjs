// Typed SPAWNCH adapter to the existing RUBICON review queue.
// No executable input, no privilege change, no automatic integration approval.
const {nextRubiconCycle}=require("./rubicon_builder_r1.cjs");
const assert=require("node:assert/strict");
const TEMPLATES=["GC_AFTER_CONTRACTION","REUSE_RSS_HANDLE"];
function compileSpawnch(m){
  const hold=reason=>({status:"HOLD",reason,queue:[],authority_delta:0});
  if(!m||m.schema!=="janus.spawnch.optimization.request.r15"||
    !/^[a-f0-9]{64}$/.test(m.evidence_sha256||"")||
    !Number.isInteger(m.cycle)||m.cycle<1||m.cycle>2||
    !Array.isArray(m.tried)||new Set(m.tried).size!==m.tried.length||
    m.tried.some(t=>!TEMPLATES.includes(t))||
    !Number.isFinite(m.peak_rss_kib)||m.peak_rss_kib<=0||
    !Number.isInteger(m.rss_checks)||m.rss_checks<0||
    m.authority_delta!==0||m.production_admission!=="HOLD")return hold("INVALID_MEASUREMENT");
  const candidates=[];
  for(const template of TEMPLATES){
    if(m.tried.includes(template))continue;
    if(template==="GC_AFTER_CONTRACTION"&&m.peak_rss_kib<65536)continue;
    if(template==="REUSE_RSS_HANDLE"&&m.rss_checks===0)continue;
    candidates.push({key:m.evidence_sha256+":"+template,mechanism_id:"SPAWNCH."+template,
      organ:"SPAWNCH",template,state:"PROPOSAL_ONLY"});
  }
  if(!candidates.length)return hold("NO_SUPPORTED_OPTIMIZATION");
  const q=nextRubiconCycle({status:"COMPILED_PROPOSALS",candidates},[],1);
  return {...q,source_evidence_sha256:m.evidence_sha256,cycle:m.cycle,
    authority_delta:0,automatic_merge:false,execution_scope:"PREAPPROVED_ISOLATED_TEMPLATE_ONLY"};
}
if(require.main===module){
  let s="";process.stdin.on("data",c=>{s+=c;if(s.length>16384)process.exit(2)});
  process.stdin.on("end",()=>{try{console.log(JSON.stringify(compileSpawnch(JSON.parse(s))))}catch(e){process.exitCode=1}});
}
module.exports={compileSpawnch};
