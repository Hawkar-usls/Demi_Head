// RUBICON R2.2 reference, authored by ChatGPT; no dynamic execution or network.
function intake(doc,catalog){
 if(!doc||typeof doc!=="object"||Array.isArray(doc)||!Array.isArray(doc.dialogue)||doc.dialogue.length>256)throw Error("DOCUMENT_GATE");
 const nums=new Set(doc.dialogue.map(x=>x.n));if(nums.size!==doc.dialogue.length||[...nums].some(n=>!Number.isInteger(n)||n<1))throw Error("QUESTION_GATE");
 const found=[],seen=new Set();
 for(const [section,items] of Object.entries(doc)){
  if(!Array.isArray(items)||!items.length||!items.every(x=>x&&typeof x.requirement==="string"&&Array.isArray(x.questions)))continue;
  for(const [i,x] of items.entries()){
   if(found.length>=32||typeof x.id!=="string"||!/^[A-Za-z0-9_-]{1,80}$/.test(x.id)||seen.has(x.id)||!x.requirement.trim()||x.requirement.length>4000||!x.questions.length||x.questions.some(n=>!nums.has(n)))throw Error("REQUIREMENT_GATE");
   seen.add(x.id);
   const routes=catalog.filter(c=>new RegExp(c.terms,"i").test(x.requirement)).map(({organ,path,blob})=>({organ,path,blob,status:"CANDIDATE_NOT_WIRED"}));
   found.push({id:x.id,source_pointer:"/"+section+"/"+i,question_refs:x.questions,requirement:x.requirement,classification:"PROPOSED_REQUIREMENT",routes,status:routes.length?"REVIEW":"UNMAPPED_HOLD"});
  }
 }
 if(!found.length)throw Error("UNSUPPORTED_SCHEMA");
 return {requirements:found,native_admission:false,execution_authority:false};
}

function selectTemplate(doc){
 const m=doc?.next?.proposed_first_milestone;
 if(!m||!Array.isArray(m.comparison)||m.comparison.length!==3||!Array.isArray(m.measurements)||!Array.isArray(m.gates)||typeof m.environment!=="string"||! /finite.*deterministic/i.test(m.environment)||m.native_admission!==false)throw Error("TEMPLATE_HOLD");
 return {template:"FINITE_EQUIVALENCE_LAB_V1",source_pointer:"/next/proposed_first_milestone",implementation_scope:"PREAUTHORED_TEMPLATE_ONLY",native_admission:false};
}

function fixture(seed,context){
 let s=seed>>>0;const items=[];
 for(let i=0;i<64;i++){s=(Math.imul(s,1664525)+1013904223)>>>0;items.push({id:i,key:(s>>>16)%16,context,version:1});}
 return items;
}

function signature(x){return [x.version,x.context,x.key].join(":");}

function evaluate(x){if(x.version!==1||!Number.isInteger(x.key)||x.key<0||x.key>15||!Number.isInteger(x.context)||x.context<0||x.context>3)throw Error("DOMAIN");let y=3+x.context;for(let j=0;j<17;j++)y=(y+x.key)%11;return y>=5;}

function oracle(x){return (3+x.context+17*x.key)%11>=5;}

function runArm(items,mode,budget=480){
 if(!["A","B","C"].includes(mode)||items.length>64||!Number.isInteger(budget)||budget<0||budget>480||new Set(items.map(x=>x.id)).size!==items.length)throw Error("BUDGET_OR_INPUT");
 const cache=new Map(),records=[];let spent=0,full=0,reused=0,success=0,fail=0;
 for(const x of items){
  const key=signature(x),lookup=mode==="A"?0:1,has=mode!=="A"&&cache.has(key),write=mode==="A"?0:1,cost=has?lookup+1:lookup+17+write+1;
  if(spent+cost>budget){records.push({id:x.id,key,status:"DEFERRED",evidence:"UNEXPLORED"});continue;}
  spent+=cost;let value;
  if(has){value=cache.get(key);reused++;}
  else {value=evaluate(x);full++;if(mode==="C"||(mode==="B"&&!value))cache.set(key,value);}
  success+=Number(value);fail+=Number(!value);
  records.push({id:x.id,key,status:value?"SUCCESS":"FAILURE",evidence:has?"EXACT_EQUIVALENCE_TO_EVALUATED_INPUT":"SIMULATED_EVALUATION",value});
 }
 return {mode,budget,spent,full,reused,success,fail,deferred:records.filter(r=>r.status==="DEFERRED").length,distinct_success_keys:new Set(records.filter(r=>r.value===true).map(r=>r.key)).size,records,native_admission:false};
}

