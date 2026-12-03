// Read-only bounded adapter, no archive execution, no persistent review claims.
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {compileRubicon,nextRubiconCycle}=require('./rubicon_builder_r1.cjs');
const manifest=require('../contracts/RENAISSANCE_RUBICON_SHADOW_R5.json');
function git(root,...args){return execFileSync('git',['-C',root,...args],{encoding:'utf8',timeout:10000,maxBuffer:1000000}).trim();}
function hashBlob(bytes){return crypto.createHash('sha1').update(Buffer.from('blob '+bytes.length+'\0')).update(bytes).digest('hex');}
function run(root){
 const plans=[];
 for(const s of manifest.sources){
  const dir=path.join(root,s.directory),file=path.join(dir,s.path);
  if(git(dir,'rev-parse','HEAD')!==s.commit)throw Error('SOURCE_COMMIT_MISMATCH');
  if(git(dir,'rev-parse','HEAD:'+s.path)!==s.blob)throw Error('SOURCE_TREE_BLOB_MISMATCH');
  if(!fs.lstatSync(file).isFile()||fs.statSync(file).size>1000000)throw Error('SOURCE_FILE_BOUND');
  const raw=fs.readFileSync(file);if(hashBlob(raw)!==s.blob)throw Error('SOURCE_BYTES_MISMATCH');
  const plan=compileRubicon(JSON.parse(raw.toString('utf8')),s);
  if(plan.status!=='COMPILED_PROPOSALS'||plan.native_admission!==false||plan.automatic_execution!==false||plan.authority_delta!==0)throw Error('PROPOSAL_GATE');
  plans.push(plan);
 }
 const queue=nextRubiconCycle({status:'COMPILED_PROPOSALS',candidates:plans.flatMap(p=>p.candidates)},[],3);
 return {schema:'janus.rubicon.shadow.receipt.v1',scope:'PINNED_REAL_REGISTRY_PROPOSALS_ONLY',source_checks:'COMMIT_TREE_AND_WORKTREE_BLOB_MATCH',runtime_head:git(__dirname,'rev-parse','HEAD'),event:process.env.GITHUB_EVENT_NAME||'LOCAL',run_id:process.env.GITHUB_RUN_ID||null,run_attempt:process.env.GITHUB_RUN_ATTEMPT||null,plans,queue,review_history:'NOT_IMPORTED',native_admission:false,automatic_execution:false,authority_delta:0};
}
if(require.main===module){const result=run(path.resolve(process.argv[2]||'.'));const out=JSON.stringify(result,null,2)+'\n';if(process.argv[3])fs.writeFileSync(process.argv[3],out,{flag:'wx'});console.log('RUBICON_SHADOW_RECEIPT',JSON.stringify({runtime_head:result.runtime_head,event:result.event,run_id:result.run_id,run_attempt:result.run_attempt,source_checks:result.source_checks,candidates:result.plans.reduce((n,p)=>n+p.candidates.length,0),queue:result.queue.queue.length,receipt_sha256:crypto.createHash('sha256').update(out).digest('hex'),authority_delta:0,native_admission:false}));}
module.exports={run,hashBlob};
