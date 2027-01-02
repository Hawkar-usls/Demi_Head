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

 // Prospective graph holdout: retained real Git objects only; no labels.
 // Output is bounded reachability over the supplied observed DAG, not full-history knowledge.
 function graphInput(input){
  if(!input||input.schema!=='NIMB_R2_GRAPH_INPUT_V1'||!Array.isArray(input.nodes)||input.nodes.length!==96||!Array.isArray(input.edges)||input.edges.length>384)throw Error('INVALID_GRAPH');
  const nodes=input.nodes;
  if(new Set(nodes).size!==96||nodes.some(x=>!oid(x)))throw Error('INVALID_NODES');
  const index=new Map(nodes.map((x,i)=>[x,i])),adj=nodes.map(()=>[]),seen=new Set();
  for(const edge of input.edges){
   if(!Array.isArray(edge)||edge.length!==2||!index.has(edge[0])||!index.has(edge[1]))throw Error('INVALID_EDGE');
   const a=index.get(edge[0]),b=index.get(edge[1]),key=a+':'+b;
   if(a>=b||seen.has(key))throw Error('NON_TOPOLOGICAL_OR_DUPLICATE_EDGE');
   seen.add(key);adj[a].push(b);
  }
  for(const row of adj)row.sort((a,b)=>a-b);
  return {nodes,adj};
 }
 function graphAfterglow(input,budget=50000){
  const {nodes,adj}=graphInput(input);
  let operations=0;
  const tick=()=>{if(++operations>budget)throw Error('BUDGET_EXHAUSTED');};
  // Reverse-topological evidence inheritance: compute each ancestor mask once.
  const masks=nodes.map(()=>0n);
  for(let i=nodes.length-1;i>=0;i--)for(const p of adj[i]){tick();masks[i]|=(1n<<BigInt(p))|masks[p];}
  const answers=[];
  for(let i=0;i<nodes.length;i++)for(let j=0;j<nodes.length;j++)if(i!==j){tick();answers.push((masks[i]&(1n<<BigInt(j)))!==0n?1:0);}
  return {answers,operations};
 }
 module.exports.graphInput=graphInput;
 module.exports.graphAfterglow=graphAfterglow;
