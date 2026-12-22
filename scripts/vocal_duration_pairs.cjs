// Post-selection sensitivity analysis. Data provenance and normalization
// follow vocal_reader_pairs.cjs. Both words and the complete span differ by
// at most 10 ms per reader. Internal word boundaries never enter the score.
// node scripts/vocal_duration_pairs.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const panel=require("./vocal_reader_pairs.cjs");
const fx=require("./vocal_word_fixtures.cjs");
const selected=[["1188-133604",33,100,8,1344],["2094-142345",32,175,53,127],["2300-131720",40,138,28,325],["5142-33396",40,173,23,259],["5639-40744",12,766,25,749],["1089-134686",15,153,16,164],["672-122797",15,82,14,152],["7176-88083",17,92,23,716]];
function clips(read) {
  const all=[];
  for (const [p,a,posA,b,posB] of selected) {
    const times=[];
    for (const [take,pos,text] of [[a,posA,"in the"],[b,posB,"on the"]]) {
      const id=p+"-"+String(take).padStart(4,"0"), who=p.split("-")[0];
      const grid=panel.parseGrid(read("librispeech_aligned/"+who+"/"+id+".TextGrid","utf8"));
      const found=panel.findPhrases(grid.words,text).filter(x=>Math.abs(x.a*100-pos)<.01);
      if (found.length!==1) throw Error("Check alignment "+id);
      const start=grid.words.findIndex(z=>z.a===found[0].a);
      const w1=grid.words[start], w2=grid.words[start+1];
      if (Math.abs(w2.a-w1.b)>1e-5) throw Error("Internal gap");
      times.push([w1.b-w1.a,w2.b-w2.a,w2.b-w1.a]);
      const x=fx.waveform(read("librispeech_test_clean/"+who+"/"+id+".wav"));
      if (Math.abs(x.length/8000-grid.seconds)>.01) throw Error("Clock mismatch");
      all.push({id,x,...found[0]});
    }
    if (times[0].some((t,i)=>Math.abs(t-times[1][i])>.01001))
      throw Error("Wrong duration match");
  }
  return all;
}
function analyze(data) {
  const full=panel.analyze(data);
  const first80=panel.analyze(data.map(v=>({...v,b:v.a+.08})));
  const last60=panel.analyze(data.map(v=>({...v,a:v.b-.06})));
  const offsets=[];
  for (const start of [-.02,0,.02]) for (const end of [-.02,0,.02]) {
    const scores=panel.analyze(data.map(v=>({...v,a:v.a+start,b:v.b+end})));
    offsets.push({start,end,dynamic:scores.dynamic});
  }
  return {full,first80,last60,offsets};
}
module.exports={selected,clips,analyze};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if (process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  console.log(JSON.stringify(analyze(clips(read))));
}
