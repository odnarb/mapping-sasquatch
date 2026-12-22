// Does a paired assignment actually depend on the labelled event?
// Never concatenate audio across an exclusion. A 25 ms window plus two
// delta frames on each side and a 31 sample half-filter at 16 kHz gives
// raw support [frame*10-21.9375, frame*10+46.9375) in ms.
// node scripts/vocal_phrase_removal.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const spot=require("./vocal_word_spotting.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const bridge=require("./vocal_endpoint_ablation.cjs");
function pieces(file,guard=.05) {
  if (!(guard>=0 && Number.isFinite(guard))) throw Error("Bad guard");
  const safe=[];
  for(let i=0;i<file.all.length;i++) {
    const t=i/100;
    if (t+.0469375>file.a-guard && t-.0219375<file.b+guard) continue;
    const prev=safe[safe.length-1];
    if (!prev || prev.end!==i) safe.push({start:i,end:i+1});
    else prev.end++;
  }
  return safe;
}
function retained(file,guard,window) {
  const allowed=pieces(file,guard);
  if(!window) return allowed.map(s=>file.all.slice(s.start,s.end));
  // Choose the longest safe span. Compare a fixed length centered there.
  const best=allowed.sort((a,b)=>b.end-b.start-a.end+a.start)[0];
  if (!best || best.end-best.start<window) throw Error("No matched block");
  const start=Math.floor((best.start+best.end-window)/2);
  return [file.all.slice(start,start+window)];
}
function run(refs,targets,guard=.05,window=0) {
  const table=targets.map(file=>{
    const blocks=retained(file,guard,window);
    return refs.map(r=>{
      if (r.id.split("-")[0]===file.id.split("-")[0]) return null;
      let best=Infinity;
      for(const block of blocks) {
        if(block.length*2>=r.query.length) best=Math.min(best,spot.locate(r.query,block).loss);
      }
      if (!Number.isFinite(best)) throw Error("Insufficient retained context");
      return {loss:best,ok:false};
    });
  });
  const res=bridge.compare(table);
  return {guard,window,pairs:res.speakers,assignment:res.assignment,
    chosen:res.choice,n:res.n,margins:res.result.map(x=>x.gain)};
}
module.exports={pieces,retained,run};
if (require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const a=panel.clips(panel.pairs,read).map(spot.prepare);
  const b=panel.clips(panel.extra,read).map(spot.prepare);
  for(const [g,n] of [[.05,0],[.05,100],[.25,0],[.25,100]])
    console.log(JSON.stringify(run(a,b,g,n)));
}
