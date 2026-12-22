// node scripts/test_vocal_shared_input.cjs
"use strict";
const paths=require("./vocal_shared_input.cjs");
const guard=require("./vocal_guarded_reuse.cjs");
let n=0,seed=725;
function check(ok,m) {if(!ok)throw Error(m);n++;}
const stream=()=>Float64Array.from({length:8000},()=>{
  seed=(Math.imul(seed,1664525)+1013904223)>>>0;
  return seed/4294967296-.5;
});
const x=stream(),z=stream();
const ss=v=>v.reduce((a,b)=>a+b*b,0);
for(const s of [6,12,20,30]) {
  const a=paths.noise(x,s,36);
  const residual=a.map((v,i)=>v-x[i]);
  check(Math.abs(10*Math.log10(ss(x)/ss(residual))-s)<1e-8,"noise level");
  check(a.every((v,i)=>v!==x[i]),"changed inputs");
  const [u,v]=paths.calibrate(x,z,"snr"+s,36);
  check(u.some((t,i)=>i<7900 && t!==v[i+64]),"different draws");
}
const [u,v]=paths.calibrate(x,z,"noisyCopy",36);
check(u.subarray(0,7900).every((t,i)=>v[i+64]===t),"same noise");
const [a,b]=paths.calibrate(x,z,"interruption",36);
const altered=Array.from(a,(s,i)=>+(i<7936&&b[i+64]!==s));
check(altered.reduce((s,t)=>s+t,0)===1200,"five interruptions");
const test=guard.verify(a,b,{a:400,b:400});
check(test.pass,"score misses gap");
for (const r of test.scores)
  check(!altered.slice(...r.left).some(Boolean),"disjoint");
const [m1,m2]=paths.calibrate(x,z,"omitted",36);
const short=guard.verify(m1,m2,{a:400,b:400});
const orig=guard.verify(x,paths.delay(x),{a:400,b:400});
check(JSON.stringify(short)===JSON.stringify(orig),"untouched samples");
check(m2.some((v,i)=>i>64 && v!==x[i-64]),"actual interruption");
const [c,d]=paths.calibrate(x,z,"blocksInverted",36);
const signs=guard.verify(c,d,{a:400,b:400}).scores.map(q=>Math.sign(q.r));
check(signs.join()==="1,-1,1,-1,1","polarity");
const files=Array.from({length:4},(_,i)=>({id:String(i)+"-fixture",x:stream()}));
const totals=paths.experiment(files);
for(const v of Object.values(totals))
  check(v.n===4 && v.strict<=v.three && v.three<=v.raw,"same arms");
check(totals.unrelated.raw===0,"no match");
check(totals.interruption.strict===4 && totals.blocksInverted.mixedSign===4,"false continuity");
check(totals.common.strict===4,"shared interference");
console.log(n+" checks passed");
module.exports=n;
