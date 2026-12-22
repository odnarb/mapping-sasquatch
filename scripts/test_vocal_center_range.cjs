// node scripts/test_vocal_center_range.cjs
"use strict";
const crop=require("./vocal_center_range.cjs");
const jitter=require("./vocal_mark_jitter.cjs");
const weak=require("./vocal_file_labels.cjs");
let n=0,seed=6;
function check(ok,s) {if(!ok) throw Error(s);n++;}
function throws(fn) {try {fn();}catch(e){return true;}return false;}
const sample=(id)=>({who:String(id),data:Float64Array.from({length:96*24},()=>{
  seed=(Math.imul(seed,1664525)+1013904223)>>>0;
  return seed/4294967296;
})});
const refs=[sample(1),sample(1),sample(2),sample(2)],marks=[.56,.7,.81,.94];
const target=sample(3);
const a=crop.restrict(refs[0],.56,13,2);
check(a.data.length===17*24,"window length");
check(a.data[0]===refs[0].data[19*24],"center position");
check(throws(()=>crop.restrict(refs[0],.56,100,2)),"oversize");
check(throws(()=>crop.restrict(refs[0],.56,13,-2)),"negative");
check(throws(()=>jitter.profile(refs,[.04,.7,.8,.9],target,13)),"unsafe boundaries");
const profiles=jitter.profile(refs,marks,target,13);
for (const d of jitter.plans(4,9)) {
  const direct=refs.map((item,i)=>crop.restrict(item,marks[i]+.02*d.offsets[i],13,0));
  const expected=weak.search(weak.build(direct,target,13),13).raw;
  for(const k of [0,1]) {
    const actual=jitter.locate(profiles,d.offsets,13,k);
    check(actual.a===expected[k].a && actual.b===expected[k].b,"consistent shift");
  }
}
check(throws(()=>jitter.locate(profiles,[42,0,0,0],13,0)),"excess offset");
const data=[target,sample(3)], times=[weak.span(1,13),weak.span(20,13)];
const observed=jitter.experiment(refs,marks,data,times,13,15);
const frozen=crop.trial(refs,marks,data,times,13,0);
check(observed.constant0.hits.mean===frozen.summary[1].hit80,"nominal");
check(observed.random40.hits.n===15,"replication count");
check(JSON.stringify(observed)===JSON.stringify(jitter.experiment(refs,marks,data,times,13,15)),
  "fixed seed");
console.log(n+" checks passed");
module.exports=n;
