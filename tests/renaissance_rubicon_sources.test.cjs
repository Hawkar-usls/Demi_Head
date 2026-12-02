const assert=require('node:assert/strict');
const {compileRubicon,nextRubiconCycle}=require('../tools/rubicon_builder_r1.cjs');
const {cases}=require('./fixtures/renaissance_rubicon_sources.json');
for(const {source,doc,expected} of cases){
 const plan=compileRubicon(doc,source);
 assert.equal(plan.status,'COMPILED_PROPOSALS');
 assert.equal(plan.candidates.length,expected);
 assert.equal(plan.native_admission,false);
 assert.equal(plan.automatic_execution,false);
 assert.equal(plan.authority_delta,0);
 assert.equal(plan.source_authentication,'CALLER_PIN_NOT_INDEPENDENTLY_VERIFIED');
 assert.deepEqual(compileRubicon(doc,source),plan);
 assert.ok(plan.candidates.every(c=>c.state==='PROPOSAL_ONLY'));
 const first=nextRubiconCycle(plan,[]);
 assert.equal(first.queue.length,Math.min(3,expected));
 const second=nextRubiconCycle(plan,first.queue.map(c=>c.key));
 assert.equal(second.queue.length,Math.min(3,Math.max(0,expected-3)));
 assert.ok(second.queue.every(c=>!first.queue.some(d=>d.key===c.key)));
 const invalid=structuredClone(doc);invalid.janus_optional_analogies.entries[0].target='__proto__';
 assert.equal(compileRubicon(invalid,source).status,'HOLD');
 console.log(doc.id,expected,'typed proposals; no execution or native admission');
}
