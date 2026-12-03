"use strict";
const {createHash}=require("node:crypto");
function engine(digest,total){
 const max=BigInt(total), genesis=digest("NIMB_GLOW:v1:experience:genesis");
 const hash=(tag,x)=>digest(JSON.stringify([tag,x]));
 const normalize=r=>{
  if(!r||typeof r.rank!=="string"||!/^(0|[1-9]\d*)$/.test(r.rank)||BigInt(r.rank)>=max||
   !["COMPLETED","FAILED","ABORTED","CONTRADICTORY"].includes(r.outcome)||
   !["attempt","claim","value","evidenceRef"].every(k=>typeof r[k]==="string"&&r[k].length>0)||
   !Number.isSafeInteger(r.costUnits)||r.costUnits<0)throw Error("receipt");
  return {rank:r.rank,attempt:r.attempt,outcome:r.outcome,claim:r.claim,value:r.value,evidenceRef:r.evidenceRef,costUnits:r.costUnits,admission:"HOLD_UNVERIFIED"};
 };
 function verify(rows){
  if(!Array.isArray(rows))throw Error("journal");
  let head=genesis;const seen=new Set();
  for(let i=0;i<rows.length;i++){const e=rows[i],r=normalize(e.receipt),key=JSON.stringify(r);
   if(seen.has(key)||JSON.stringify(e.receipt)!==key||e.seq!==i+1||e.prev!==head||e.head!==hash("entry",[i+1,head,r]))throw Error("invalid chain");
   seen.add(key);head=e.head;
  }return {seq:rows.length,head};
 }
 function append(rows,receipt){const a=verify(rows),r=normalize(receipt);if(rows.some(e=>JSON.stringify(e.receipt)===JSON.stringify(r)))return rows.slice();
  return [...rows,{seq:a.seq+1,prev:a.head,receipt:r,head:hash("entry",[a.seq+1,a.head,r])}];}
 function checkpoint(rows,rank,state){verify(rows);normalize({rank,attempt:"checkpoint",outcome:"COMPLETED",claim:"checkpoint",value:"checkpoint",evidenceRef:"checkpoint",costUnits:0});
  if(typeof state!=="string")throw Error("state must be serialized text");
  const p={rank,state,prefix:verify(rows)};return {...p,id:hash("checkpoint",p)};}
 function restore(rows,cp,anchor){
  let local;try{local=verify(rows);}catch{return {status:"HOLD_CORRUPT"};}
  if(!anchor||!Number.isSafeInteger(anchor.seq)||anchor.seq<0||typeof anchor.head!=="string")return {status:"HOLD_NO_WITNESS"};
  if(anchor.seq>local.seq)return {status:"HOLD_ROLLBACK"};
  const prefix=verify(rows.slice(0,anchor.seq));
  if(prefix.head!==anchor.head)return {status:"HOLD_FORK"};
  if(anchor.seq<local.seq)return {status:"HOLD_UNWITNESSED_TAIL"};
  try{
   if(!cp||!cp.prefix||!Number.isSafeInteger(cp.prefix.seq)||cp.prefix.seq<0||cp.prefix.seq>local.seq||typeof cp.state!=="string"||typeof cp.rank!=="string"||!/^(0|[1-9]\d*)$/.test(cp.rank)||BigInt(cp.rank)>=max)return {status:"HOLD_CHECKPOINT"};
   const p={rank:cp.rank,state:cp.state,prefix:cp.prefix};
   if(cp.id!==hash("checkpoint",p)||verify(rows.slice(0,cp.prefix.seq)).head!==cp.prefix.head)return {status:"HOLD_CHECKPOINT"};
  }catch{return {status:"HOLD_CHECKPOINT"};}
  return {status:"RESTORED",rank:cp.rank,state:cp.state,experience:rows.map(e=>e.receipt),anchor:local};
 }
 return {verify,append,checkpoint,restore};
}
const sha256=s=>createHash("sha256").update(s,"utf8").digest("hex");
module.exports={createExperience:total=>engine(sha256,total)};