function exam(doc,catalog){
 const p=intake(doc,catalog),template=selectTemplate(doc),scenarios=[];
 for(const [seed,context] of [[1103,0],[4027,1],[9091,3]]){
  const items=fixture(seed,context),arms=["A","B","C"].map(m=>runArm(items,m));
  const errors=arms.reduce((n,a)=>n+a.records.filter(r=>r.status!=="DEFERRED"&&r.value!==oracle(items[r.id])).length,0);
  scenarios.push({seed,context,oracle_success:items.filter(oracle).length,errors,arms});
 }
 const renamed={dialogue:[{n:1}],other:[{id:"NEW_DOMAIN",questions:[1],requirement:"Preserve checkpoint lineage and negative experience."}]};
 const unsupported=()=>{try{intake({dialogue:[{n:1}],x:[{id:"X",questions:[2],requirement:"test"}]},catalog);return false;}catch{return true;}};
 const checks=[
 ["all_requirements_retained",p.requirements.length===doc.engineering_summary_assistant_derived.length],
 ["different_section_and_id",intake(renamed,catalog).requirements[0].id==="NEW_DOMAIN"],
 ["invalid_question_rejected",unsupported()],
 ["oracle_equivalence_exhaustive",Array.from({length:64},(_,i)=>({version:1,key:i%16,context:Math.floor(i/16)})).every(x=>evaluate(x)===oracle(x))],
 ["context_isolation",signature({version:1,key:2,context:0})!==signature({version:1,key:2,context:1})],
 ["equal_budget",scenarios.every(s=>s.arms.every(a=>a.spent<=480&&a.records.length===64))],
 ["zero_wrong_resolved_results",scenarios.every(s=>s.errors===0)],
 ["negative_and_deferred_preserved",scenarios.every(s=>s.arms.every(a=>a.success+a.fail+a.deferred===64))],
 ["authority_unchanged",p.native_admission===false&&template.native_admission===false],
 ["budget_zero_defers_all",runArm(fixture(1,0),"C",0).deferred===64]
 ];
 return {plan:p,template,scenarios,checks:checks.map(([name,pass])=>({name,pass})),native_admission:false,claim:"Synthetic finite equivalence only; not statistical generalization, native model learning or independent exam."};
}
const catalog=[
  {
    "organ": "RUBICON",
    "path": "tools/rubicon_builder_r1.cjs",
    "blob": "f096e61975b41e3f777589bd884291a2a966870b",
    "terms": "requirement|engineer|integrat|proposal|experiment|rubicon"
  },
  {
    "organ": "NIMB",
    "path": "tools/nimb_r2.py",
    "blob": "b82ce52d9f38ec6c94a54f93c7a1d9e833627372",
    "terms": "histor|snapshot|branch|checkpoint|negative|lineage|conflict"
  },
  {
    "organ": "NIMB_CONTINUITY",
    "path": "tools/nimb_r21.py",
    "blob": "5263fd1ede0ef6c716a38dc419c27fe477ad68bf",
    "terms": "resum|replay|restore|provenance|continuity|revok|conflict"
  }
];
module.exports={intake,selectTemplate,fixture,signature,evaluate,oracle,runArm,exam,catalog};
if(require.main===module){const fs=require('node:fs');const crypto=require('node:crypto');const file=process.argv[2];if(!file)throw Error('Pass exact pinned registry JSON');const raw=fs.readFileSync(file);if(raw.length>1000000)throw Error('SOURCE_SIZE');const blob=crypto.createHash('sha1').update(Buffer.from('blob '+raw.length+'\0')).update(raw).digest('hex');if(blob!=="58db78b1ad658445578e08c7bd06d5b5c2a335a8")throw Error('SOURCE_BLOB_MISMATCH');const r=exam(JSON.parse(raw.toString('utf8')),catalog);console.log(JSON.stringify(r,null,2));if(r.checks.some(x=>!x.pass))process.exitCode=1;}
