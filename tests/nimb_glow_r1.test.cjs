// Usage: node tests/nimb_glow_r1.test.cjs /path/to/pinned/NIMB_GLOW.json
const fs=require('node:fs');
const api=require('../tools/nimb_glow_r1.cjs');
function selfTest(doc,api){
  const s=api.createSpace(doc), results=[];
  const ok=(name,fn)=>{let pass=false;try{pass=fn()===true;}catch{}results.push({name,pass});};
  const throws=f=>{try{f();return false;}catch{return true;}};
  ok("exact_count",()=>s.count==="1237183127957274624");
  ok("observed_rank",()=>s.decode(s.actualRank).distance===0);
  ok("first_rank",()=>s.encode(s.decode("0").choices)==="0");
  ok("last_rank",()=>{const n=(BigInt(s.count)-1n).toString();return s.encode(s.decode(n).choices)===n;});
  ok("all_seed_roundtrips",()=>doc.seed_manifest.single_deviations.every(r=>s.encode(s.decode(r.rank).choices)===r.rank&&s.decode(r.rank).distance===1));
  ok("bounds",()=>throws(()=>s.decode(s.count))&&throws(()=>s.decode("-1"))&&throws(()=>s.decode("01")));
  ok("invalid_choice",()=>throws(()=>s.encode(Array(20).fill("X"))));
  ok("page_resume",()=>{const p=s.page("0",32),q=s.page(p.next_cursor,32);return new Set([...p.branches,...q.branches].map(x=>x.id)).size===64&&q.branches[0].rank==="32";});
  ok("final_page",()=>{const p=s.page((BigInt(s.count)-2n).toString(),32);return p.branches.length===2&&p.complete&&p.next_cursor===null;});
  ok("page_bounds",()=>throws(()=>s.page("0",33))&&throws(()=>s.page((BigInt(s.count)+1n).toString())));
  const r={event_id:"r1",branch_id:"NIMB_GLOW:v1:0",status:"FAILURE",evidence_class:"SIMULATION",admission:false,result:"negative"};
  const r2={...r,event_id:"r2",status:"SUCCESS",result:"positive"};
  ok("preserve_negative",()=>api.mergeReceipts([r],[r2]).events.length===2);
  ok("idempotent_merge",()=>api.mergeReceipts([r],[r]).events.length===1);
  ok("conflict_retention",()=>{const x=api.mergeReceipts([r],[{...r,result:"different"}]);return x.events.length===2&&x.conflicts.length===1&&!x.native_admission;});
  ok("commutative_merge",()=>JSON.stringify(api.mergeReceipts([r],[r2]))===JSON.stringify(api.mergeReceipts([r2],[r])));
  ok("rollback_retention",()=>api.restoreCheckpoint("S0",[r,r2]).memory.events.length===2);
  ok("reject_empirical_promotion",()=>throws(()=>api.mergeReceipts([{...r,evidence_class:"EMPIRICAL"}]))&&throws(()=>api.mergeReceipts([{...r,admission:true}])));
  return results;
}
const doc=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));const results=selfTest(doc,api);console.log(JSON.stringify(results,null,2));if(results.some(x=>!x.pass))process.exitCode=1;
