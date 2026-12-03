// NIMB GLOW R1 — pure bounded reference core; no I/O, physical claims or native admission.
function createSpace(doc) {
  if(doc.id!=="NIMB_GLOW"||doc.version!=="1.0"||!Array.isArray(doc.axes)||doc.axes.length!==20)throw Error("INVALID_SPACE");
  const axes=doc.axes.map((a,i)=>{
    if(a.q!==i+1||!Array.isArray(a.options)||a.options.length<2)throw Error("INVALID_AXIS");
    const ids=a.options.map(o=>o.id);
    if(new Set(ids).size!==ids.length||!ids.includes(a.actual_id))throw Error("INVALID_OPTIONS");
    return {ids,actual:a.actual_id};
  });
  const radices=axes.map(a=>BigInt(a.ids.length));
  const count=radices.reduce((p,r)=>p*r,1n);
  if(count.toString()!==doc.space.finite_total)throw Error("COUNT_MISMATCH");
  function encode(choices){
    if(!Array.isArray(choices)||choices.length!==20)throw Error("INVALID_VECTOR");
    return choices.reduce((p,id,i)=>{const n=axes[i].ids.indexOf(id);if(n<0)throw Error("INVALID_CHOICE");return p*radices[i]+BigInt(n);},0n).toString();
  }
  function decode(rank){
    if(typeof rank!=="string"||!/^(0|[1-9][0-9]*)$/.test(rank))throw Error("INVALID_RANK");
    let n=BigInt(rank);if(n>=count)throw Error("OUT_OF_RANGE");
    const choices=Array(20);for(let i=19;i>=0;i--){choices[i]=axes[i].ids[Number(n%radices[i])];n/=radices[i];}
    return {id:"NIMB_GLOW:v1:"+rank,rank,choices,distance:choices.filter((c,i)=>c!==axes[i].actual).length,status:"UNEXPLORED",evidence_class:"HYPOTHESIS"};
  }
  const actualRank=encode(axes.map(a=>a.actual));
  if(actualRank!==doc.space.actual_rank)throw Error("ACTUAL_MISMATCH");
  function page(cursor="0",limit=32){
    if(!Number.isInteger(limit)||limit<1||limit>32||typeof cursor!=="string"||!/^(0|[1-9][0-9]*)$/.test(cursor))throw Error("INVALID_PAGE");
    let n=BigInt(cursor);if(n>count)throw Error("OUT_OF_RANGE");
    const branches=[];for(let i=0;i<limit&&n<count;i++,n++)branches.push(decode(n.toString()));
    return {branches,next_cursor:n===count?null:n.toString(),complete:n===count};
  }
  return {count:count.toString(),actualRank,encode,decode,page};
}

function mergeReceipts(...logs){
  const canonical=x=>{if(x===null||typeof x!=="object")return JSON.stringify(x);if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";return "{"+Object.keys(x).sort().map(k=>JSON.stringify(k)+":"+canonical(x[k])).join(",")+"}";};
  const seen=new Map();
  for(const log of logs){
    if(!Array.isArray(log))throw Error("INVALID_LOG");
    for(const r of log){
      if(!r||typeof r.event_id!=="string"||!r.event_id||typeof r.branch_id!=="string"||!/^NIMB_GLOW:v1:(0|[1-9][0-9]*)$/.test(r.branch_id)||!["SUCCESS","FAILURE","ABORTED","TIMEOUT","DEFERRED"].includes(r.status)||!["SIMULATION","HYPOTHESIS","ENGINEERING"].includes(r.evidence_class)||r.admission!==false)throw Error("INVALID_RECEIPT");
      const s=canonical(r);if(!seen.has(r.event_id))seen.set(r.event_id,new Map());seen.get(r.event_id).set(s,JSON.parse(s));
    }
  }
  const events=[],conflicts=[];
  for(const [id,variants] of [...seen].sort(([a],[b])=>a<b?-1:a>b?1:0)){
    const v=[...variants].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([,r])=>r);
    events.push(...v);if(v.length>1)conflicts.push({event_id:id,variants:v.length,status:"HOLD"});
  }
  return {events,conflicts,native_admission:false};
}

function restoreCheckpoint(checkpoint,receipts){
  if(typeof checkpoint!=="string"||!checkpoint)throw Error("INVALID_CHECKPOINT");
  return {active_checkpoint:checkpoint,memory:mergeReceipts(receipts),native_admission:false};
}
module.exports={createSpace,mergeReceipts,restoreCheckpoint};
