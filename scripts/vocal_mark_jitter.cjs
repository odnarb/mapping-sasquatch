// Move the center of each supplied reference independently, or move
// every center together. Each random offset is shared over target files.
// The 512 perturbations are sensitivity checks on the same utterances.
"use strict";
const weak=require("./vocal_file_labels.cjs");
const crop=require("./vocal_center_range.cjs");
const dsp=require("./vocal_pcm.cjs");
const spot=require("./vocal_word_spotting.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const tight=require("./vocal_duration_pairs.cjs");
function plans(n,count=512,seed=663009) {
  let state=seed>>>0;
  const rnd=()=>{state=(Math.imul(state,1664525)+1013904223)>>>0;return state/4294967296;};
  const result=[];
  for(const step of [0,-2,2,-5,5,-10,10])
    result.push({kind:"constant",ms:step*20,offsets:Array(n).fill(step)});
  for(const k of [2,5,10]) for(let i=0;i<count;i++)
    result.push({kind:"random",ms:k*20,offsets:Array.from({length:n},()=>Math.floor((2*k+1)*rnd())-k)});
  return result;
}
function profile(refs,centers,t,width) {
  if (refs.length!==centers.length || !refs.length || refs.length%2) throw Error("Pair count");
  return refs.map((r,i)=>{
    if(r.who===t.who) return null;
    const slices=crop.restrict(r,centers[i],width,10);
    const actualStart=Math.round((centers[i]-((width-1)*.02+.025)/2)/.02)-10;
    if(actualStart<0 || actualStart+width+20>r.data.length/24) throw Error("Jitter would clip");
    return Array.from({length:21},(_,j)=>
      weak.nearest(t.data,slices.data.subarray(j*24,(j+width)*24),width));
  });
}
function locate(profiles,offsets,width,label) {
  if(![0,1].includes(label) || profiles.length!==offsets.length) throw Error("Invalid label or offsets");
  let loss;
  for(let j=label;j<profiles.length;j+=2) {
    if(!profiles[j]) continue;
    const c=profiles[j][offsets[j]+10];
    if(!c) throw Error("Offset outside grid");
    if(!loss) loss=new Float64Array(c.length);
    for(let x=0;x<c.length;x++) loss[x]+=c[x];
  }
  if(!loss) throw Error("No external templates");
  return weak.span(weak.best(loss,false),width);
}
function summary(values) {
  const sorted=values.slice().sort((a,b)=>a-b);
  const quant=q=>sorted[Math.floor(q*(sorted.length-1))];
  return {n:values.length,mean:values.reduce((s,x)=>s+x,0)/values.length,
    low:quant(.05),med:quant(.5),high:quant(.95)};
}
function experiment(refs,centers,targets,truth,width,count=512) {
  if(targets.length!==truth.length || targets.length%2) throw Error("Target count");
  const draws=plans(refs.length,count);
  const hits=new Uint32Array(draws.length),foil=new Uint32Array(draws.length);
  targets.forEach((t,i)=>{
    const scores=profile(refs,centers,t,width);
    draws.forEach((r,j)=>{
      const a=locate(scores,r.offsets,width,0),b=locate(scores,r.offsets,width,1);
      hits[j]+=+spot.fits(i%2?b:a,truth[i]);
      foil[j]+=+spot.fits(i%2?a:b,truth[i]);
    });
  });
  const result={};
  for(const [i,d] of draws.entries()) {
    const key=d.kind+d.ms;
    const g=result[key]||(result[key]={hit:[],foil:[]});
    g.hit.push(hits[i]); g.foil.push(foil[i]);
  }
  return Object.fromEntries(Object.entries(result).map(([k,g])=>
    [k,{hits:summary(g.hit),foil:summary(g.foil)}]));
}
function run(a,b,width) {
  const get=c=>weak.compact(c.id,dsp.describe(c.x).dynamic);
  const refs=a.map(get), other=a===b?refs:b.map(get);
  return experiment(refs,a.map(x=>(x.a+x.b)/2),other,b,width);
}
module.exports={plans,profile,locate,summary,experiment,run};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const a=panel.clips(panel.pairs,read),b=panel.clips(panel.extra,read),c=tight.clips(read);
  console.log(JSON.stringify({main:run(a,b,13),secondary:run(c,c,8)}));
}
