// R2.5 synthetic dialogue memory and categorical predictive reference; authored by ChatGPT.
function append(log,e){
 if(!Array.isArray(log)||log.length>=512||!e||typeof e.id!=="string"||!/^t[0-9]{1,4}$/.test(e.id)||log.some(x=>x.id===e.id)||!["JANUS","RUBICON","EXAMINER"].includes(e.speaker)||!["PROPOSAL","QUESTION","ANSWER","RESULT","DECLINE"].includes(e.kind)||typeof e.text!=="string"||!e.text.trim()||e.text.length>2048||e.classification!=="SIMULATION")throw Error("EVENT_GATE");
 if(e.kind==="PROPOSAL"&&e.speaker!=="JANUS"||e.kind==="RESULT"&&e.speaker!=="EXAMINER")throw Error("ORIGIN_GATE");
 const p=log.find(x=>x.id===e.parent);
 if(e.parent===null?log.length!==0||e.kind!=="PROPOSAL":!p||p.kind==="DECLINE"||p.kind==="RESULT")throw Error("PARENT_GATE");
 if(p&&p.speaker===e.speaker&&e.kind!=="DECLINE")throw Error("TURN_GATE");
 return [...log,{id:e.id,parent:e.parent,speaker:e.speaker,kind:e.kind,text:e.text,classification:"SIMULATION",native_admission:false,execution_authority:false}];
}

function replay(log,tip){
 let x=log.find(e=>e.id===tip),out=[];if(!x)throw Error("TIP_GATE");
 while(x){if(out.length>=512||out.some(e=>e.id===x.id))throw Error("CYCLE");out.unshift(x);if(x.parent===null)break;const p=log.find(e=>e.id===x.parent);if(!p)throw Error("MISSING_PARENT");x=p;}
 return out;
}

function restore(log){let out=[];for(const e of log){out=append(out,e);if(JSON.stringify(out.at(-1))!==JSON.stringify(e))throw Error("RECEIPT_MISMATCH");}return out;}

function rng(seed){let s=seed>>>0;return ()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};}

function corpus(seed,n,regime){
 const r=rng(seed),rows=[];
 for(let i=0;i<n;i++){
 const speaker=i%2?"RUBICON":"JANUS",context=Math.floor(r()*3),u=r(),v=r();
 const expected=(context+(speaker==="RUBICON"?1:0))%3;
 const y=regime==="null"?Math.floor(v*3):u<0.8?(expected+(regime==="shifted"?1:0))%3:Math.floor(v*3);
 rows.push({speaker,context,label:y});
 }return rows;
}

function learn(rows){const global={},local={};for(const x of rows){const k=x.speaker+":"+x.context;global[x.speaker]??=[1,1,1];local[k]??=[1,1,1];global[x.speaker][x.label]++;local[k][x.label]++;}return {global,local};}

function predict(model,x,mode){const counts=(mode==="conditional"?model.local[x.speaker+":"+x.context]:null)||model.global[x.speaker]||[1,1,1];const total=counts.reduce((a,b)=>a+b,0);return counts.map(n=>n/total);}

function measure(model,rows,mode){const predictions=rows.map(({speaker,context})=>predict(model,{speaker,context},mode));let brier=0,correct=0;const by={JANUS:{n:0,correct:0},RUBICON:{n:0,correct:0}};for(let i=0;i<rows.length;i++){const p=predictions[i],x=rows[i],hit=Number(p.indexOf(Math.max(...p))===x.label);correct+=hit;by[x.speaker].n++;by[x.speaker].correct+=hit;brier+=p.reduce((s,v,j)=>s+(v-Number(j===x.label))**2,0);}return {n:rows.length,correct,brier:brier/rows.length,by};}

function exam(){
 const tests=[],ck=(name,pass)=>{tests.push({name,pass:!!pass});if(!pass)throw Error(name);};let log=[];
 const add=(id,parent,speaker,kind,text)=>{log=append(log,{id,parent,speaker,kind,text,classification:"SIMULATION"});};
 add("t1",null,"JANUS","PROPOSAL","Compare bounded search");add("t2","t1","RUBICON","QUESTION","Which resource?");add("t3","t2","JANUS","ANSWER","CPU");add("t4","t2","JANUS","ANSWER","Memory");add("t5","t3","EXAMINER","RESULT","Synthetic failure");add("t6","t4","RUBICON","QUESTION","Which limit?");add("t7","t6","JANUS","DECLINE","Stop this branch");
 ck("branch_history",replay(log,"t5").map(e=>e.id).join(",")==="t1,t2,t3,t5");
 ck("sibling_history",replay(log,"t7").map(e=>e.id).join(",")==="t1,t2,t4,t6,t7");
 ck("negative_retained",log.find(e=>e.id==="t5").text==="Synthetic failure");
 ck("restore_exact",JSON.stringify(restore(JSON.parse(JSON.stringify(log))))===JSON.stringify(log));
 const reject=e=>{try{append(log,e);return false}catch{return true}};
 const e={id:"t8",parent:"t7",speaker:"RUBICON",kind:"QUESTION",text:"Continue",classification:"SIMULATION"};
 ck("decline_terminal",reject(e));ck("missing_parent",reject({...e,parent:"t99"}));ck("wrong_origin",reject({...e,parent:"t4",kind:"PROPOSAL"}));ck("duplicate_id",reject({...e,id:"t4",parent:"t3"}));ck("native_claim_rejected",reject({...e,parent:"t3",classification:"NATIVE"}));ck("all_no_authority",log.every(x=>!x.native_admission&&!x.execution_authority));
 const train=corpus(2501,384,"matched"),model=learn(train),regimes={};
 for(const [name,seed] of [["matched",2502],["shifted",2503],["null",2504]]){const rows=corpus(seed,192,name);regimes[name]={baseline:measure(model,rows,"global"),conditional:measure(model,rows,"conditional")};}
 ck("same_sample_count",Object.values(regimes).every(x=>x.baseline.n===192&&x.conditional.n===192));
 ck("matched_gain",regimes.matched.conditional.brier<regimes.matched.baseline.brier);
 ck("shift_failure_retained",regimes.shifted.conditional.brier>regimes.shifted.baseline.brier);
 ck("probability_normalized",Math.abs(predict(model,{speaker:"JANUS",context:0},"conditional").reduce((a,b)=>a+b,0)-1)<1e-12);
 return {tests,log,model,regimes,train_n:384,holdout_per_regime:192,native_admission:false};
}
module.exports={append,replay,restore,learn,predict,measure,exam};
if(require.main===module)console.log(JSON.stringify(exam(),null,2));
