"use strict";
function classify(iso){
 if(typeof iso!=="string"||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(iso)||!Number.isFinite(Date.parse(iso)))return {kind:"UNKNOWN",clock:null};
 const parts=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/Kyiv",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(iso));
 const h=parts.find(p=>p.type==="hour").value,m=parts.find(p=>p.type==="minute").value;
 const direct=h===m,reverse=h===m.split("").reverse().join("");
 return {kind:direct&&reverse?"BOTH":direct?"DIRECT":reverse?"REVERSE":"ORDINARY",clock:h+":"+m};
}
function priority(x){
 if(x.nimbCore===true)return 0;
 const c=x.firstAdditionVerified===true?classify(x.firstAdditionTimestamp):{kind:"UNKNOWN"};
 if(["BOTH","DIRECT","REVERSE"].includes(c.kind))return 1;
 if(x.nimbDependency===true)return 2;
 return x.historical===true?4:3;
}
module.exports={classify,priority};
