// R2.6 isolated predictive-homeostasis reference; ChatGPT authored; no network or native writes.
function rng(seed){let s=seed>>>0;return ()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};}

function corpus(seed,n,mode){const r=rng(seed),out=[];for(let i=0;i<n;i++){const speaker=i%2?"RUBICON":"JANUS",context=Math.floor(r()*3),u=r(),v=r();let shift=mode==="staggered"&&i>=(speaker==="JANUS"?96:192)?1:mode==="recovery"&&i>=96&&i<288?1:0;const label=mode==="null"?Math.floor(v*3):u<.8?(context+(speaker==="RUBICON"?1:0)+shift)%3:Math.floor(v*3);out.push({speaker,context,label});}return out;}

function blank(){return Array.from({length:3},()=>[1,1,1]);}

function fit(rows){const m={JANUS:blank(),RUBICON:blank()};for(const x of rows)m[x.speaker][x.context][x.label]++;return m;}

function probs(m,c){const a=m[c],s=a.reduce((x,y)=>x+y,0);return a.map(x=>x/s);}

function loss(p,y){return p.reduce((a,x,k)=>a+(x-Number(k===y))**2,0);}

function newState(m){return {model:m.map(a=>a.slice()),active:true,epoch:0,block:[],good:0};}

function experiment(train,rows){const trained=fit(train),state={JANUS:newState(trained.JANUS),RUBICON:newState(trained.RUBICON)},events=[],trace=[],stats={};
 const methods=["uniform","frozen","adaptive"];for(const k of methods)stats[k]={n:0,correct:0,brier:0,by:{JANUS:{n:0,correct:0,brier:0},RUBICON:{n:0,correct:0,brier:0}}};
 for(let i=0;i<rows.length;i++){const {speaker,context}=rows[i],s=state[speaker],shadow=probs(s.model,context),uniform=[1/3,1/3,1/3],pred={uniform,frozen:probs(trained[speaker],context),adaptive:s.active?shadow:uniform};
 // Forecast is constructed before reading the label. No regime or future observation is passed to the model.
 const before={i,speaker,context,epoch:s.epoch,active:s.active,pred,shadow};
 const y=rows[i].label;
 for(const k of methods){const p=pred[k],hit=Number(p.indexOf(Math.max(...p))===y),b=loss(p,y);for(const t of [stats[k],stats[k].by[speaker]]){t.n++;t.correct+=hit;t.brier+=b;}}
 trace.push({...before,observed:y});
 s.block.push({i,shadow_loss:loss(shadow,y),uniform_loss:loss(uniform,y)});
 // Fixed discount and detector parameters, set before the new corpus is evaluated.
 for(const a of s.model)for(let k=0;k<3;k++)a[k]=1+.98*(a[k]-1);
 s.model[context][y]++;
 if(s.block.length===16){const delta=s.block.reduce((a,b)=>a+b.shadow_loss-b.uniform_loss,0)/16,interval=[s.block[0].i,i];
 if(s.active&&delta>.05){events.push({kind:"REVOKE",speaker,epoch:s.epoch,at:i,interval,delta,meaning:"retire prior predictive epoch, not erase forecasts or observations"});s.epoch++;s.active=false;s.model=blank();s.good=0;}
 else if(!s.active){s.good=delta<-.08?s.good+1:0;if(s.good>=2){s.active=true;s.good=0;events.push({kind:"READMIT_REFERENCE",speaker,epoch:s.epoch,at:i,interval,delta});}}
 s.block=[];}
 }
 for(const a of Object.values(stats)){a.brier/=a.n;for(const b of Object.values(a.by))b.brier/=b.n;}
 return {stats,events,trace,final:state};
}

function exam(){const train=corpus(2601,384,"stable"),runs=[],checks=[];const ck=(name,pass)=>checks.push({name,pass:!!pass});for(const mode of ["stable","staggered","recovery","null"]){for(const seed of [2602,2603,2604,2605]){const rows=corpus(seed,384,mode),r=experiment(train,rows);runs.push({mode,seed,...r});}}
 const summary={};for(const mode of ["stable","staggered","recovery","null"]){const rs=runs.filter(r=>r.mode===mode);summary[mode]={};for(const k of ["uniform","frozen","adaptive"]){summary[mode][k]={n:rs.reduce((s,r)=>s+r.stats[k].n,0),correct:rs.reduce((s,r)=>s+r.stats[k].correct,0),brier:rs.reduce((s,r)=>s+r.stats[k].brier,0)/rs.length};}summary[mode].revokes=rs.reduce((s,r)=>s+r.events.filter(e=>e.kind==="REVOKE").length,0);summary[mode].readmits=rs.reduce((s,r)=>s+r.events.filter(e=>e.kind==="READMIT_REFERENCE").length,0);}
 ck("fixed_sample_count",runs.every(r=>r.trace.length===384&&Object.values(r.stats).every(s=>s.n===384)));
 ck("probability_normalized",runs.every(r=>r.trace.every(t=>Object.values(t.pred).every(p=>p.every(x=>Number.isFinite(x)&&x>=0&&x<=1)&&Math.abs(p.reduce((a,b)=>a+b,0)-1)<1e-12))));
 ck("fallback_uniform",runs.every(r=>r.trace.every(t=>t.active||t.pred.adaptive.every(x=>x===1/3))));
 ck("no_future_label_dependency",(()=>{const rows=corpus(2699,384,"stable");const a=experiment(train,rows);const mod=rows.map((x,i)=>i<200?x:{...x,label:(x.label+1)%3});const b=experiment(train,mod);return JSON.stringify(a.trace.slice(0,200))===JSON.stringify(b.trace.slice(0,200))&&JSON.stringify(a.trace[200].pred)===JSON.stringify(b.trace[200].pred);})());
 ck("revocation_is_prospective",runs.every(r=>r.events.filter(e=>e.kind==="REVOKE").every(e=>{const next=r.trace.find(t=>t.i>e.at&&t.speaker===e.speaker);return !next||(!next.active&&next.epoch===e.epoch+1)})));
 ck("old_predictions_retained",runs.every(r=>r.trace.every((t,i)=>t.i===i&&Number.isInteger(t.observed))));
 ck("speaker_isolation",(()=>{const a=corpus(2698,384,"stable"),b=a.map(x=>x.speaker==="JANUS"?{...x,label:(x.label+1)%3}:x);return JSON.stringify(experiment(train,a).trace.filter(x=>x.speaker==="RUBICON"))===JSON.stringify(experiment(train,b).trace.filter(x=>x.speaker==="RUBICON"));})());
 ck("stable_value",summary.stable.adaptive.brier<summary.stable.uniform.brier);
 ck("shift_improvement",summary.staggered.adaptive.brier<summary.staggered.frozen.brier);
 ck("recovery_improvement",summary.recovery.adaptive.brier<summary.recovery.frozen.brier);
 ck("null_negative_preserved",summary.null.frozen.brier>summary.null.uniform.brier);
 ck("at_least_one_revocation",summary.staggered.revokes>0&&summary.null.revokes>0);
 return {train_n:train.length,summary,checks,runs:runs.map(({trace,final,...r})=>r),trace_example:runs.find(r=>r.mode==="staggered").trace,scope:"synthetic prequential categorical forecasting; no independent exam, native speech, model weight training or claim of intelligence growth"};
}
module.exports={experiment,exam};
if(require.main===module){const r=exam();console.log(JSON.stringify(r,null,2));if(r.checks.some(x=>!x.pass))process.exitCode=1;}
