// Read-only projection of the canonical NIMB GLOW branch/receipt state.
// A symbolic visualization, not a browser renderer, reactor model or admission gate.
'use strict';
const {createSpace,mergeReceipts}=require('./nimb_glow_r1.cjs');
const {visualFrame}=require('./nimb_glow_fusion_visual_r1.cjs');
function projectNimbGlow(doc,{rank,receiptLogs=[],phase=0}={}){
  const space=createSpace(doc);
  const branch=space.decode(rank);
  if(!Array.isArray(receiptLogs))throw Error('INVALID_LOGS');
  const merged=mergeReceipts(...receiptLogs);
  const events=merged.events.filter(r=>r.branch_id===branch.id);
  const conflictIds=new Set(merged.conflicts.map(c=>c.event_id));
  const conflicts=events.filter(r=>conflictIds.has(r.event_id)).length;
  const success=events.filter(r=>r.status==='SUCCESS').length;
  const failures=events.filter(r=>r.status==='FAILURE').length;
  const unresolved=events.filter(r=>['ABORTED','TIMEOUT','DEFERRED'].includes(r.status)).length;
  // Only archival indicators are projected. No inference of truth, physical energy or learning.
  const energy=events.length===0?0:Math.min(1,events.length/16);
  const confinement=1-branch.distance/20;
  const stability=events.length===0?0.5:Math.max(0,1-(failures+unresolved+conflicts)/events.length);
  const frame=visualFrame({energy,confinement,stability,phase});
  return Object.freeze({
    schema:'NIMB_GLOW_READONLY_VISUAL_BRIDGE_R1',branch_id:branch.id,
    branch_status:branch.status,branch_evidence_class:branch.evidence_class,
    branch_distance:branch.distance,events_count:events.length,
    success_count:success,failure_count:failures,unresolved_count:unresolved,
    conflict_variants:conflicts,frame,
    evidence_class:'SIMULATION',native_admission:false,physical_ignition_prediction:false
  });
}
module.exports={projectNimbGlow};
