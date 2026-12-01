'use strict';
const api=require('./samurai_experiential_intelligence.js');
function exam(api){
 const results=[];let baselineOps=0,indexOps=0,queries=0,matches=0;
 const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const check=(id,group,fn)=>{try{if(!fn())throw Error("assertion");results.push({id,group,pass:true})}catch(e){results.push({id,group,pass:false,error:String(e)})}};
 const atom=(subject,relation,object,context,epoch)=>({subject,relation,object,context,epoch});
 const fact=(id,atom,polarity,kind="synthetic")=>({id,atom,polarity,kind});
 const task=(id,facts,queries)=>({id,contract:api.VERSION,facts,queries});
 const a=atom("unit","has","permit","lab","t1"),b={...a,context:"office"};
 const training=task("training",[fact("a",a,true),fact("b",b,false)],[a,b]),lesson=api.extract(training);
 check("extract","extraction",()=>lesson.mismatches.length===2&&api.admitted(lesson));
 check("provenance","extraction",()=>eq(lesson.source_case,training));
 check("no-false-lesson","extraction",()=>!api.admitted(api.extract(task("clean",[fact("a",a,true)],[a]))));
 check("tamper","extraction",()=>!api.admitted({...lesson,mismatches:[]}));
 const domains=[["device","supports","protocol"],["plant","needs","water"],["archive","contains","record"],["service","allows","request"]];
 for(let i=0;i<60;i++){
  const [s,r,o]=domains[i%4],facts=[],qs=[];
  for(let j=0;j<64;j++){const q=atom(s+i+"_"+Math.floor(j/2),r,o,j%2?"siteB":"siteA","epoch1");facts.push(fact("f"+j,q,j%2===0));if(j%2===0)qs.push(q)}
  facts.push(fact("conflict",qs[0],false));const ext=atom(s+i+"_ext",r,o,"siteA","epoch1");facts.push(fact("ext",ext,true,"external"));qs.push(ext,{...qs[1],epoch:"epoch2"});
  const x=task("transfer"+i,facts,qs);
  check("transfer-"+i,"transfer",()=>{const ref=api.baseline(x),fast=api.run(x,lesson);baselineOps+=ref.operations;indexOps+=fast.operations;queries+=qs.length;matches+=ref.values.filter((v,j)=>v===fast.values[j]).length;return fast.strategy==="SCOPED_INDEX"&&eq(fast.values,ref.values)&&fast.operations<ref.operations&&fast.values[0]==="UNKNOWN"&&fast.values.at(-1)==="UNKNOWN"&&fast.values.at(-2)==="UNKNOWN"});
 }
 const big=task("audit",Array.from({length:12},(_,i)=>fact("f"+i,{...a,subject:"u"+i},true)),Array.from({length:8},(_,i)=>({...a,subject:"u"+i})));
 const fast=api.run(big,lesson);
 check("healthy-audit","anti_dogmatism",()=>api.audit(big,lesson,fast).status==="RETAIN_LOCAL_CANDIDATE");
 check("injected-fault","anti_dogmatism",()=>api.audit(big,lesson,{values:fast.values.map((v,i)=>i===0?"FALSE":v)}).status==="REVOKE_CANDIDATE");
 check("revoked-fallback","anti_dogmatism",()=>api.run(big,lesson,true).strategy==="EXACT_SCAN");
 check("absent-lesson","economy",()=>api.run(big).strategy==="EXACT_SCAN");
 check("small-task","economy",()=>api.run(task("small",[fact("f",a,true)],[a]),lesson).strategy==="EXACT_SCAN");
 check("new-contract","anti_dogmatism",()=>{try{api.run({...big,contract:"new_contract"},lesson);return false}catch{return true}});
 check("native-hold","boundary",()=>fast.native_admission==="HOLD");
 const groups={};for(const x of results){groups[x.group]??={total:0,passed:0};groups[x.group].total++;groups[x.group].passed+=Number(x.pass)}
 return {schema:"janus.samurai.r4.core_exam.v1",total:results.length,passed:results.filter(x=>x.pass).length,failed:results.filter(x=>!x.pass).length,groups,metrics:{tasks:60,queries,matching_queries:matches,baseline_operations:baselineOps,index_operations:indexOps,operation_reduction:1-indexOps/baselineOps,unit:"nominal fact comparisons versus index inserts and lookups",excluded:"validation, key construction, lesson extraction/revalidation, storage and runtime overhead"},lesson,results,independent:false,native:false,development_failure:"Initial prototype used dotted version identifier incompatible with identifier validator; corrected before successful run."};
}
const r=exam(api);console.log(JSON.stringify(r,null,2));if(r.failed)process.exitCode=1;
