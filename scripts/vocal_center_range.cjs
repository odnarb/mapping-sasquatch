// Reference timing ablation for vocal_file_labels.cjs. Only the centers
// of training occurrences are supplied. Target search spans the entire clip.
// Each step in the reference search is 20 ms. No time warping.
"use strict";
const weak=require("./vocal_file_labels.cjs");
const dsp=require("./vocal_pcm.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const tight=require("./vocal_duration_pairs.cjs");
function restrict(item,mark,width,radius) {
  if (!Number.isInteger(width) || width<=0 || !Number.isInteger(radius) || radius<0)
    throw Error("Bad support");
  const total=width+2*radius;
  if (total>item.data.length/24) throw Error("Not enough audio");
  const seconds=(width-1)*.02+.025;
  const j=Math.round((mark-seconds/2)/.02);
  const start=Math.min(item.data.length/24-total,Math.max(0,j-radius));
  return {who:item.who,data:item.data.subarray(24*start,24*(start+total))};
}
function trial(files,marks,targets,truth,width,radius) {
  if (marks.length!==files.length || !marks.every(Number.isFinite))
    throw Error("Need a center for every reference");
  const refs=files.map((r,i)=>restrict(r,marks[i],width,radius));
  const data=targets.map(t=>weak.build(refs,t,width));
  const scores=weak.evaluate(data,truth,width);
  return {radius,summary:scores.summary,found:scores.found};
}
function run(a,b,width) {
  const compact=c=>weak.compact(c.id,dsp.describe(c.x).dynamic);
  const refs=a.map(compact), targets=a===b?refs:b.map(compact);
  const marks=a.map(c=>(c.a+c.b)/2);
  return [0,2,5,10,20,40].map(r=>trial(refs,marks,targets,b,width,r));
}
module.exports={restrict,trial,run};
if(require.main===module) {
  const fs=require("node:fs"),path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const a=panel.clips(panel.pairs,read),b=panel.clips(panel.extra,read),c=tight.clips(read);
  console.log(JSON.stringify({main:run(a,b,13),secondary:run(c,c,8)}));
}
