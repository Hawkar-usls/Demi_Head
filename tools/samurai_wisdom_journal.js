'use strict';
// Isolated local immutable snapshot chain. Trusted head supplied by caller.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const api=require('./samurai_experiential_intelligence.js');
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const ROOT='0'.repeat(64);
function validateRevocation(state,p){
 if(!p||typeof p!=='object')throw Error('AUDIT_HOLD');
 const l=state.lessons.get(p.lesson_head),a=p.audit;
 if(!l||state.revoked.has(p.lesson_head)||!a||a.status!=='REVOKE_CANDIDATE'||JSON.stringify(api.audit(a.source_case,l,{values:a.candidate}))!==JSON.stringify(a))throw Error('AUDIT_HOLD');
}
function load(dir,head){
 if(!hex(head))throw Error('HEAD_PIN_REQUIRED');
 const reverse=[],seen=new Set();
 while(head!==ROOT){
  if(seen.has(head)||reverse.length>=256)throw Error('CHAIN_LIMIT');
  seen.add(head);
  const p=path.join(dir,head+'.json'),s=fs.lstatSync(p);
  if(!s.isFile()||s.isSymbolicLink()||s.size>1000000)throw Error('SNAPSHOT_HOLD');
  const b=fs.readFileSync(p);
  if(hash(b)!==head)throw Error('HASH_MISMATCH');
  const e=JSON.parse(b);
  if(e.schema!=='janus.samurai.r4.snapshot.v1'||!hex(e.prev)||!['LESSON','REVOCATION'].includes(e.kind))throw Error('SCHEMA_HOLD');
  reverse.push({...e,head});head=e.prev;
 }
 const chain=reverse.reverse(),state={chain,lessons:new Map(),revoked:new Set()};
 for(const e of chain){
  if(e.kind==='LESSON'){
   if(!api.admitted(e.payload))throw Error('LESSON_HOLD');
   state.lessons.set(e.head,e.payload);
  }else{
   validateRevocation(state,e.payload);state.revoked.add(e.payload.lesson_head);
  }
 }
 return state;
}
function append(dir,head,kind,payload){
 const state=load(dir,head);
 if(state.chain.length>=256)throw Error('CHAIN_LIMIT');
 if(kind==='LESSON'){if(!api.admitted(payload))throw Error('LESSON_HOLD')}
 else if(kind==='REVOCATION')validateRevocation(state,payload);
 else throw Error('KIND_HOLD');
 const b=Buffer.from(JSON.stringify({schema:'janus.samurai.r4.snapshot.v1',prev:head,kind,payload})+'\n','utf8'),id=hash(b);
 if(b.length>1000000)throw Error('SNAPSHOT_LIMIT');
 const fd=fs.openSync(path.join(dir,id+'.json'),'wx',0o600);
 try{fs.writeFileSync(fd,b);fs.fsyncSync(fd)}finally{fs.closeSync(fd)}
 const dfd=fs.openSync(dir,'r');try{fs.fsyncSync(dfd)}finally{fs.closeSync(dfd)}
 load(dir,id);return id;
}
module.exports={ROOT,load,append};
