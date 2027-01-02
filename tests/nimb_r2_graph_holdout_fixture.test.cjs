'use strict';
// Authored unit fixture only. No empirical claim.
const assert=require('node:assert/strict');
const {graphAfterglow}=require('../tools/nimb_code_luminescence_r2.cjs');
const {graphControl}=require('../tools/nimb_r2_blind_strong_control.cjs');
const nodes=Array.from({length:96},(_,i)=>i.toString(16).padStart(40,'0')),edges=nodes.slice(0,95).map((x,i)=>[x,nodes[i+1]]);
const g={schema:'NIMB_R2_GRAPH_INPUT_V1',nodes,edges};
const a=graphAfterglow(g),b=graphControl(g);
assert.deepEqual(a.answers,b.answers);assert.equal(a.answers.length,9120);assert.equal(a.answers.reduce((x,y)=>x+y,0),4560);
assert.ok(a.operations<b.operations);
assert.throws(()=>graphAfterglow({...g,edges:[...edges,[nodes[1],nodes[0]]]}),/NON_TOPOLOGICAL/);
assert.throws(()=>graphAfterglow(g,1),/BUDGET_EXHAUSTED/);
assert.throws(()=>graphControl(g,1),/BUDGET_EXHAUSTED/);
console.log('NIMB_GRAPH_HOLDOUT_FIXTURE_PASS_ONLY');
