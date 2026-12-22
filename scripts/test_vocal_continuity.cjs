// node scripts/test_vocal_continuity.cjs
"use strict";
const {residual,run,labels}=require("./vocal_continuity.cjs");
const {delay,calibrate}=require("./vocal_shared_input.cjs");
const {overlap}=require("./vocal_guarded_reuse.cjs");
let n=0,seed=157;
const check=(v,m)=>{if(!v) throw Error(m);n++;};
const data=()=>Float64Array.from({length:8000},()=>{
  seed=(Math.imul(seed,1664525)+1013904223)>>>0;
  return seed/4294967296-.5;
});
function raises(f) {try {f();return false;} catch {return true;}}
const map={intercept:64,slope:1};
const x=data(),z=data(),y=delay(x);
const r=residual(x,y,map);
check(r.max===0 && r.gain===1 && r.relativeEnergy===0,"true lag");
for(const gain of [.15,-.37,-1,2.5]) {
  const g=residual(x,y.map(v=>v*gain),map);
  check(Math.abs(g.gain-gain)<1e-12,"level");
  check(g.flags.length===0 && g.relativeEnergy<1e-24,"constant polarity");
}
for(const kind of ["omitted","interruption"]) {
  const [a,b]=calibrate(x,z,kind,4);
  const cuts=Array.from({length:5},(_,i)=>{
    const j=64+1360*i;
    return kind==="omitted"?[j+472,j+520]:[j+288,j+528];
  });
  const f=residual(a,b,map).flags;
  for(const c of cuts) check(f.some(q=>overlap(c,q)),"local cut");
  check(f.every(q=>cuts.some(c=>overlap(c,q))),"outside");
}
for(const i of [0,31,32,1585,6464,6479]) {
  const t=y.slice();
  t[i+400]=10;
  check(residual(x,t,map).flags.some(([a,b])=>i>=a && i<b),"including endpoints");
}
const outside=y.slice();
outside[399]=outside[6880]=NaN;
check(residual(x,outside,map).relativeEnergy===0,"half-open");
for(const v of [Infinity,NaN,-Infinity]) {
  const a=x.slice(),b=y.slice();
  a[873]=b[935]=v;
  check(!residual(a,y,map) && !residual(x,b,map),"invalid gap");
  check(!residual(x,y,{slope:v,intercept:0}),"invalid slope");
}
for(const m of [null,{slope:1,intercept:401},{slope:1,intercept:-1300},
  {slope:0,intercept:0},{slope:1,intercept:NaN}])
  check(!residual(x,y,m),"invalid mapping");
check(!residual(new Float64Array(8000),y,map),"silent");
check(raises(()=>residual(x,x,map)),"same array");
check(raises(()=>residual(x,y.slice(1),map)),"size");
const a=Array.from({length:4},(_,i)=>({x:data(),id:i+"-fixture"}));
const t=run(a);
for(const k of labels) {
  check(t[k].n===4 && t[k].flags<=t[k].measured,"denominator");
  check(t[k].measured===t[k].strict,"measurable");
}
check(t.clean.flags===0 && t.noisyCopy.flags===0 && t.gain.flags===0,"intact controls");
check(t.omitted.hitFive===4 && t.interruption.hitFive===4,"all gaps");
check(t.unrelated.known===0 && t.unrelated.strict===0,"no relation");
check(raises(()=>run([a[0]])),"readers");
check(raises(()=>run(a,["bogus"])),"unknown");
console.log(n+" checks passed");
module.exports=n;
