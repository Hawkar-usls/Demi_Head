"use strict";
function gate(x){
 if(!x || typeof x!=="object" || !Number.isFinite(x.similarity)) return "UNKNOWN";
 if(x.contradiction===true) return "CONFLICT";
 if(x.sameFunction===false) return "ANALOGY";
 if(x.sameFunction!==true || x.targetMeasured!==true || x.provenanceVerified!==true || x.independent!==true || x.scopeMatched!==true) return "UNKNOWN";
 if(![x.effect,x.minimum,x.lowerBound].every(Number.isFinite)||x.lowerBound>x.effect) return "UNKNOWN";
 return x.lowerBound>=x.minimum?"SUPPORTED_IN_SCOPE":"UNKNOWN";
}
function baseline(x){return x.similarity>=0.7?"SUPPORTED_IN_SCOPE":"ANALOGY";}
module.exports={gate,baseline};
