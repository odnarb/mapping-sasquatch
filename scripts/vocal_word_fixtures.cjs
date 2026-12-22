// Optional offline regression on three public test fixtures distributed with
// Montreal-Forced-Aligner (copyright 2016 Montreal Corpus Tools). Keep the
// upstream license with that checkout. No fixtures or transcriptions included.
// Pinned version 3ed2d1bf89c1157fd2f78ab98d93d217b0a3cb5a.
// Node: node scripts/vocal_word_fixtures.cjs PATH_TO_MFA/tests/data
"use strict";
const dsp=require("./vocal_pcm.cjs");
const files=["acoustic_corpus","cold_corpus","cold_corpus3"];
function words(s) {
  const lines=s.replace(/\r/g,"").trim().split("\n");
  if (lines[7]!=='"IntervalTier"' || lines[8]!=='"words"' ||
      !Number.isInteger(+lines[11]) || +lines[11]<1) throw Error("Need a short words tier");
  const result=[];
  let last=0;
  for(let i=0;i<+lines[11];i++) {
    const m=12+3*i, a=+lines[m], b=+lines[m+1], token=lines[m+2];
    if (a<last || !(b>a) || !/^".*"$/.test(token)) throw Error("Invalid interval");
    last=b;
    const w=token.slice(1,-1);
    if (w) result.push({a,b,w});
  }
  return result;
}
function waveform(bytes) {
  // Fixtures have the standard 44 byte little-endian PCM header.
  const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.length);
  const get=i=>v.getUint32(i,true);
  const tag=i=>String.fromCharCode(...bytes.subarray(i,i+4));
  if (tag(0)!=="RIFF" || tag(8)!=="WAVE" || tag(12)!=="fmt " || get(16)!==16 ||
      get(4)!==bytes.length-8 || get(20)!==65537 || get(24)!==16000 ||
      get(28)!==32000 || get(32)!==1048578 || tag(36)!=="data" ||
      get(40)!==bytes.length-44 || bytes.length%2) throw Error("Need 16 kHz mono PCM16");
  // Centered windowed sinc, passband kept below the new Nyquist frequency.
  const coeff=Float64Array.from({length:63},(_,j)=>{
    const i=j-31;
    return (i===0 ? .44 : Math.sin(Math.PI*.44*i)/(Math.PI*i))*
      (.54+.46*Math.cos(Math.PI*i/31));
  });
  const scale=coeff.reduce((a,b)=>a+b,0)*32768;
  const length=get(40)/2;
  return Float64Array.from({length:Math.ceil(length/2)},(_,i)=>{
    let value=0;
    for (let j=0;j<coeff.length;j++) {
      const k=2*i+j-31;
      if (k>=0 && k<length) value+=coeff[j]*v.getInt16(44+2*k,true);
    }
    return value/scale;
  });
}
function spans(list,n) {
  if (!Number.isInteger(n) || n<=0) throw Error("Invalid phrase length");
  const out=[];
  for(let i=0;i<=list.length-n;i++) {
    const run=list.slice(i,i+n);
    if (run.slice(1).every((v,j)=>v.a-run[j].b<=.15000001)) {
      out.push({a:run[0].a,b:run[n-1].b,id:JSON.stringify(run.map(v=>v.w))});
    }
  }
  return out;
}
function put(x,span) {
  const i=Math.round(span.a*8000), j=Math.round(span.b*8000);
  if (i<0 || j>x.length || j-i<200) throw Error("Bad phrase boundary");
  return {...span, ...dsp.describe(x.subarray(i,j)),seconds:(j-i)/8000};
}
// Compute each unordered clip cost once. The local distances are symmetric.
// Reversed features are an order ablation, not re-extracted time-reversed audio.
function pair(a,b) {
  return {duration:Math.abs(Math.log(a.seconds/b.seconds)),
          static:dsp.distance(a.mfcc,b.mfcc),
          dynamic:dsp.distance(a.dynamic,b.dynamic),
          reverse:dsp.distance(a.mfcc,b.mfcc.slice().reverse())};
}
function records(groups) {
  const trials=[];
  function log(q,targets,matrix,i,j) {
    const positive=targets.some(t=>q.id===t.id);
    for(const method of ["duration","static","dynamic","reverse"]) {
      const values=matrix.map(x=>x[method]), best=Math.min(...values);
      const winners=values.filter(v=>Math.abs(v-best)<1e-12).length;
      const correct=winners===1 && targets[values.indexOf(best)].id===q.id;
      trials.push({i,j,method,positive,best,correct,tied:winners>1});
    }
  }
  for(let i=0;i<groups.length;i++) for(let j=i+1;j<groups.length;j++) {
    const a=groups[i],b=groups[j], D=a.map(s=>b.map(t=>pair(s,t)));
    a.forEach((q,k)=>log(q,b,D[k],i,j));
    b.forEach((q,k)=>log(q,a,D.map((row,h)=>({...row[k],
      reverse:dsp.distance(q.mfcc,a[h].mfcc.slice().reverse())})),j,i));
  }
  return trials;
}
function cutoff(r) {
  const absent=r.filter(x=>!x.positive).map(x=>x.best).sort((a,b)=>a-b);
  if (!absent.length) throw Error("Need absent probes");
  return absent[Math.floor(.05*absent.length)];
}
function summary(r,cut) {
  const hits=r.filter(z=>!z.tied && z.best<cut);
  return {n:r.length,present:r.filter(x=>x.positive).length,
          top:r.filter(x=>x.correct).length,ties:r.filter(x=>x.tied).length,
          accepted:hits.length,right:hits.filter(x=>x.correct).length,
          absentFA:hits.filter(x=>!x.positive).length,cut};
}
function report(data) {
  const result={};
  for (const id of ["duration","static","dynamic","reverse"]) {
    const r=data.filter(z=>z.method===id);
    const dev=r.filter(z=>!z.i||!z.j), held=r.filter(z=>z.i&&z.j);
    const cut=cutoff(dev);
    result[id]={all:summary(r,cutoff(r)),other:summary(dev,cut),sameStem:summary(held,cut)};
  }
  return result;
}
function run(read,n) {
  return records(files.map(f=>{
    const x=waveform(read("wav/"+f+".wav"));
    return spans(words(read("textgrid/"+f+".TextGrid","utf8")),n).filter(s=>Math.round(8000*s.b)-Math.round(8000*s.a)>=200).map(s=>put(x,s));
  }));
}
module.exports={files,words,waveform,spans,put,pair,records,cutoff,summary,report,run};
if(require.main===module) {
  if (process.argv.length!==3) throw Error("Pass the upstream tests/data directory");
  const path=require("node:path"), fs=require("node:fs");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  for (const n of [2,1,3,4]) console.log(JSON.stringify({n,result:report(run(read,n))}));
}
