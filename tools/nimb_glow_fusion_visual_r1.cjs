// NIMB GLOW — fusion-inspired visualization ONLY. No reactor startup or control instructions.
// Dimensionless, illustrative state machine; no physical calibration or hardware I/O.
// Kept separate from nimb_glow_r1.cjs: no mutation of historical branches or admission.
const clamp=(x)=>Math.max(0,Math.min(1,x));
function visualFrame({energy=0,confinement=0,stability=0,phase=0}={}){
  for(const v of [energy,confinement,stability,phase])
    if(typeof v!=='number'||!Number.isFinite(v)) throw Error('INVALID_VISUAL_INPUT');
  const e=clamp(energy),c=clamp(confinement),s=clamp(stability),p=clamp(phase);
  // The color and animation are metaphors, NOT plasma temperature or ignition estimates.
  const coherence=c*s;
  const brightness=clamp(0.12+0.65*e*coherence+0.15*p);
  const turbulence=clamp((1-s)*(0.25+0.75*e));
  const hueDegrees=Math.round(235-65*coherence-25*p);
  const pulseHz=Number((0.3+1.4*p+0.6*turbulence).toFixed(3));
  return Object.freeze({
    model:'NIMB_GLOW_FUSION_VISUAL_R1',evidence_class:'SIMULATION',
    physical_ignition_prediction:false,native_admission:false,
    brightness:Number(brightness.toFixed(6)),turbulence:Number(turbulence.toFixed(6)),
    hueDegrees,pulseHz,coherence:Number(coherence.toFixed(6))
  });
}
module.exports={visualFrame};
