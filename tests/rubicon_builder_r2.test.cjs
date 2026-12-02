const assert=require("node:assert/strict");
const {runCandidate,evaluate}=require("../tools/rubicon_builder_r2.cjs");
const receipt=require("../docs/RUBICON_R2_EXAM.json");
for(const c of receipt.cases){
 assert.equal(runCandidate(c.kind,c.input),c.expected);
 assert.equal(evaluate(c.kind,c.input),c.baseline);
}
console.log("RUBICON R2: "+receipt.cases.length+" authored cases replayed");
