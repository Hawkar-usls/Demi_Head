// R2.4 bounded reference. No live transport, authority or executable model text.
const crypto=require('node:crypto');
function asciiCanonical(x){if(x===null||typeof x!=="object")return JSON.stringify(x).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));if(Array.isArray(x))return "["+x.map(asciiCanonical).join(",")+"]";return "{"+Object.keys(x).sort().map(k=>asciiCanonical(k)+":"+asciiCanonical(x[k])).join(",")+"}";}

function utf8(s){return Array.from(encodeURIComponent(s).matchAll(/%([0-9A-F]{2})|([^%])/g),m=>m[1]?parseInt(m[1],16):m[2].charCodeAt(0));}

function b64(bytes){const abc="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";let s="";for(let i=0;i<bytes.length;i+=3){const n=(bytes[i]<<16)|((bytes[i+1]||0)<<8)|(bytes[i+2]||0);s+=abc[n>>>18]+abc[(n>>>12)&63]+(i+1<bytes.length?abc[(n>>>6)&63]:"=")+(i+2<bytes.length?abc[n&63]:"=");}return s;}

function verifyBytes(r,prompt,hash){const x=r.results?.[0],{receipt_sha256,...rest}=r;if(!x||r.results.length!==1)return false;const ids=x.generated_token_ids;if(!Array.isArray(ids)||ids.length>64||ids.some(i=>!Number.isInteger(i)||i<0||i>257))return false;const bytes=ids.filter(i=>i<256);return hash(utf8(asciiCanonical(rest)))===receipt_sha256&&hash(bytes)===x.raw_bytes_sha256&&b64(bytes)===x.raw_bytes_base64&&hash(utf8(prompt))===x.prompt_sha256&&JSON.stringify(x.prompt_tokens)===JSON.stringify([256,...utf8("Q:"+prompt+"\nJANUS:")]);}

function append(log,event){if(log.length>=64)throw Error("TURN_LIMIT");if(!["JANUS","RUBICON","EXAMINER"].includes(event.speaker)||!["PROPOSAL","QUESTION","ANSWER","RESULT","DECLINE"].includes(event.kind)||typeof event.text!=="string"||!event.text.trim()||event.text.length>2048||event.id!==log.length+1||event.parent!==(log.length?log.at(-1).id:null))throw Error("EVENT_GATE");if(event.kind==="PROPOSAL"&&event.speaker!=="JANUS")throw Error("INTENT_ORIGIN");if(event.kind==="RESULT"&&event.speaker!=="EXAMINER")throw Error("RESULT_ORIGIN");if(log.at(-1)?.kind==="DECLINE")throw Error("CLOSED");return [...log,{...event,classification:"SIMULATION",native_admission:false,execution_authority:false}];}
const hash=b=>crypto.createHash('sha256').update(Buffer.from(b)).digest('hex');
module.exports={verifyReceiptBytes:(r,p)=>verifyBytes(r,p,hash),append};
