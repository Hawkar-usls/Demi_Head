"use strict";
const {makeSpace,collapse}=require("../tools/rubicon_nimb_glow_p0.cjs");
const fixture=require("../docs/RUBICON_NIMB_GLOW_AXES.json");
function exam(fixture,makeSpace,collapse){
 let checks=0;function ok(x){if(!x)throw Error("check "+checks);checks++;}function bad(f){let threw=false;try{f()}catch{threw=true}ok(threw);}
 const s=makeSpace(fixture.axes);ok(s.total==="1237183127957274624");ok(s.observedRank==="1236892529127849983");const h=s.histogram();ok(h.reduce((a,b)=>a+BigInt(b),0n)===BigInt(s.total));ok(h[1]==="141");ok(h[20]==="85721195511447552");
 let n=17n;for(let i=0;i<4096;i++){n=(n*6364136223846793005n+1442695040888963407n)%BigInt(s.total);ok(s.rank(s.unrank(String(n)))===String(n));}
 const ns=s.neighbors();ok(ns.length===141);ok(new Set(ns.map(x=>x.id)).size===141);for(const b of ns){ok(b.distance===1&&b.status==="UNEXPLORED"&&s.rank(b.choices)===b.rank);}
 ok(s.branch(s.observedRank).status==="OBSERVED_QUESTIONNAIRE_ONLY");ok(s.rank(s.unrank("0"))==="0");ok(s.rank(s.unrank(String(BigInt(s.total)-1n)))===String(BigInt(s.total)-1n));bad(()=>s.unrank(s.total));bad(()=>s.unrank(1));bad(()=>s.unrank("01"));bad(()=>s.rank(["O1"]));bad(()=>s.page("0",257));
 const p=s.page("0",256);ok(p.items.length===256&&p.next==="256");ok(s.page(p.next,2).items[0].rank==="256");ok(s.page(String(BigInt(s.total)-1n),2).next===null);
 const r={rank:"0",attempt:"a",outcome:"COMPLETED",claim:"c",value:"yes",evidenceRef:"synthetic",costUnits:1};const f={...r,rank:"1",outcome:"FAILED",value:"no"};const ab={...r,rank:"2",outcome:"ABORTED"};const c={...r,value:"other",outcome:"CONTRADICTORY"};const m=collapse(s,[r,f],[ab,c,r]);ok(m.receipts.length===4);ok(m.conflicts[0]==="c"&&m.attemptConflicts.length===1);ok(JSON.stringify(m)===JSON.stringify(collapse(s,[ab,c,r],[f,r])));ok(JSON.stringify(m)===JSON.stringify(collapse(s,m.receipts,m.receipts)));ok(m.receipts.every(x=>x.admission==="HOLD_UNVERIFIED"));bad(()=>collapse(s,[{...r,rank:s.total}]));bad(()=>collapse(s,[{...r,costUnits:-1}]));
 return {checks,roundtrips:4096,neighbors:ns.length,total:s.total,observedRank:s.observedRank,histogram:h,mergeReceipts:m.receipts.length};
}
console.log(JSON.stringify(exam(fixture,makeSpace,collapse)));
