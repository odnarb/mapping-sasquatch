// Subsequence search on the panel defined in vocal_reader_pairs.cjs.
// node scripts/vocal_word_spotting.cjs PATH_TO_ALIGNED_LIBRISPEECH
// Reader identity is used for exclusions only. A query carries supplied
// endpoints. Target search sees only acoustics and returns one best span.
// Duration is limited by DTW steps. Costs are per reference frame.
"use strict";
const panel=require("./vocal_reader_pairs.cjs");
const dsp=require("./vocal_pcm.cjs");

function prepare(clip) {
  const all=dsp.describe(clip.x).dynamic;
  const first=Math.round(clip.a*100);
  const last=Math.floor((clip.b*8000-200)/80+1e-6)+1;
  if (first<0 || last>all.length || last-first<2) throw Error("Invalid reference");
  return {id:clip.id,all,query:all.slice(first,last),a:clip.a,b:clip.b};
}

function profile(x,y) {
  const n=x.length,m=y.length;
  if (!n || !m || n>2*m) throw Error("No possible path");
  const dim=x[0].length;
  if (!dim || !x.every(r=>r.length===dim) || !y.every(r=>r.length===dim))
    throw Error("Feature shape mismatch");
  const zeros=()=>new Float64Array(m+1);
  const start=()=>new Int32Array(m+1);
  let pp=zeros(),prev=zeros(),curr=zeros(),cost=zeros(),before=zeros();
  let spp=start(),sp=Int32Array.from({length:m+1},(_,j)=>j),sc=start();
  pp.fill(Infinity);
  for (let i=0;i<n;i++) {
    curr[0]=Infinity;
    for (let j=1;j<=m;j++) {
      const a=x[i],b=y[j-1];
      let d=0;
      for(let k=0;k<dim;k++) {const v=a[k]-b[k]; d+=v*v;}
      cost[j]=d;
      let best=prev[j-1]+d, s=sp[j-1];
      if(j>1) {
        const z=prev[j-2]+.5*(d+cost[j-1]);
        if(z<best) { best=z; s=sp[j-2]; }
      }
      if(i>0) {
        const z=pp[j-1]+d+before[j];
        if(z<best) { best=z; s=spp[j-1]; }
      }
      curr[j]=best; sc[j]=s;
    }
    [pp,prev,curr]=[prev,curr,pp];
    [spp,sp,sc]=[sp,sc,spp];
    [before,cost]=[cost,before];
  }
  return {start:sp.subarray(1),loss:prev.subarray(1).map(v=>v/n)};
}
function locate(x,y) {
  const {start,loss}=profile(x,y);
  let end=0;
  for(let j=1;j<loss.length;j++) if(loss[j]<loss[end]) end=j;
  if (!Number.isFinite(loss[end])) throw Error("Invalid features or alignment");
  return {a:start[end]/100,b:end/100+.025,loss:loss[end]};
}

function fits(hit,truth,ms=80) {
  const intersection=Math.max(0,Math.min(hit.b,truth.b)-Math.max(hit.a,truth.a));
  const union=Math.max(hit.b,truth.b)-Math.min(hit.a,truth.a);
  return intersection>=.5*union-1e-10 &&
    Math.max(Math.abs(hit.a-truth.a),Math.abs(hit.b-truth.b))<=ms/1000+1e-10;
}

function trials(refs,targets,rule=locate) {
  const out=[];
  for(let i=0;i<refs.length;i++) {
    const ref=refs[i];
    for(let j=0;j<targets.length;j++) {
      const t=targets[j];
      if (ref.id.split("-")[0]===t.id.split("-")[0]) continue;
      const h=rule(ref.query,t.all);
      const positive=i%2===j%2;
      out.push({source:i,target:j,positive,frames:t.all.length,loss:h.loss,
        a:h.a,b:h.b,deltaA:h.a-t.a,deltaB:h.b-t.b,
        near50:fits(h,t,50),near80:fits(h,t,80),near120:fits(h,t,120)});
    }
  }
  return out;
}
function gate(rows) {
  const values=rows.filter(r=>!r.positive).map(r=>r.loss).sort((a,b)=>a-b);
  const rank=Math.floor((values.length+1)*.05);
  if(rank<1) throw Error("Too few calibration searches");
  return values[rank-1];
}
function report(rows,cut) {
  const yes=rows.filter(r=>r.positive), no=rows.filter(r=>!r.positive);
  const pass=r=>r.loss<cut;
  const accepted=yes.filter(pass);
  return {present:yes.length,absent:no.length,cut,
    near50:yes.filter(r=>r.near50).length,near80:yes.filter(r=>r.near80).length,
    near120:yes.filter(r=>r.near120).length,
    nearFoil:no.filter(r=>r.near80).length,
    acceptedRight:accepted.filter(r=>r.near80).length,
    acceptedWrong:accepted.filter(r=>!r.near80).length,
    falseAlarm:no.filter(pass).length};
}
function byTarget(rows,cut) {
  const ids=[...new Set(rows.map(r=>r.target))].sort((a,b)=>a-b);
  return ids.map(j=>report(rows.filter(r=>r.target===j),cut));
}
function run(refs,other) {
  const dev=trials(refs,refs);
  const cut=gate(dev);
  const held=trials(refs,other);
  return {dev:report(dev,cut),test:report(held,cut),byTarget:byTarget(held,cut)};
}
module.exports={prepare,profile,locate,fits,trials,gate,report,byTarget,run};
if (require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if (process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const load=pairs=>panel.clips(pairs,read).map(prepare);
  console.log(JSON.stringify(run(load(panel.pairs),load(panel.extra))));
}
