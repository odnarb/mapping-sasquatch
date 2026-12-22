// node scripts/test_vocal_file_labels.cjs
"use strict";
const w=require("./vocal_file_labels.cjs");
const spot=require("./vocal_word_spotting.cjs");
let n=0;
function check(ok,s) { if(!ok) throw Error(s); n++; }
function raises(fn) { try{fn();}catch(e){return true;}return false; }
let seed=39737;
function random() {
  seed=(Math.imul(seed,1664525)+1013904223)>>>0;
  return seed/4294967296;
}
const f=m=>Float64Array.from({length:m*24},random);
for(let i=0;i<120;i++) {
  const m=1+i%16, k=2+i%19, width=1+i%Math.min(k,m);
  const x=f(m),y=f(k);
  const best=w.nearest(x,y,width);
  let err=0;
  for(let a=0;a<=m-width;a++) {
    let loss=Infinity;
    for(let b=0;b<=k-width;b++) {
      let cost=0;
      for(let j=0;j<24*width;j++) cost+=(x[24*a+j]-y[24*b+j])**2;
      loss=Math.min(loss,cost/width);
    }
    err=Math.max(err,Math.abs(best[a]-loss));
  }
  check(err<1e-10,"rolling minimum vs exhaustive");
}
const flat=w.compact("A-1",[f(1),f(1),f(1)]);
check(flat.data.length===48 && flat.who==="A","decimation");
check(raises(()=>w.compact("a",[[1,2]])),"wrong dimension");
check(raises(()=>w.nearest(f(4),f(3),4)),"oversize");
const refs=Array.from({length:8},(_,i)=>({who:String(i>>1),data:f(24)}));
check(raises(()=>w.build(refs.slice(1),flat,1)),"broken pairing");
check(raises(()=>w.build([refs[0],refs[2]],flat,1)),"two speakers");
for(let k=1;k<=5;k++) {
  const width=k+1;
  const truth=refs.map((_,i)=>w.span(i+1,width));
  const profiles=refs.map(r=>w.build(refs,r,width));
  check(profiles.every(p=>p.length===3),"skip target speaker");
  const fast=w.flips(profiles,truth,width,4);
  const hist=Array(truth.length+1).fill(0);
  for(let code=0;code<16;code++) {
    let right=0;
    profiles.forEach((p,i)=>{
      const s=p[0].a.map((_,j)=>p.reduce((v,t)=>
        v+(code>>t.index & 1 ? -1:1)*(t.b[j]-t.a[j]),0));
      const target=i%2===0?Math.max(...s):Math.min(...s);
      right+=+spot.fits(w.span(s.indexOf(target),width),truth[i]);
    });
    hist[right]++;
    if (!code) check(fast.observed===right,"identity ordering");
  }
  check(hist.every((x,j)=>x===fast.hist[j]),"direct flip enumeration");
  const score=w.evaluate(profiles,truth,width);
  check(score.summary[0].hit80===fast.observed,"consistent timing");
  const held=refs.map((_,i)=>i>>1);
  const joint=w.flips(profiles,truth,width,4,held);
  const counts=Array(truth.length+1).fill(0);
  for(let code=0;code<16;code++) {
    const changed=profiles.map(p=>p.map(t=>
      code & (1<<t.index) ? {index:t.index,a:t.b,b:t.a,contrast:t.contrast.map(v=>-v)} : t));
    const hits=changed.filter((p,i)=>{
      const item=w.search(p,width);
      const which=(i%2)^((code>>held[i])&1);
      return spot.fits(item.contrast[which],truth[i]);
    });
    counts[hits.length]++;
  }
  check(joint.observed===fast.observed,"identical unpermuted score");
  check(counts.every((x,i)=>x===joint.hist[i] && x%2===0),"both roles change together");
  check(raises(()=>w.flips(profiles,truth,width,4,[1])),"incomplete map");
  check(raises(()=>w.flips(profiles,truth,width,4,held.map(h=>3-h))),"reader leakage");
}
check(w.best([1,2,2],true)===1,"earliest tie");
console.log(n+" checks passed");
module.exports=n;
