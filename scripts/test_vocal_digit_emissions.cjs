// node scripts/test_vocal_digit_emissions.cjs
"use strict";
const assert = (ok, label) => {
  if (!ok) throw Error(label);
  count++;
};
let count=0;
const close=(x,y) => Math.abs(x-y)<1e-9;
function raises(fn) {
  try { fn(); } catch(e) { return true; }
  return false;
}
const panels=require("./vocal_digit_panels.cjs");
const model=require("./vocal_digit_emissions.cjs");
const sim=require("./vocal_digit_repeats.cjs");
const rows=Array.from({length:60},(_,i)=>Array.from({length:60},(_,j)=>
  i%10===j%10 ? 0 : 1+(i%20)/100+j%10/10000));
const rules=panels.rules(rows);
assert(close(rules["median,absolute,1"][0],1.0001),"first calibration rank");
assert(close(rules["median,absolute,2"][0],1.01),"second calibration rank");
assert(raises(()=>panels.threshold(rows,0,"one","absolute",3)),"invalid rank");
const scored=panels.score(rows,rules);
assert(scored["best,absolute,1"].closed===60,"same digits");
assert(scored["best,absolute,1"].falseAlarm===0,"strict comparison");
const output=[0,1].flatMap(panel=>Array.from({length:5},(_,repeat)=>
  ({repeat,panel,condition:"white12",own:scored})));
assert(model.run(output).length===168,"model grid");
assert(raises(()=>model.run(output.slice(1))),"reject omitted draws");
assert(raises(()=>model.run(output.map(x=>({...x,repeat:0})))),"reject duplicate draws");
assert(raises(()=>model.learned(output,"one",[0,1,2,3,4,5])),"empty data");
const eye=model.emission(0);
assert(JSON.stringify(model.learned(output))===JSON.stringify(eye),"emissions");
const pairs=model.emission(.2,true), uniform=model.emission(.2);
for (const rate of [0,.1,.4,.7,.8,.95]) {
  const observed=model.predict(pairs,rate);
  assert(observed.asymmetry===0,"reversibility");
  assert(close(model.predict(uniform,rate).gain,0),"diffuse no structure");
  assert(close(model.predict(eye,rate).switchRate,1-rate),"identity switch rate");
  const joint=model.pairs(pairs,rate);
  let err=0;
  for (let i=0;i<10;i++) for (let j=0;j<10;j++) {
    let brute=0;
    for (let a=0;a<10;a++) for (let b=0;b<10;b++)
      brute+=.1*pairs[a][i]*pairs[b][j]*(a===b ? rate : (1-rate)/9);
    err=Math.max(err,Math.abs(joint[i][j]-brute));
  }
  assert(err<1e-12,"direct enumeration of hidden states");
}
assert(close(model.predict(pairs,.1).gain,0),"independent latent draws");
assert(close(model.predict(pairs,.8).gain,1.01321947301557),"paired errors");
assert(close(model.predict(model.diffuse(pairs),.8).gain,0),"same accuracy");
const same=pairs.map(()=>Array.from({length:10},(_,x)=>(x+1)/55));
assert(close(model.predict(same,.7).gain,0),"independent asymmetric observation");
assert(raises(()=>model.pairs(eye,2)),"invalid repeat probability");
assert(raises(()=>model.predict(eye,1)),"constant label");
assert(raises(()=>model.pairs([...eye.slice(1),Array(10).fill(1)],.5)),"invalid row");
const emit=sim.sampling(eye);
assert(emit(8,0)===8 && emit(8,.999)===8,"categorical boundaries");
const draws=sim.sample(emit,.8,sim.rng(901),[28,200,1000]);
draws.forEach((table,i) => {
  assert(table.every((r,j)=>r[j]===0),"switches only");
  assert(table.flat().reduce((a,b)=>a+b,0)===[28,200,1000][i],"snapshot");
});
const t=sim.trial(pairs,pairs,.8,128,901);
assert(t[2].mean>.8 && t[2].positive===128,"paired simulation");
assert(JSON.stringify(t)===JSON.stringify(sim.trial(pairs,pairs,.8,128,901)),"seed replay");
assert(raises(()=>sim.sample(emit,.8,sim.rng(3),[5,4])),"bad size");
assert(sim.experiment(output,2).out.length===32,"replication grid");
scored["median,absolute,2"].folds[0].choices[2]=-1;
assert(raises(()=>model.learned(output)),"unresolved tie");
console.log(count+" checks passed");
module.exports=count;
