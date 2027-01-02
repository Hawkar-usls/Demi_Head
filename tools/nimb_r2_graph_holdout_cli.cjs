'use strict';
// Candidate-only batch runner. No grader/label access, no network or training.
const fs=require('node:fs'),crypto=require('node:crypto');
const {graphAfterglow}=require('./nimb_code_luminescence_r2.cjs');
const {graphControl}=require('./nimb_r2_blind_strong_control.cjs');
const arm=process.argv[2],p=process.argv[3];
if(!['AFTERGLOW','CONTROL'].includes(arm)||!p)throw Error('INVALID_ARGUMENTS');
const raw=fs.readFileSync(p),source_sha256=crypto.createHash('sha256').update(raw).digest('hex');
const input=JSON.parse(raw),fn=arm==='AFTERGLOW'?graphAfterglow:graphControl;
let result=null;const cpu_us=[];
for(let i=0;i<7;i++){
 const start=process.cpuUsage();
 let cur;
 try{cur=fn(input,50000);}catch(e){if(e.message!=='BUDGET_EXHAUSTED')throw e;cur={answers:Array(96*95).fill(-1),operations:50000};}
 const elapsed=process.cpuUsage(start);cpu_us.push(elapsed.user+elapsed.system);
 if(result&&JSON.stringify(result)!==JSON.stringify(cur))throw Error('NONDETERMINISTIC');
 result=cur;
}
console.log(JSON.stringify({schema:'NIMB_R2_GRAPH_OUTPUT_V1',arm,source_sha256,...result,cpu_us,native_admission:false}));
