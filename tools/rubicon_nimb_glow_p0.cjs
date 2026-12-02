"use strict";
function makeSpace(axes){
 if(!Array.isArray(axes)||!axes.length)throw Error("axes");
 const ids=axes.map(a=>{const x=a.options.map(o=>o.id);if(!x.length||new Set(x).size!==x.length||!x.includes(a.actual_id))throw Error("axis");return x;});
 const bases=ids.map(x=>BigInt(x.length)), observed=axes.map(a=>a.actual_id), total=bases.reduce((x,y)=>x*y,1n);
 function rank(choices){if(!Array.isArray(choices)||choices.length!==ids.length)throw Error("choices");return choices.reduce((r,c,i)=>{const k=ids[i].indexOf(c);if(k<0)throw Error("choice");return r*bases[i]+BigInt(k);},0n).toString();}
 function unrank(s){if(typeof s!=="string"||!/^(0|[1-9][0-9]*)$/.test(s))throw Error("rank string");let n=BigInt(s);if(n>=total)throw Error("range");const out=[];for(let i=ids.length-1;i>=0;i--){out.unshift(ids[i][Number(n%bases[i])]);n/=bases[i];}return out;}
 function distance(choices){rank(choices);return choices.reduce((n,c,i)=>n+Number(c!==observed[i]),0);}
 function branch(s){const choices=unrank(s);return {id:"NIMB_GLOW:v1:"+s,rank:s,choices,distance:distance(choices),status:s===rank(observed)?"OBSERVED_QUESTIONNAIRE_ONLY":"UNEXPLORED",evidence:"HYPOTHESIS"};}
 function histogram(){let h=[1n];for(const b of bases){const z=Array(h.length+1).fill(0n);h.forEach((v,i)=>{z[i]+=v;z[i+1]+=v*(b-1n);});h=z;}return h.map(String);}
 function neighbors(){return ids.flatMap((xs,i)=>xs.filter(x=>x!==observed[i]).map(x=>{const c=observed.slice();c[i]=x;return branch(rank(c));}));}
 function page(start,limit){unrank(start);if(!Number.isInteger(limit)||limit<1||limit>256)throw Error("budget");let n=BigInt(start);const items=[];while(n<total&&items.length<limit){items.push(branch(String(n)));n++;}return {items,next:n<total?String(n):null};}
 return {total:String(total),observedRank:rank(observed),rank,unrank,branch,histogram,neighbors,page};
}
function collapse(space, ...batches){
 const rows=new Map();
 for(const batch of batches){if(!Array.isArray(batch))throw Error("batch");for(const r of batch){
  if(!r||typeof r!=="object")throw Error("receipt");
  space.unrank(r.rank);
  if(!["COMPLETED","FAILED","ABORTED","CONTRADICTORY"].includes(r.outcome)||!["attempt","claim","value","evidenceRef"].every(k=>typeof r[k]==="string"&&r[k].length>0)||!Number.isSafeInteger(r.costUnits)||r.costUnits<0)throw Error("receipt fields");
  const clean={rank:r.rank,attempt:r.attempt,outcome:r.outcome,claim:r.claim,value:r.value,evidenceRef:r.evidenceRef,costUnits:r.costUnits,admission:"HOLD_UNVERIFIED"};
  rows.set(JSON.stringify(clean),clean);
 }}
 const receipts=[...rows.keys()].sort().map(k=>rows.get(k));
 const groups=new Map(),attempts=new Map();
 for(const r of receipts){const k=JSON.stringify([r.claim]);if(!groups.has(k))groups.set(k,new Set());groups.get(k).add(r.value);const a=JSON.stringify([r.rank,r.attempt]);attempts.set(a,(attempts.get(a)||0)+1);}
 return {receipts,conflicts:[...groups].filter(([,v])=>v.size>1).map(([k])=>JSON.parse(k)[0]).sort(),attemptConflicts:[...attempts].filter(([,v])=>v>1).map(([k])=>k).sort(),admission:"HOLD_UNVERIFIED"};
}
module.exports={makeSpace,collapse};
