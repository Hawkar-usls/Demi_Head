'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const api=require('./samurai_experiential_intelligence.js'),store=require('./samurai_wisdom_journal.js');
const {adaptive}=require('./samurai_adaptive_wisdom.js');
const a={subject:'unit',relation:'has',object:'permit',context:'lab',epoch:'t1'},b={...a,context:'office'};
const task={id:'fixture',contract:api.VERSION,facts:[{id:'a',atom:a,polarity:true,kind:'synthetic'},{id:'b',atom:b,polarity:false,kind:'synthetic'}],queries:[a,b]};
const l=api.extract(task);
const ref=adaptive({identity:'JANUS',facts:task.facts,claims:task.queries.map((atom,i)=>({id:'q'+i,expr:{op:'atom',atom}})),updates:[]});
assert.deepEqual(api.baseline(task).values,ref.history.map(x=>x.after));
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'samurai-r4-'));
try{
 const h=store.append(dir,store.ROOT,'LESSON',l);
 assert.deepEqual(store.load(dir,h).lessons.get(h),l);
 assert.throws(()=>store.append(dir,store.ROOT,'LESSON',l));
 const audit=api.audit(task,l,{values:['FALSE','FALSE']});
 const h2=store.append(dir,h,'REVOCATION',{lesson_head:h,audit});
 const s=store.load(dir,h2);
 assert.equal(s.chain.length,2);assert(s.revoked.has(h));
 assert.deepEqual(s.lessons.get(h),l);
 assert.equal(api.run(task,l,s.revoked.has(h)).strategy,'EXACT_SCAN');
 assert.throws(()=>store.append(dir,h2,'REVOCATION',{lesson_head:h,audit}));
 assert.throws(()=>store.load(dir,'1'.repeat(64)));
 fs.appendFileSync(path.join(dir,h+'.json'),' ');
 assert.throws(()=>store.load(dir,h2),/HASH_MISMATCH/);
 console.log('R4_STORAGE_AND_R3_ORACLE_PASS');
}finally{fs.rmSync(dir,{recursive:true,force:true})}
