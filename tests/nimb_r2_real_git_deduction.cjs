'use strict';
// Real historical Git object diagnostic. Not a blind holdout: the graph supplies the premises.
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {charge,isolate,afterglow}=require('../tools/nimb_code_luminescence_r2.cjs');
const {strongControl}=require('../tools/nimb_r2_blind_strong_control.cjs');
const repo=process.argv[2];assert.ok(repo);
const commits=['eab147efce6bf74da7cb87d315afdbfd053ba72a','77167c2a04934ae419211224dd896a37d7a413f9','1da1fd24b8b6661eb60f1181a058f56aa45bb51a'];
const git=(...args)=>execFileSync('git',['-C',repo,...args]);
assert.equal(git('rev-parse','HEAD').toString().trim(),commits[0]);
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const records=commits.slice(0,2).map((child,i)=>{
 const bytes=git('cat-file','commit',child),parent=bytes.toString('utf8').match(/^parent ([a-f0-9]{40})$/m)?.[1];
 assert.equal(parent,commits[i+1]);
 return {id:'git:'+child,statement:JSON.stringify({predicate:'GIT_PARENT',child,parent}),source_sha256:hash(bytes)};
});
const snapshot=isolate(charge(records));
const measured=fn=>{const start=process.cpuUsage();const output=fn(snapshot);const cost=process.cpuUsage(start);return {output,cpu_us:cost.user+cost.system};};
const a=measured(afterglow),b=measured(strongControl);
assert.deepEqual(a.output.candidates,b.output.candidates);assert.equal(a.output.candidates.length,1);
const claim=a.output.candidates[0].claim;
assert.equal(claim.descendant,commits[0]);assert.equal(claim.ancestor,commits[2]);
git('merge-base','--is-ancestor',claim.ancestor,claim.descendant);
console.log(JSON.stringify({schema:'NIMB_R2_REAL_GIT_DEDUCTION_DIAGNOSTIC',status:'REAL_DERIVATION_CHECKED_NO_SCIENTIFIC_ADVANTAGE',source_commit:commits[0],records,claim,evidence_refs:a.output.candidates[0].evidence_refs,treatment:{n:a.output.candidates.length,pair_visits:a.output.pair_visits,cpu_us:a.cpu_us},control:{n:b.output.candidates.length,pair_visits:b.output.pair_visits,cpu_us:b.cpu_us},source_digest:snapshot.source_digest,graph_verification:'PASS_GIT_MERGE_BASE',holdout:'NOT_INDEPENDENT_SAME_GRAPH',compute_parity:'NOT_ESTABLISHED',novelty:'FORMAL_DERIVATION_ONLY',usefulness:'NOT_INDEPENDENTLY_SCORED',survive:'HOLD',maat:'HOLD',scientific_pass:false,native_admission:false},null,2));
