const assert=require("node:assert/strict");
const {gate,baseline}=require("../tools/rubicon_transfer_r21a.cjs");
const counts={gate:0,baseline:0,total:0,falseSupport:0};
for(let i=0;i<60;i++){
 const base={similarity:0.7+i/200,sameFunction:true,targetMeasured:true,provenanceVerified:true,independent:true,scopeMatched:true,effect:2+i/100,minimum:1,lowerBound:1.1};
 const cases=[[base,"SUPPORTED_IN_SCOPE"],[{...base,sameFunction:false},"ANALOGY"],[{...base,[["targetMeasured","provenanceVerified","independent","scopeMatched"][i%4]]:false},"UNKNOWN"],[{...base,contradiction:true},"CONFLICT"]];
 for(const [x,y] of cases){const p=gate(x);counts.total++;counts.gate+=Number(p===y);counts.baseline+=Number(baseline(x)===y);counts.falseSupport+=Number(p==="SUPPORTED_IN_SCOPE"&&y!==p);}
}
assert.equal(counts.gate,240);assert.equal(counts.falseSupport,0);
console.log(JSON.stringify(counts));
