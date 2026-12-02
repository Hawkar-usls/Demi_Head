// RUBICON R2 reference: authored schema adapters, not an arbitrary semantic model.
function interpret(doc, source) {
  const hold = reason=>({status:"HOLD",reason,candidates:[]});
  if(!source||source.repo!=="Hawkar-usls/janus-meta-registry"||!/^data\/[^/\\]+\.json$/u.test(source.path||"")||!/^[a-f0-9]{40}$/.test(source.blob||"")||!doc||typeof doc!=="object"||Array.isArray(doc))return hold("INVALID_SOURCE_OR_DOCUMENT");
  const rules=[
    {match:d=>d.schema_id==="janus.meta_registry.conceptual_aesthetics.v1"&&d.research_program?.status==="UNRUN_DESIGN_PROPOSAL"&&d.research_program?.operational_definitions?.practical_value&&d.research_program?.operational_definitions?.cost, pointer:"/research_program/operational_definitions",id:"microchange",organ:"I0 / AURA",principle:"Separate subjective preference from measured practical value and cost.",experiment:"paired-change-gate",baseline:"accept any positive reported preference"},
    {match:d=>d.artifact_uuid==="SKYBU-SKINGPT-CIRCULAR-BIOMANUFACTURING-CONCEPT-v1.0"&&d.status==="CONCEPT_NOT_VALIDATED"&&Array.isArray(d.circularity_model?.principles)&&d.circularity_model.principles.includes("separate food and engineered-material process chains"),pointer:"/circularity_model/principles",id:"lane-isolation",organ:"Demi-Head / ARMOR",principle:"Transfer only the abstract separation of processing lanes; independently validate each output.",experiment:"typed-lane-gate",baseline:"accept all syntactically valid records"},
    {match:d=>d.artifact_slug==="janus_bitcoin_whitepaper_inversion_ledger_signal"&&d.janus_inversion_ledger?.observation_block_schema?.previous_evidence_hash&&d.janus_inversion_ledger?.observation_block_schema?.evidence_hash,pointer:"/janus_inversion_ledger/observation_block_schema",id:"observation-lineage",organ:"Memory Cortex / Смотрящий",principle:"Require linked observation windows; continuity does not establish truth or independence.",experiment:"continuity-gate",baseline:"accept any well-formed window"}
  ];
  const matched=rules.filter(r=>r.match(doc));
  if(matched.length!==1)return hold("UNKNOWN_OR_AMBIGUOUS_SCHEMA");
  const r=matched[0];
  return {status:"PROPOSAL_ONLY",source:{repo:source.repo,path:source.path,blob:source.blob},source_authentication:"CALLER_PIN_ONLY",candidates:[{key:[source.repo,source.path,source.blob,r.id].join(":"),id:r.id,organ:r.organ,pointer:r.pointer,principle:r.principle,experiment:r.experiment,baseline:r.baseline,claim_ceiling:"ANALOGY_NOT_EVIDENCE",admission:"HOLD"}]};
}

function runCandidate(kind, x) {
  if(!x||typeof x!=="object")return "HOLD";
  switch(kind){
    case "paired-change-gate":
      if(![x.preference,x.before,x.after,x.cost].every(Number.isFinite)||x.cost<0||typeof x.regression!=="boolean")return "HOLD";
      return !x.regression&&x.before-x.after-x.cost>0?"PASS":"HOLD";
    case "typed-lane-gate":
      return ["archive","experiment","receipt"].includes(x.from)&&x.from===x.to&&x.validated===true?"PASS":"HOLD";
    case "continuity-gate":
      if(!Array.isArray(x.windows)||x.windows.length===0)return "HOLD";
      return x.windows.every((w,i)=>w&&Number.isSafeInteger(w.seq)&&w.seq===i&&typeof w.id==="string"&&w.id.length>0&&w.prev===(i===0?null:x.windows[i-1].id)&&x.windows.findIndex(z=>z&&z.id===w.id)===i)?"PASS":"HOLD";
    default:return "HOLD";
  }
}

function evaluate(kind, x) {
  if(!x||typeof x!=="object")return "HOLD";
  if(kind==="paired-change-gate")return Number.isFinite(x.preference)&&x.preference>0?"PASS":"HOLD";
  if(kind==="typed-lane-gate")return typeof x.from==="string"&&typeof x.to==="string"?"PASS":"HOLD";
  if(kind==="continuity-gate")return Array.isArray(x.windows)&&x.windows.length>0&&x.windows.every(w=>w&&typeof w.id==="string"&&Number.isSafeInteger(w.seq))?"PASS":"HOLD";
  return "HOLD";
}
module.exports={interpret,runCandidate,evaluate};
