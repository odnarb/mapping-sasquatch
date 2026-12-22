// Connect forced-boundary and whole-file tests with identical steps,
// feature support, reader folds and DTW costs. Clip ranking depends on
// the amount of audio offered to the search. No gate applied.
// node scripts/vocal_endpoint_ablation.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const spot=require("./vocal_word_spotting.cjs");
const panel=require("./vocal_reader_pairs.cjs");
function crop(file,limit) {
  if (!limit) return {offset:0,y:file.all};
  const n=file.all.length;
  const a=Math.round(file.a*100), b=a+file.query.length;
  if(limit==="given") return {offset:a/100,y:file.query};
  // Include 20 ms of context on each side for a comparison in which
  // every template can fit even at the maximum compression factor.
  if(limit==="padded") {
    const left=Math.max(0,a-2);
    return {offset:left/100,y:file.all.slice(left,b+2)};
  }
  if(n<limit || b-a>limit) throw Error("No equal-length view");
  const start=Math.max(0,Math.min(n-limit,Math.floor((a+b-limit)/2)));
  return {offset:start/100,y:file.all.slice(start,start+limit)};
}
function matrix(refs,targets,limit) {
  return targets.map(file=>{
    const {offset,y}=crop(file,limit);
    return refs.map(r=>{
      if(r.id.split("-")[0]===file.id.split("-")[0]) return null;
      // A normalized feature pair cannot exceed squared distance four.
      if(r.query.length>2*y.length) return {loss:4.001,ok:false,noPath:true};
      const hit=spot.locate(r.query,y);
      return {loss:hit.loss,ok:spot.fits({a:hit.a+offset,b:hit.b+offset},file)};
    });
  });
}
function compare(table) {
  const result=[];
  for(let i=0;i<table.length;i+=2) {
    const x=table[i],y=table[i+1];
    let timed=0,n=0,gain=0,choice=0,local=0;
    for(let j=0;j<x.length;j+=2) {
      if(!x[j]) continue;
      n++;
      gain+=x[j+1].loss+y[j].loss-x[j].loss-y[j+1].loss;
      timed+=+x[j].ok + +y[j+1].ok;
      choice+=+(x[j].loss<y[j].loss) + +(y[j+1].loss<x[j+1].loss);
      local+=+(x[j].ok && x[j].loss<y[j].loss) +
             +(y[j+1].ok && y[j+1].loss<x[j+1].loss);
    }
    if(!n) throw Error("No external readers");
    result.push({n:2*n,timed,choice,local,gain:gain/(2*n)});
  }
  const impossible=table.flat().filter(v=>v && v.noPath).length;
  const sum=k=>result.reduce((s,r)=>s+r[k],0);
  return {n:sum("n"), impossible, assignment:result.filter(r=>r.gain>1e-10).length,
    speakers:result.length,timed:sum("timed"),choice:sum("choice"),local:sum("local"),result};
}
module.exports={crop,matrix,compare};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const a=panel.clips(panel.pairs,read).map(spot.prepare);
  const b=panel.clips(panel.extra,read).map(spot.prepare);
  for(const limit of ["given","padded",50,100,200,null])
    console.log(JSON.stringify({limit,...compare(matrix(a,b,limit))}));
}
