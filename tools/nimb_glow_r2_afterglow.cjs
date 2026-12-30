"use strict";
// NIMB GLOW R2: bounded afterglow state transition. No model execution,
// learning admission, network access, or claims of novel knowledge.
const HEX = /^[a-f0-9]{64}$/;
function assert(x, why) { if (!x) throw Error(why); }
function charge({sourceSha256, observations, timestamp}) {
  assert(HEX.test(sourceSha256), "SOURCE_SHA256_REQUIRED");
  assert(typeof timestamp === "string" && !Number.isNaN(Date.parse(timestamp)), "TIMESTAMP_REQUIRED");
  assert(Array.isArray(observations) && observations.length > 0 && observations.length <= 64, "BOUNDED_OBSERVATIONS");
  const seen = new Set();
  const entries = observations.map((o) => {
    assert(typeof o.id === "string" && /^[a-zA-Z0-9_-]{1,80}$/.test(o.id) && !seen.has(o.id), "UNIQUE_ID");
    seen.add(o.id);
    assert(typeof o.claim === "string" && o.claim.length > 0 && o.claim.length <= 2000, "CLAIM_REQUIRED");
    assert(HEX.test(o.evidenceSha256), "EVIDENCE_SHA256_REQUIRED");
    return {id:o.id,claim:o.claim,evidenceSha256:o.evidenceSha256};
  });
  return {schema:"janus.nimb.glow.afterglow.r2.v1",status:"CHARGED_UNVERIFIED",sourceSha256,timestamp,observations:entries,proposals:[]};
}
function wake(state, proposals, timestamp) {
  assert(state?.schema === "janus.nimb.glow.afterglow.r2.v1", "INVALID_STATE");
  assert(typeof timestamp === "string" && !Number.isNaN(Date.parse(timestamp)) && Date.parse(timestamp)>=Date.parse(state.timestamp), "NONMONOTONIC_TIME");
  assert(Array.isArray(proposals) && proposals.length <= 32, "BOUNDED_PROPOSALS");
  const known = new Set(state.observations.map(o=>o.id));
  const next = proposals.map(p=>{
    assert(typeof p.id==="string" && /^[a-zA-Z0-9_-]{1,80}$/.test(p.id), "PROPOSAL_ID");
    assert(typeof p.hypothesis==="string" && p.hypothesis.length>0 && p.hypothesis.length<=2000, "HYPOTHESIS_REQUIRED");
    assert(Array.isArray(p.parentIds) && p.parentIds.length>0 && p.parentIds.every(id=>known.has(id)), "PARENTS_REQUIRED");
    return {id:p.id,hypothesis:p.hypothesis,parentIds:[...new Set(p.parentIds)],status:"HYPOTHESIS_UNTESTED"};
  });
  assert(new Set(next.map(p=>p.id)).size===next.length, "DUPLICATE_PROPOSAL");
  return {...state,status:"AFTERGLOW_PROPOSED_NOT_LEARNED",wakeTimestamp:timestamp,proposals:next};
}
module.exports={charge,wake};
