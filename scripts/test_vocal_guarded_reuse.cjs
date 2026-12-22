// node scripts/test_vocal_guarded_reuse.cjs
"use strict";
const g=require("./vocal_guarded_reuse.cjs");
const controls=require("./vocal_reuse_calibration.cjs");
let n=0, state=871;
function check(ok,s) {if(!ok) throw Error(s);n++;}
function raises(f) {try{f();}catch(e){return true;}return false;}
function noise(size) {
  return Float64Array.from({length:size},()=>{
    state=(Math.imul(1664525,state)+1013904223)>>>0;
    return state/4294967296-.5;
  });
}
check(!g.overlap([0,5],[5,8]) && g.overlap([3,6],[5,8]),"half-open");
check(g.interp([2,3,5],1.5)===4,"linear interpolation");
check(raises(()=>g.interp([2],0)),"no padding");
check(g.correlation([1,1,1],[2,2,2])===0,"no variance");
check(g.correlation([1,2,3],[3,2,1])===-1,"sign");
check(g.fit([{center:0,offset:1},{center:200,offset:2}]).slope===1.005,"drift");
check(raises(()=>g.fit([{center:0,offset:1}])),"too few fits");
check(raises(()=>g.fit([{center:0,offset:1},{center:0,offset:1}])),"equal times");
const x=noise(8000);
const opts={a:400,b:400};
for(const c of ["aligned","gain","plus2","minus2","plus5","minus5","speed"]) {
  const y=controls.probe(x,c,781);
  const config={...opts,ratio:c==="speed"?.9907/1.002:1};
  const r=g.verify(x,y,config);
  check(r.status==="supported",c+" "+r.status);
  for(const fit of r.fits) for(const score of r.scores) {
    check(!g.overlap(fit.left,score.left) && !g.overlap(fit.right,score.right),"fit/score guard");
  }
  for(const which of ["left","right"]) {
    const xx=x.slice(),yy=y.slice();
    for(const v of r.scores) (which==="left"?xx:yy).fill(0,...v[which]);
    const z=g.verify(xx,yy,config);
    check(!z.pass && JSON.stringify(z.model)===JSON.stringify(r.model),"holdout erased");
  }
  const left=r.scores[1].left;
  check(g.verify(x,y,{...config,masksA:[[left[1]-1,left[1]]]}).status==="excluded",
    "source masked interpolation");
  const right=r.scores[4].right;
  check(g.verify(x,y,{...config,masksB:[[right[0],right[0]+1]]}).status==="excluded",
    "target score mask");
  check(g.verify(x,y,{...config,masksB:[[right[1],right[1]+1]]}).status==="supported",
    "target half-open boundary");
}
check(g.verify(x,x,opts).status==="excluded","self overlap");
check(g.verify(x,x.slice(),{...opts,same:true}).status==="excluded","declared shared clock");
check(g.verify(x,noise(8000),opts).pass!==true,"unrelated");
check(g.verify(x,new Float64Array(8000),opts).status==="excluded","silence");
check(g.verify(x,x.slice(),{a:400,b:2}).status==="excluded","file start");
check(g.verify(x,x.slice(),{a:2500,b:400}).status==="excluded","file end");
check(raises(()=>g.verify(x,x.slice(),{...opts,masksA:[[3,2]]})),"negative interval");
check(raises(()=>g.verify(x,x,{...opts,same:false})),"cannot ignore shared buffer");
check(raises(()=>g.verify(x,x.subarray(1),opts)),"ambiguous view origins");
check(raises(()=>g.verify(x,x.slice(),{...opts,ratio:2})),"bad ratio");
const valid=g.verify(x,x.slice(),opts);
for(const [side,idx] of [["left",0],["right",1]]) {
  for(const r of [...valid.fits,...valid.scores]) {
    for(const location of [r[side][0],r[side][1]-1]) {
      for(const v of [NaN,Infinity,-Infinity]) {
        const inputs=[x.slice(),x.slice()];
        inputs[idx][location]=v;
        check(g.verify(inputs[0],inputs[1],opts).status==="excluded","invalid raw support");
      }
    }
  }
}
const bad=x.slice();
bad[919]=NaN;
check(g.verify(x,bad,opts).reason==="invalid registration samples","invalid rival lag");
bad[919]=x[919]; bad[0]=NaN;
check(g.verify(x,bad,opts).status==="supported","irrelevant sample");
const base=noise(16000);
const z=controls.trials([base,noise(16000)],["periodic","toneCopy","aligned","adjacent"]);
check(z.periodic.ambiguous===4 && z.toneCopy.ambiguous===4,"periodic ambiguity");
check(!z.adjacent.pass && z.aligned.supported===4,"matched and adjacent");
const sr=44100,a=2205,b=2205;
const h=noise(sr), r=g.verify(h,h.slice(),{a,b,sr});
check(r.status==="supported","native clock");
for (const v of r.fits) for(const w of r.scores)
  check(!g.overlap(v.left,w.left) && !g.overlap(v.right,w.right),"raw support");
console.log(n+" checks passed");
module.exports=n;
