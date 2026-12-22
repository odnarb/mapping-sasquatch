// node scripts/test_vocal_word_profiles.cjs
"use strict";
const spot=require("./vocal_word_spotting.cjs");
const scale=require("./vocal_template_calibration.cjs");
const bag=require("./vocal_word_ensemble.cjs");
const bridge=require("./vocal_endpoint_ablation.cjs");
const mask=require("./vocal_phrase_removal.cjs");
const long=require("./vocal_long_phrases.cjs");
let n=0;
function check(ok,msg) { if(!ok) throw Error(msg); n++; }
function raises(fn) { try {fn();} catch(e) {return true;} return false; }
check(scale.median([5,1,3])===3,"odd median");
check(scale.median([5,1,2,4])===3,"even median");
check(raises(()=>scale.median([])),"empty median");
const rows=[0,1,2,3].flatMap(j=>[0,1].map(i=>({
  source:0,target:2*j+i,positive:i===0,loss:10*j+i})));
const a=scale.standardize(rows,[rows[2]],true,"center")[0];
check(a.loss===-11,"paired reader excluded");
check(scale.standardize(rows,[rows[2]],false,"center")[0].loss===-6,"external reader");
check(raises(()=>scale.standardize(rows,[rows[2]],false,"bad")),"invalid rule");
const query=[[1],[2],[3]], stream=[[2],[1],[2],[3],[7],[6]];
const p=spot.profile(query,stream);
check(p.start.length===6 && p.loss.length===6 && p.loss[3]===0 && p.start[3]===1,"profile");
check(p.loss[0]===Infinity,"unreachable end");
const input=[{id:"1-a",query},{id:"1-b",query:[[3],[7],[6]]},
             {id:"2-a",query},{id:"2-b",query:[[3],[7],[6]]}];
const target={id:"1-A",all:stream,a:.01,b:.055,query};
const group=bag.profiles(input,target);
check(group[0].length===1 && group[1].length===1,"exclude speaker");
const w=bag.search(group);
check(w.mean[0].a===.01 && w.mean[1].a===.03,"two class times");
check(w.nearest[0].loss===0 && w.margin[0].loss<0,"scores");
check(raises(()=>bag.search([group[0],[]])),"unbalanced");
check(long.ensemble([p,p]).loss===0,"pooled minimum");
check(raises(()=>long.ensemble([])),"empty group");
check(bridge.crop(target,"given").y.length===3,"known interval");
check(bridge.crop(target,"padded").y.length===6,"context");
check(bridge.crop(target,4).y.length===4,"bounded context");
check(raises(()=>bridge.crop(target,2)),"short context");
const truth=[{...target,all:[[2],[1],[2],[3],[1],[1]]},
  {...target,id:"1-B",all:[[7],[7],[7],[3],[7],[6]],a:.03,b:.075,query:input[1].query}];
const both=bridge.compare(bridge.matrix(input,truth,null));
check(both.n===2 && both.timed===2 && both.assignment===1 && both.local===2,"assignment");
check(bridge.matrix([{id:"3-a",query:Array(13).fill([1])}],truth,null)[0][0].noPath,
      "impossible compression");
const fake={id:"3-a",all:Array.from({length:200},(_,i)=>[i]),a:.8,b:1.2};
const parts=mask.pieces(fake,.05);
check(parts.length===2 && parts[0].end===71 && parts[1].start===128,"guard support");
check(mask.retained(fake,.05,0).every(q=>q.every((v,i)=>!i || v[0]===q[i-1][0]+1)),
      "never stitch gaps");
check(mask.retained(fake,.05,50)[0][0][0]>=128,"longer flank");
check(raises(()=>mask.retained(fake,.05,80)),"cannot match length");
check(raises(()=>mask.pieces(fake,-.1)),"guard negative");
const t=mask.run(input,[fake,{...fake,id:"3-b"}],.05,30);
check(t.n===4 && t.assignment===0,"matched null");
let x=441;
function signal(size) {
  return Array.from({length:size},()=>[(x=(1664525*x+1013904223)>>>0)/4294967296]);
}
for(let i=0;i<144;i++) {
  const q=signal(3+i%6), y=signal(12+i%21);
  const direct=spot.locate(q,y), profile=spot.profile(q,y);
  const m=long.ensemble([profile]);
  check(direct.loss===m.loss && direct.a===m.a && direct.b===m.b,"profile round trip");
  const r=bag.search([[profile],[profile]]);
  check(r.mean[0].a===direct.a && r.mean[0].loss===direct.loss,"pooled");
}
console.log(n+" checks passed");
module.exports=n;
