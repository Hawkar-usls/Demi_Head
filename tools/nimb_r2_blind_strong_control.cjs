'use strict';
// Same retained facts, independent indexed join baseline. Both emit identical claim schema.
const crypto=require('node:crypto');
const {charge,isolate,afterglow,validatedFacts,claimFrom,finalize}=require('./nimb_code_luminescence_r2.cjs');
const sha=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
function strongControl(snapshot,{maxCandidates=16}={}){
 const facts=validatedFacts(snapshot,maxCandidates);
 const byChild=new Map();
 for(const f of facts){if(!byChild.has(f.child))byChild.set(f.child,[]);byChild.get(f.child).push(f);}
 const candidates=[];let pairVisits=0;
 for(const a of facts)for(const b of byChild.get(a.parent)||[]){pairVisits++;const c=claimFrom(a,b);if(c)candidates.push(c);}
 return finalize(snapshot,facts,candidates,maxCandidates,pairVisits);
}
function blindPacket(records,{maxCandidates=16,blindingNonce}={}){
 if(typeof blindingNonce!=='string'||!/^[a-f0-9]{64}$/.test(blindingNonce))throw Error('BLINDING_NONCE_REQUIRED');
 const snapshot=isolate(charge(records));
 const a=afterglow(snapshot,{maxCandidates}),b=strongControl(snapshot,{maxCandidates});
 // Equal output format; labels and method telemetry are never sent with the evaluator packet.
 if(!a.candidates.length||a.candidates.length!==b.candidates.length)throw Error('HOLD_NO_MATCHED_CANDIDATES');
 const order=items=>items.map(c=>({claim:c.claim,evidence_refs:c.evidence_refs})).sort((x,y)=>sha([blindingNonce,x]).localeCompare(sha([blindingNonce,y])));
 const swap=parseInt(sha([snapshot.source_digest,blindingNonce]).slice(0,2),16)%2===1;
 const arms=[order(a.candidates),order(b.candidates)];
 const packet=Object.freeze({schema:'NIMB_R2_BLIND_PACKET_V2',source_digest:snapshot.source_digest,A: Object.freeze(arms[swap?1:0]),B:Object.freeze(arms[swap?0:1]),arm_count_equal:true,independent_novelty:'PENDING',independent_usefulness:'PENDING',survive:'HOLD',maat:'HOLD',native_admission:false,status:'HOLD_BLIND_HOLDOUT'});
 const custody=Object.freeze({packet_sha256:sha(packet),mapping_commitment_sha256:sha([snapshot.source_digest,sha(packet),blindingNonce,swap]),reveal_required:true});
 return Object.freeze({packet,custody});
}
module.exports={strongControl,blindPacket};

 // Strong graph control: indexed adjacency, one cached exact DFS closure per source.
 // Same complete input, query order and hard budget as AFTERGLOW.
 function graphControl(input,budget=50000){
  const {nodes,adj}=require('./nimb_code_luminescence_r2.cjs').graphInput(input);
  let operations=0;
  const tick=()=>{if(++operations>budget)throw Error('BUDGET_EXHAUSTED');};
  const answers=[];
  for(let i=0;i<nodes.length;i++){
   const visited=new Uint8Array(nodes.length),stack=[i];
   visited[i]=1;
   while(stack.length){
    const x=stack.pop();
    for(const p of adj[x]){
     tick();
     if(!visited[p]){visited[p]=1;stack.push(p);}
    }
   }
   for(let j=0;j<nodes.length;j++)if(i!==j){tick();answers.push(visited[j]);}
  }
  return {answers,operations};
 }
 module.exports.graphControl=graphControl;
