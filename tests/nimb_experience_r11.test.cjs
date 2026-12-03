"use strict";
const {createExperience}=require("../tools/nimb_experience_r11.cjs");
function exam(engine,digest){
 const e=engine(digest,"1237183127957274624"),counts={},baseline={},records={};let checks=0;
 function ok(x){if(!x)throw Error("check "+checks);checks++;}
 for(let i=0;i<100;i++){
  const r={rank:String(i),attempt:"a",outcome:"COMPLETED",claim:"claim-"+i,value:"yes",evidenceRef:"synthetic-"+i,costUnits:1};
  const early=e.append([],r),cp=e.checkpoint(early,String(i),"state-"+i);
  const late=e.append(early,{...r,attempt:"b",outcome:"FAILED",value:"no"});
  const anchor=e.verify(late);
  const conflict=e.append(late,{...r,outcome:"CONTRADICTORY",value:"other"});
  const bad=JSON.parse(JSON.stringify(late));bad[1].receipt.value="tampered";
  const cases=[
   ["restore_old",late,cp,anchor,"RESTORED",2],
   ["journal_rollback",early,cp,anchor,"HOLD_ROLLBACK",0],
   ["tamper",bad,cp,anchor,"HOLD_CORRUPT",0],
   ["duplicate_conflict",e.append(conflict,r),cp,e.verify(conflict),"RESTORED",3],
   ["missing_witness",late,cp,null,"HOLD_NO_WITNESS",0],
   ["unwitnessed_tail",late,cp,e.verify(early),"HOLD_UNWITNESSED_TAIL",0],
   ["fork",e.append(early,{...r,attempt:"z",value:"different"}),cp,anchor,"HOLD_FORK",0],
   ["checkpoint_damage",late,{...cp,state:"altered"},anchor,"HOLD_CHECKPOINT",0]
  ];
  for(const [name,rows,c,a,want,n] of cases){
   const got=e.restore(rows,c,a);
   const pass=got.status===want&&(want!=="RESTORED"||(got.state===cp.state&&got.experience.length===n&&got.experience.every(x=>x.admission==="HOLD_UNVERIFIED")));
   ok(pass);counts[name]=(counts[name]||0)+Number(pass);
   // Local-only baseline checks the journal integrity and always restores old snapshot's experience.
   let b;try{e.verify(rows);b={status:"RESTORED",n:cp.prefix.seq};}catch{b={status:"HOLD_CORRUPT"};}
   baseline[name]=(baseline[name]||0)+Number(b.status===want&&(want!=="RESTORED"||b.n===n));
  }
  ok(e.verify(early).seq===1);ok(e.verify(late).seq===2);
 }
 return {cases:800,checks,counts,baseline,baselineCorrect:Object.values(baseline).reduce((a,b)=>a+b,0),candidateCorrect:Object.values(counts).reduce((a,b)=>a+b,0)};
}
console.log(JSON.stringify(exam((_digest,total)=>createExperience(total),null)));
