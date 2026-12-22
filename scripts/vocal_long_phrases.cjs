// Stress the short-phrase locator on longer, separately selected prompts.
// Readers overlap other panels, recordings do not. The threshold is a
// diagnostic transferred from the first short-phrase development panel.
// node scripts/vocal_long_phrases.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const panel=require("./vocal_reader_pairs.cjs");
const fx=require("./vocal_word_fixtures.cjs");
const spot=require("./vocal_word_spotting.cjs");
const {median}=require("./vocal_template_calibration.cjs");
const classes=[
  ["for the first time",["4446-2271-0013","7176-88083-0025","7729-102255-0032"]],
  ["the top of the",["4446-2271-0004","4970-29093-0008","672-122797-0070"]],
  ["out of the",["4446-2271-0016","4970-29093-0000","672-122797-0042","1188-133604-0022","260-123286-0025","5142-33396-0024","5639-40744-0018","8463-287645-0007"]]
];
function data(read) {
  return classes.flatMap(([p,list],k)=>list.map(id=>{
    const who=id.split("-")[0];
    const g=panel.parseGrid(read("librispeech_aligned/"+who+"/"+id+".TextGrid","utf8"));
    const found=panel.findPhrases(g.words,p);
    if(found.length!==1 || classes.some(([q])=>q!==p && panel.findPhrases(g.words,q).length))
      throw Error("Non-unique label "+id);
    const x=fx.waveform(read("librispeech_test_clean/"+who+"/"+id+".wav"));
    if(Math.abs(x.length/8000-g.seconds)>.01) throw Error("Check clock");
    return {...spot.prepare({id,x,...found[0]}),k,who};
  }));
}
function ensemble(profiles) {
  if(!profiles.length) throw Error("Missing external query");
  let best=null;
  for(let i=0;i<profiles[0].loss.length;i++) {
    const loss=profiles.reduce((s,z)=>s+z.loss[i],0)/profiles.length;
    if(Number.isFinite(loss) && (!best || loss<best.loss))
      best={loss,a:median(profiles.map(z=>z.start[i]))/100,b:i/100+.025};
  }
  if (!best) throw Error("No complete path");
  return best;
}
function measure(items) {
  const single=[],pooled=[];
  items.forEach((file,j)=>{
    for(let k=0;k<classes.length;k++) {
      const batch=[];
      function make(hit,i) {
        const positive=file.k===k;
        return {k,source:i,target:j,positive,loss:hit.loss,a:hit.a,b:hit.b,
          near50:spot.fits(hit,file,50),near80:spot.fits(hit,file,80),
          near120:spot.fits(hit,file,120)};
      }
      items.forEach((ref,i)=>{
        if (ref.k!==k || ref.who===file.who) return;
        const p=spot.profile(ref.query,file.all);
        single.push(make(ensemble([p]),i));
        batch.push(p);
      });
      pooled.push(make(ensemble(batch),-1));
    }
  });
  return {single,pooled};
}
function summarize(rows,cut=.32470920119469415) {
  return Object.entries(rows).map(([unit,t])=>({unit,all:spot.report(t,cut),
    byPhrase:classes.map((_,i)=>spot.report(t.filter(r=>r.k===i),cut))}));
}
module.exports={classes,data,ensemble,measure,summarize};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  console.log(JSON.stringify(summarize(measure(data(read)))));
}
