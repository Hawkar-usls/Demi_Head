'use strict';
const {adaptive}=require('./samurai_adaptive_wisdom.js');
function exam(adaptive){
  const results=[];
  const check=(id,group,f)=>{try{if(!f())throw Error("assertion");results.push({id,group,pass:true})}catch(e){results.push({id,group,pass:false,error:String(e)})}};
  const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const atom=(subject,context="lab",epoch="t1")=>({subject,relation:"has",object:"permit",context,epoch});
  const f=(id,a,polarity,kind="synthetic")=>({id,atom:a,polarity,kind});
  const c=(id,a)=>({id,expr:{op:"atom",atom:a}});
  const ref=id=>({op:"ref",id});
  const neg=id=>({op:"not",arg:ref(id)});
  const add=(id,fact)=>({id,op:"add",fact});
  const retract=(id,fact_id)=>({id,op:"retract",fact_id});
  const base=(facts,claims,updates=[])=>({identity:"JANUS",facts,claims,updates});
  const h=(r,id)=>r.history.find(x=>x.id===id);
  const rejects=x=>{try{adaptive(x);return false}catch{return true}};
  for(let i=1;i<=20;i++){
    const a=atom("unit"+i),b=atom("unit"+i,"other"),future=atom("unit"+i,"lab","t2"),other=atom("alt"+i);
    check("revision-"+i,"revision",()=>{const x=base([f("old",a,true),f("other",other,true)],[c("a",a),{id:"n",expr:neg("a")},c("b",other),{id:"d",expr:{op:"and",args:[ref("n"),ref("b")]}}],[retract("e1","old"),add("e2",f("new",a,false))]);const r=adaptive(x);return h(r,"a").after==="FALSE"&&h(r,"n").after==="TRUE"&&h(r,"d").after==="TRUE"&&h(r,"b").after==="TRUE"&&r.identity===x.identity&&eq(r.original,x)&&eq(r.event_history[0].previous,x.facts[0])&&r.prediction.missed.length===0&&r.prediction.predicted.length===3&&r.lesson_candidates.length===3});
    check("scope-"+i,"scope",()=>{const r=adaptive(base([f("x",a,true),f("y",b,false)],[c("a",a),c("b",b),c("future",future),{id:"negfuture",expr:neg("future")}],[add("e",f("z",future,true))]));return h(r,"a").after==="TRUE"&&h(r,"b").after==="FALSE"&&h(r,"future").before==="UNKNOWN"&&h(r,"negfuture").before==="UNKNOWN"&&h(r,"negfuture").after==="FALSE"&&eq(r.prediction.predicted,["future","negfuture"])});
    check("conflict-"+i,"humility",()=>{const r=adaptive(base([f("x",a,true)],[c("a",a),{id:"n",expr:neg("a")}],[add("e",f("y",a,false))]));return h(r,"a").after==="UNKNOWN"&&h(r,"n").after==="UNKNOWN"&&r.active_facts.length===2&&r.lesson_candidates.every(x=>x.admission==="HOLD")});
    check("external-"+i,"evidence_boundary",()=>{const r=adaptive(base([f("x",a,true,"external")],[c("a",a),{id:"n",expr:neg("a")}],[add("e",f("y",a,false,"external"))]));return r.history.every(x=>x.after==="UNKNOWN")&&r.prediction.predicted.length===0&&r.active_facts.length===2});
    check("impact-"+i,"transfer_and_impact",()=>{const x=base([f("x",a,false),f("y",other,true)],[c("a",a),c("b",other),{id:"or",expr:{op:"or",args:[ref("a"),ref("b")]}}],[retract("e1","x"),add("e2",f("new",a,true))]);const r=adaptive(x);return eq(r.prediction.actual,["a"])&&eq(r.prediction.predicted,["a","or"])&&eq(r.prediction.overpredicted,["or"])&&eq(r,adaptive(x))&&Object.values(r.boundary).every(v=>v===false||v===0)});
  }
  const a=atom("a"),x=f("x",a,true),q=c("a",a);
  check("duplicate-fact","structure",()=>rejects(base([x,x],[q])));
  check("duplicate-claim","structure",()=>rejects(base([x],[q,q])));
  check("duplicate-event","structure",()=>rejects(base([x],[q],[retract("e","x"),add("e",f("new",a,true))])));
  check("reused-fact","structure",()=>rejects(base([x],[q],[retract("e1","x"),add("e2",x)])));
  check("missing-scope","structure",()=>rejects(base([x],[c("a",{subject:"a"})])));
  check("forward-reference","structure",()=>rejects(base([x],[{id:"a",expr:ref("b")},{id:"b",expr:ref("a")}])));
  check("unknown-retract","structure",()=>rejects(base([x],[q],[retract("e","missing")])));
  check("injected-authority","structure",()=>rejects({...base([x],[q]),authority_delta:1}));
  check("invalid-polarity","structure",()=>rejects(base([f("x",a,"true")],[q])));
  check("unsupported-operator","structure",()=>rejects(base([x],[{id:"a",expr:{op:"eval"}}])));
  const groups={};for(const x of results){groups[x.group]??={total:0,passed:0};groups[x.group].total++;groups[x.group].passed+=Number(x.pass)}
  return {schema:"janus.samurai.r3.exam.v1",total:results.length,passed:results.filter(x=>x.pass).length,failed:results.filter(x=>!x.pass).length,groups,kind:"AUTHORED_SYNTHETIC_REGRESSION",independent:false,native:false,results};
}
const r=exam(adaptive);console.log(JSON.stringify(r,null,2));if(r.failed)process.exitCode=1;
