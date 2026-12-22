// Recalibrate a single-template search on the same reader panel.
// Uses the 13 (or 12 when one target reader is excluded) calibration
// absences for each template. Does not alter or improve hit locations.
"use strict";
const spot=require("./vocal_word_spotting.cjs");
const panel=require("./vocal_reader_pairs.cjs");
function median(xs) {
  const y=xs.slice().sort((a,b)=>a-b);
  if(!y.length || !y.every(Number.isFinite)) throw Error("Need finite scores");
  return (y[Math.floor((y.length-1)/2)]+y[Math.floor(y.length/2)])/2;
}
function standardize(cal,test,exclude,rule) {
  if(!["mad","sd","center"].includes(rule)) throw Error("Unknown normalization");
  return test.map(t=>{
    const xs=cal.filter(c=>c.source===t.source && !c.positive &&
      (!exclude || Math.floor(t.target/2)!==Math.floor(c.target/2))).map(r=>r.loss);
    if(xs.length<3) throw Error("Need multiple absent searches");
    const mean=xs.reduce((s,v)=>s+v,0)/xs.length;
    const mid=median(xs);
    const center=rule==="sd" ? mean : mid;
    const scale=rule==="sd" ? Math.sqrt(xs.reduce((s,x)=>s+(x-mean)**2,0)/(xs.length-1)) :
      rule==="mad" ? median(xs.map(x=>Math.abs(x-mid))) : 1;
    if(scale<1e-10) throw Error("Cannot normalize a constant scale");
    return {...t,loss:(t.loss-center)/scale};
  });
}
function score(dev,held) {
  const output={};
  for(const k of ["none","mad","sd","center"]) {
    const d=k==="none"?dev:standardize(dev,dev,true,k);
    const t=k==="none"?held:standardize(dev,held,false,k);
    const cut=spot.gate(d);
    const sources=t.filter(r=>r.positive && r.loss<cut).map(r=>r.source);
    output[k]={dev:spot.report(d,cut),test:spot.report(t,cut),sources};
  }
  return output;
}
module.exports={median,standardize,score};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const base=panel.clips(panel.pairs,read).map(spot.prepare);
  const other=panel.clips(panel.extra,read).map(spot.prepare);
  console.log(JSON.stringify(score(spot.trials(base,base),spot.trials(base,other))));
}
