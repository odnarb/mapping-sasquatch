// node scripts/test_vocal_residual_floor.cjs
"use strict";
const {conditions}=require("./vocal_noisy_cuts.cjs");
const {screen,score,run}=require("./vocal_residual_floor.cjs");
const {delay}=require("./vocal_shared_input.cjs");
let n=0,state=541;
function check(v,m) {if(!v)throw Error(m);n++;}
const data=()=>Float64Array.from({length:8000},()=>{
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return state/4294967296-.5;
});
const x=data(),z=data(),y=delay(x);
check(screen(x,y).flags.length===0 && screen(x,y).scale===0,"exact");
const bad=y.slice();bad[568]=NaN;
check(!screen(x,bad),"invalid");
for(const i of [0,6479]) {
  const isolated=y.slice();
  isolated[400+i]=100;
  check(screen(x,isolated).flags.some(([a,b])=>i>=a&&i<b),"endpoints");
}
for(const len of [6,30]) {
  const p=conditions(x,z,123,40,len);
  const r=score(p);
  check(r.anyIntact===0 && r.only===1 && r.editedHits===5,"localized");
  const same=score({...p,edited:p.original});
  check(!same.editedHits && !same.outside,"identical");
  const a=screen(p.left,p.edited);
  const b=screen(p.left.map(v=>v*3),p.edited.map(v=>v*-2));
  check(Math.abs(a.scale*2-b.scale)<1e-10,"absolute noise");
  check(JSON.stringify(a.flags)===JSON.stringify(b.flags),"gain invariance");
}
const items=Array.from({length:4},(_,i)=>({id:i+"-fixture",x:data()}));
const rows=run(items);
check(rows.length===10,"grid");
for(const r of rows) {
  check(r.pairs===4 && r.sites===20 && r.missing===0,"complete");
  check(r.all<=r.anyEdited && r.only<=r.all && r.only+r.outside<=r.pairs,"subset");
  check(r.intactHits<=r.sites && r.editedHits<=r.sites,"site bound");
}
let blocked=false;
try {run([items[0]]);} catch {blocked=true;}
check(blocked,"readers");
console.log(n+" checks passed");
module.exports=n;
