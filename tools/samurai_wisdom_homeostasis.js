'use strict';
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),crypto=require('node:crypto');
const api=require('./samurai_experiential_intelligence.js'),store=require('./samurai_wisdom_journal.js');
const POLICY='samurai_r5_pilot_v1',MAX_AGE=10;
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function task(id,n,q){
 const atom=(i,c='siteA',e='epoch1')=>({subject:'u'+i,relation:'supports',object:'protocol',context:c,epoch:e});
 const facts=Array.from({length:n},(_,i)=>({id:'f'+i,atom:atom(Math.floor(i/2),i%2?'siteB':'siteA'),polarity:i%2===0,kind:i%11===0?'external':'synthetic'}));
 return {id,contract:api.VERSION,facts,queries:Array.from({length:q},(_,i)=>atom(i%Math.max(1,Math.floor(n/2)),i%3?'siteA':'siteB',i%7?'epoch1':'epoch2'))};
}
function seedLesson(){
 const a={subject:'u',relation:'has',object:'permit',context:'a',epoch:'t1'},b={...a,context:'b'};
 return api.extract({id:'training',contract:api.VERSION,facts:[{id:'a',atom:a,polarity:true,kind:'synthetic'},{id:'b',atom:b,polarity:false,kind:'synthetic'}],queries:[a,b]});
}
const sizes={small:[8,2],medium:[64,16],large:[384,128]};
function bucket(t){const n=t.facts.length*t.queries.length;return n<128?'small':n<8192?'medium':'large'}
function cpu(fn){const start=process.cpuUsage(),s=process.hrtime.bigint();const value=fn(),c=process.cpuUsage(start);return {value,cpu_us:c.user+c.system,wall_ms:Number(process.hrtime.bigint()-s)/1e6}}
function recall(dir,head,lessonHead,age,contract){
 if(!Number.isSafeInteger(age)||age<0||age>MAX_AGE||contract!==api.VERSION)return {lesson:null,reason:'STALE_OR_INCOMPATIBLE'};
 try{const state=store.load(dir,head);if(state.revoked.has(lessonHead)||!state.lessons.has(lessonHead))return {lesson:null,reason:'REVOKED_OR_MISSING'};return {lesson:state.lessons.get(lessonHead),reason:'VERIFIED_LOCAL_CHAIN'}}catch{return {lesson:null,reason:'CHAIN_HOLD'}}
}
function choose(t,policy,dir,head,lessonHead,age){
 if(!policy||policy.version!==POLICY||policy.contract!==api.VERSION||policy.routes?.[bucket(t)]!=='RECALL')return {result:api.baseline(t),reason:'SCAN_POLICY'};
 const r=recall(dir,head,lessonHead,age,t.contract);
 return {result:r.lesson?api.run(t,r.lesson):api.baseline(t),reason:r.reason};
}
function disk(t,dir,head,age){const r=recall(dir,head,head,age,t.contract);return r.lesson?api.run(t,r.lesson):api.baseline(t)}
function calibrate(dir,head){
 const routes={},samples={};
 for(const [b,[n,q]] of Object.entries(sizes)){
  const batch=Array.from({length:16},(_,i)=>task('pilot_'+b+i,n,q));
  const a=[],d=[];
  for(let round=0;round<3;round++){
   const scan=()=>cpu(()=>batch.map(t=>api.baseline(t).values)).cpu_us;
   const rec=()=>cpu(()=>batch.map(t=>disk(t,dir,head,0).values)).cpu_us;
   if(round%2){d.push(rec());a.push(scan())}else{a.push(scan());d.push(rec())}
  }
  const median=x=>x.slice().sort((a,b)=>a-b)[1];
  samples[b]={scan_cpu_us:a,recall_cpu_us:d};routes[b]=median(d)<0.85*median(a)?'RECALL':'SCAN';
 }
 return {version:POLICY,contract:api.VERSION,routes,samples};
}
function worker(mode){
 const start=process.hrtime.bigint();const dir=fs.mkdtempSync(path.join(os.tmpdir(),'samurai-r5-'));
 let setup=null,head=null,lesson=null,policy=null,pilot=null;
 try{
  if(mode!=='scan')setup=cpu(()=>{lesson=seedLesson();if(mode!=='ram')head=store.append(dir,store.ROOT,'LESSON',lesson)});
  if(mode==='adaptive'){pilot=cpu(()=>calibrate(dir,head));policy=pilot.value}
  const batch=cpu(()=>{const output=[],reasons={};for(let i=0;i<120;i++){
   const b=Object.keys(sizes)[i%3],t=task('eval_'+i,...sizes[b]);let result,reason=mode;
   if(mode==='scan')result=api.baseline(t);
   else if(mode==='ram')result=api.run(t,lesson);
   else if(mode==='disk')result=disk(t,dir,head,0);
   else {const r=choose(t,policy,dir,head,head,0);result=r.result;reason=r.reason}
   output.push(result.values);reasons[reason]=(reasons[reason]||0)+1;
  }return {digest:digest(output),queries:output.reduce((s,x)=>s+x.length,0),reasons}});
  fs.rmSync(dir,{recursive:true,force:true});
  const c=process.cpuUsage(),rss=process.resourceUsage().maxRSS;
  return {mode,node:process.version,platform:process.platform,setup_cpu_us:setup?.cpu_us||0,pilot_cpu_us:pilot?.cpu_us||0,batch_cpu_us:batch.cpu_us,batch_wall_ms:batch.wall_ms,lifecycle_cpu_us:c.user+c.system,measured_lifecycle_wall_ms:Number(process.hrtime.bigint()-start)/1e6,max_rss_kib:rss,policy,...batch.value};
 }finally{fs.rmSync(dir,{recursive:true,force:true})}
}
function checks(){
 const assert=require('node:assert/strict'),dir=fs.mkdtempSync(path.join(os.tmpdir(),'samurai-r5-check-'));let count=0;
 const check=(fn)=>{fn();count++};
 try{
  const l=seedLesson(),h=store.append(dir,store.ROOT,'LESSON',l),t=task('check',384,128),p={version:POLICY,contract:api.VERSION,routes:{large:'RECALL'}};
  check(()=>assert(api.admitted(l)));
  check(()=>assert.equal(recall(dir,h,h,0,api.VERSION).reason,'VERIFIED_LOCAL_CHAIN'));
  check(()=>assert.equal(recall(dir,h,h,MAX_AGE,api.VERSION).reason,'VERIFIED_LOCAL_CHAIN'));
  for(const age of [11,-1,NaN,1.5])check(()=>assert.equal(recall(dir,h,h,age,api.VERSION).reason,'STALE_OR_INCOMPATIBLE'));
  check(()=>assert.equal(recall(dir,h,h,0,'changed').reason,'STALE_OR_INCOMPATIBLE'));
  check(()=>assert.equal(recall(dir,'1'.repeat(64),h,0,api.VERSION).reason,'CHAIN_HOLD'));
  check(()=>assert.deepEqual(choose(t,p,dir,h,h,0).result.values,api.baseline(t).values));
  check(()=>assert.equal(choose(t,p,dir,h,h,11).reason,'STALE_OR_INCOMPATIBLE'));
  check(()=>assert.equal(choose(t,{...p,version:'wrong'},dir,h,h,0).reason,'SCAN_POLICY'));
  check(()=>assert.equal(choose(task('small',8,2),p,dir,h,h,0).reason,'SCAN_POLICY'));
  const audit=api.audit(l.source_case,l,{values:['FALSE','FALSE']}),h2=store.append(dir,h,'REVOCATION',{lesson_head:h,audit});
  check(()=>assert.equal(recall(dir,h2,h,0,api.VERSION).reason,'REVOKED_OR_MISSING'));
  check(()=>assert.deepEqual(choose(t,p,dir,h2,h,0).result.values,api.baseline(t).values));
  check(()=>assert.deepEqual(store.load(dir,h2).lessons.get(h),l));
  fs.appendFileSync(path.join(dir,h+'.json'),' ');
  check(()=>assert.equal(recall(dir,h2,h,0,api.VERSION).reason,'CHAIN_HOLD'));
  return {passed:count,failed:0,causal_lesson_graph:{nodes:['scope_blind_lookup','reproduced_mismatch','scoped_rule','pilot_measurement','recall_policy','counterexample','revocation','scan_fallback'],edges:[['scope_blind_lookup','reproduced_mismatch'],['reproduced_mismatch','scoped_rule'],['scoped_rule','pilot_measurement'],['pilot_measurement','recall_policy'],['counterexample','revocation'],['revocation','scan_fallback']],class:'DESIGNED_SYNTHETIC_CAUSAL_GRAPH_NOT_EMPIRICAL_INFERENCE'},native_admission:'HOLD'};
 }finally{fs.rmSync(dir,{recursive:true,force:true})}
}
if(require.main===module){const m=process.argv[2];console.log(JSON.stringify(m==='checks'?checks():worker(m),null,2))}
module.exports={checks,worker,choose,recall};
