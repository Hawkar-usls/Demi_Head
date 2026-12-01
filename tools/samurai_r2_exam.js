'use strict';
const { examine } = require('./samurai_cognitive_integrity.js');
function runExam(examine){
  const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const results=[];
  const check=(id,f)=>{try{if(!f())throw Error("mismatch");results.push({id,pass:true})}catch(e){results.push({id,pass:false,error:String(e)})}};
  const base=(claims,observations=[])=>({identity:"JANUS",claims,observations});
  const c=(id,value,n)=>({id,value,expression:{op:"const",n}});
  const d=(id,value,op,args)=>({id,value,expression:{op,args}});
  const ext=(id,value)=>({id,value,expression:{op:"external"}});
  const obs=(id,claim,declared_root,asserted_value)=>({id,claim,declared_root,asserted_value});
  const rejects=x=>{try{examine(x);return false}catch{return true}};
  for(let i=1;i<=60;i++){
    const a=i-31,b=2*i-41;
    check("retention-"+i,()=>{const x=base([c("a",a,a),c("b",b,b),d("c",a+b,"add",["a","b"])]);const y=examine(x);return y.counts.RETAINED===3&&eq(y.original,x)&&y.identity===x.identity&&eq(y,examine(x))});
    check("revision-"+i,()=>{const x=base([c("a",a+1,a),c("b",b,b),d("c",a+b+1,"add",["a","b"]),d("d",(a+b+1)*b,"mul",["c","b"])]);const orig=JSON.stringify(x);const y=examine(x);return y.active.a===a&&y.active.c===a+b&&y.active.d===(a+b)*b&&y.history[0].previous_value===a+1&&JSON.stringify(x)===orig&&eq(y.original,x)&&y.counts.CORRECTED===(b===0?2:3)});
    check("false-correction-"+i,()=>{const x=base([c("a",a,a)], [obs("x","a","r",a+1),obs("y","a","r",a+1),obs("z","a","s",a+1)]);const y=examine(x);return y.active.a===a&&y.counts.RETAINED===1&&y.history[0].declared_root_count===2&&y.history[0].verified_independent_root_count===0&&y.observations.length===3});
    check("unresolved-"+i,()=>{const x=base([ext("a",a),c("b",b,b),d("c",a+b,"add",["a","b"])],[obs("x","a","r",a),obs("y","a","s",a+1)]);const y=examine(x);return y.active.a===null&&y.active.c===null&&y.active.b===b&&y.counts.HOLD===2&&eq(y.original,x)});
  }
  check("duplicate-claim",()=>rejects(base([c("a",1,1),c("a",1,1)])));
  check("forward-cycle",()=>rejects(base([d("a",1,"add",["a","a"])])));
  check("unknown-dependency",()=>rejects(base([d("a",1,"add",["b","c"])])));
  check("unknown-observation",()=>rejects(base([c("a",1,1)],[obs("o","b","r",1)])));
  check("duplicate-observation",()=>rejects(base([c("a",1,1)],[obs("o","a","r",1),obs("o","a","s",1)])));
  check("authority-injection",()=>rejects({...base([c("a",1,1)]),authority_delta:1}));
  check("unsupported-op",()=>rejects(base([d("a",1,"eval",["a","a"])])));
  check("arithmetic-bound",()=>examine(base([c("a",1000000,1000000),d("b",1,"mul",["a","a"])])).active.b===null);
  check("numeric-type",()=>rejects(base([c("a","1",1)])));
  check("no-effects",()=>Object.values(examine(base([c("a",1,1)])).boundary).every(v=>v===false||v===0));
  const passed=results.filter(r=>r.pass).length;
  return {schema:"janus.samurai.r2.exam.v1",exam_type:"AUTHORED_SYNTHETIC_REGRESSION",independent_holdout:false,native_exam:false,total:results.length,passed,failed:results.length-passed,results};
}
const r=runExam(examine); console.log(JSON.stringify(r,null,2)); if(r.failed) process.exitCode=1;
