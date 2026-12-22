// node scripts/test_vocal_noisy_cuts.cjs
"use strict";
const {conditions,compare,run}=require("./vocal_noisy_cuts.cjs");
let n=0,state=184;
function check(v,m) {if(!v) throw Error(m);n++;}
function raises(f) {try {f();return false;} catch {return true;}}
const data=()=>Float64Array.from({length:8000},()=>{
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return state/4294967296-.5;
});
const x=data(),z=data();
for(const len of [6,30]) {
  const p=conditions(x,z,7,40,len);
  let changed=0,worst=0;
  for(let i=0;i<8000;i++) {
    const delta=p.edited[i]-p.original[i];
    if(delta!==0) changed++;
    const expected=p.cuts.some(([a,b])=>a<=i-400&&i-400<b)?z[i-64]-x[i-64]:0;
    worst=Math.max(worst,Math.abs(delta-expected));
  }
  check(worst<1e-12 && changed===5*len*8,"only foreground changes");
  const high=compare(p);
  check(high.windows===5 && high.edited===5 && high.allFiveOnly===1,"find sites");
  check(high.intactAny===0 && high.newHit===5,"paired control");
  const same=compare({...p,edited:p.original});
  check(same.newHit===0 && same.lostHit===0 && !same.editedAny,"counterfactual");
  check(!compare({...p,left:new Float64Array(8000)}),"silent omitted");
}
for(const len of [5,-1,0,32]) check(raises(()=>conditions(x,z,1,30,len)),"bad length");
check(raises(()=>conditions(x,x,1,30,6)),"identical source");
const items=Array.from({length:4},(_,i)=>({id:i+"-fixture",x:data()}));
const rows=run(items);
check(rows.length===10 && JSON.stringify(rows)===JSON.stringify(run(items)),"replicable");
for(const r of rows) {
  check(r.pairs===4 && !r.missing && r.windows===20,"totals");
  check(r.intact+r.newHit-r.lostHit===r.edited,"paired accounting");
  check(r.allFiveOnly<=r.allFive && r.allFive<=r.editedAny,"subset");
}
check(raises(()=>run([items[0]])),"reader guard");
console.log(n+" checks passed");
module.exports=n;
