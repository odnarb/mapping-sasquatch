// node scripts/test_vocal_guard_transfer.cjs
"use strict";
const test=require("./vocal_guard_transfer.cjs");
let n=0;
function check(ok,msg) {if(!ok) throw Error(msg);n++;}
function example(bits,edge=false,pass=true) {
  return {status:bits===31 && !edge && pass ? "supported" : "ambiguous",pass,
    fits:Array.from({length:5},(_,i)=>({edge:edge && i===2,margin:(bits>>i)&1 ? .05 : .02}))};
}
for(let mask=0;mask<32;mask++) {
  const a=test.decisions(example(mask)),b=test.decisions(example(mask,true));
  const c=test.decisions(example(mask,false,false));
  check(a.strict===+(mask===31),"strict");
  check(a.three===+(mask.toString(2).split("1").length>=4),"at least three");
  check(a.ends===+!!((mask&3)&&(mask&24)),"spread");
  check(b.three+b.ends===0 && c.three+c.ends===0,"edge or failure");
}
check(test.decisions({status:"excluded"}).excluded===1,"excluded");
let state=91064;
const signals=Array.from({length:4},()=>({x:Float64Array.from({length:16000},()=>{
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return state/4294967296-.5;
})}));
const a=test.run(signals);
for(const row of Object.values(a)) {
  check(row.n===8 && row.files.length===4,"all blocks");
  check(row.strict<=row.three && row.strict<=row.ends && row.three<=row.raw,"nested");
}
check(a.adjacent.raw===0 && a.unrelated.raw===0,"nulls");
check(a.closeTone.ambiguous===8,"tones");
check(a.aligned.strict===8 && a.echo.strict===8,"broadband");
check(a.shared20.raw===0 && a.shared80.raw===8,"component power");
console.log(n+" checks passed");
module.exports=n;
