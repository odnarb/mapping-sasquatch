// Weakly supervised localization on public speech with occurrence labels
// only at file level. No use of reference phrase times. Target times are
// hidden from the search and used only for post hoc localization scoring.
// Each reader supplies two files in a fixed label order. All reference
// readers are different from the target. This is not open-set rejection.
"use strict";
const spot=require("./vocal_word_spotting.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const dsp=require("./vocal_pcm.cjs");
const tight=require("./vocal_duration_pairs.cjs");
function compact(id,frames) {
  if (!frames.length || frames.some(x=>x.length!==24 || !x.every(Number.isFinite)))
    throw Error("Expected finite 24D vectors");
  const data=new Float64Array(Math.ceil(frames.length/2)*24);
  for(let i=0;i<frames.length;i+=2) data.set(frames[i],12*i);
  return {who:id.split("-")[0],data};
}
// For each target start, find the nearest equal-length segment anywhere
// in a reference file. Maintain rolling sums on diagonals. The ring buffer
// stores individual frame costs; only complete windows can contribute.
function nearest(x,y,width) {
  const n=x.length/24,m=y.length/24;
  if (!Number.isInteger(width) || width<1 || n<width || m<width ||
      !Number.isInteger(n) || !Number.isInteger(m)) throw Error("Invalid strip");
  const best=new Float64Array(n-width+1).fill(Infinity);
  const ring=new Float64Array(width);
  for(let shift=width-n; shift<=m-width; shift++) {
    const a=Math.max(0,-shift), b=Math.min(n,m-shift);
    let sum=0,pos=0;
    for(let i=a;i<b;i++) {
      const u=i*24,v=(i+shift)*24;
      let cost=0;
      for(let k=0;k<24;k++) { const d=x[u+k]-y[v+k]; cost+=d*d; }
      if(i-a>=width) sum-=ring[pos];
      sum+=cost;
      ring[pos]=cost;
      if(++pos===width) pos=0;
      if (i-a>=width-1) {
        const s=i-width+1;
        if(sum<best[s]) best[s]=sum;
      }
    }
  }
  return best.map(c=>Math.max(c/width,0));
}
function build(refs,target,width) {
  if (!refs.length || refs.length%2) throw Error("Need reference pairs");
  const output=[];
  const seen=new Set();
  for(let i=0;i<refs.length;i+=2) {
    const a=refs[i],b=refs[i+1];
    if (!a.who || a.who!==b.who || seen.has(a.who)) throw Error("Invalid pairing");
    seen.add(a.who);
    if (a.who===target.who) continue;
    const x=nearest(target.data,a.data,width), y=nearest(target.data,b.data,width);
    output.push({index:i/2,contrast:y.map((v,j)=>v-x[j]),a:x,b:y});
  }
  if(!output.length) throw Error("No external reference");
  return output;
}
function best(values,maximize) {
  let j=0;
  for(let i=1;i<values.length;i++)
    if(maximize ? values[i]>values[j]+1e-11 : values[i]<values[j]-1e-11) j=i;
  return j;
}
function span(j,width) {
  return {a:j*.02,b:(j+width-1)*.02+.025};
}
function search(profile,width) {
  const n=profile[0].a.length;
  const sum=k=>Float64Array.from({length:n},(_,i)=>profile.reduce((s,t)=>s+t[k][i],0));
  const c=sum("contrast"), a=sum("a"), b=sum("b");
  return {contrast:[span(best(c,true),width),span(best(c,false),width)],
    raw:[span(best(a,false),width),span(best(b,false),width)]};
}
function evaluate(profiles,truth,width) {
  if (profiles.length!==truth.length || !profiles.length || profiles.length%2)
    throw Error("Expected paired targets");
  const found=profiles.map(t=>search(t,width));
  const count=(method,tol,opposite)=>found.filter((r,i)=>
    spot.fits(r[method][(i%2)^opposite],truth[i],tol)).length;
  return {n:truth.length,found,summary:["contrast","raw"].map(method=>({
    method,hit50:count(method,50,0),hit80:count(method,80,0),
    hit120:count(method,120,0),foil:count(method,80,1)}))};
}
// Enumerate reader-level swaps. A disjoint target keeps its label. For a
// reader who also occurs among references, swap both roles together.
// Gray code updates one contrast at a time.
function flips(profiles,truth,width,count,targetReader=null) {
  if(!Number.isInteger(count) || count<2 || count>18) throw Error("Too many or few readers");
  if (profiles.length!==truth.length || (targetReader!==null && targetReader.length!==truth.length))
    throw Error("One reader index per target required");
  const totals=new Int32Array(2**count);
  profiles.forEach((p,i)=>{
    const by=new Map(p.map(t=>[t.index,t.contrast]));
    if (by.size!==p.length || p.some(t=>t.index<0 || t.index>=count))
      throw Error("Invalid template index");
    const who=targetReader===null?-1:targetReader[i];
    if(!Number.isInteger(who) || who< -1 || who>=count || by.has(who))
      throw Error("Invalid held reader identity");
    const s=new Float64Array(p[0].contrast.length);
    for (const q of p) for (let j=0;j<s.length;j++) s[j]+=q.contrast[j];
    const match=Array.from(s,(_,j)=>+spot.fits(span(j,width),truth[i]));
    for(let k=0;k<totals.length;k++) {
      const code=k^(k>>1);
      if (k) {
        const flag=k & -k;
        const v=by.get(31-Math.clz32(flag));
        const factor=code & flag ? -2 : 2;
        if (v) for(let j=0;j<s.length;j++) s[j]+=factor*v[j];
      }
      const invert=who>=0 && !!(code & (1<<who));
      totals[code]+=match[best(s,(i%2===0)!==invert)];
    }
  });
  const hist=Array(truth.length+1).fill(0);
  for (const x of totals) hist[x]++;
  return {observed:totals[0],tail:totals.filter(x=>x>=totals[0]).length,
    total:totals.length,hist};
}
function run(refs,targets,width) {
  const asFeatures=clip=>compact(clip.id,dsp.describe(clip.x).dynamic);
  const train=refs.map(asFeatures);
  const held=refs===targets ? train : targets.map(asFeatures);
  const data=held.map(t=>build(train,t,width));
  const reader=held.map(t=>train.findIndex(r=>r.who===t.who));
  const map=reader.map(i=>i<0?-1:Math.floor(i/2));
  const out={results:evaluate(data,targets,width),flips:flips(data,targets,width,train.length/2,map)};
  if(map.some(i=>i>=0))
    out.referenceOnly=flips(data,targets,width,train.length/2);
  return out;
}
module.exports={compact,nearest,build,best,span,search,evaluate,flips,run};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const a=panel.clips(panel.pairs,read), b=panel.clips(panel.extra,read);
  const c=tight.clips(read);
  console.log(JSON.stringify({main:run(a,b,13),secondary:run(c,c,8)}));
}
