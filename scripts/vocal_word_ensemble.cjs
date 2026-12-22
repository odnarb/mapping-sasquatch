// Pool DTW costs at each possible end time. All queries are external
// speakers. The search function receives only query arrays and the target
// feature stream. Localization is scored after it returns one span.
// node scripts/vocal_word_ensemble.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const spot=require("./vocal_word_spotting.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const {median}=require("./vocal_template_calibration.cjs");
const modes=["mean","margin","hybrid","nearest"];
function profiles(refs,t) {
  const chosen=refs.map((r,i)=>({r,i})).filter(({r})=>
    r.id.split("-")[0]!==t.id.split("-")[0]);
  const values=chosen.map(({r,i})=>({trace:spot.profile(r.query,t.all),label:i%2}));
  return [0,1].map(k=>values.filter(e=>e.label===k).map(e=>e.trace));
}
function search(groups) {
  if(groups.length!==2 || !groups[0].length || groups[0].length!==groups[1].length)
    throw Error("Unpaired templates");
  const m=groups[0][0].loss.length;
  if (!m || groups.some(g=>g.some(t=>t.loss.length!==m || t.start.length!==m)))
    throw Error("Profile length");
  const hits=Object.fromEntries(modes.map(k=>[k,[null,null]]));
  for (let j=0;j<m;j++) {
    const values=groups.map(g=>g.map(x=>x.loss[j]));
    if (!values.every(v=>v.every(Number.isFinite))) continue;
    const mean=values.map(v=>v.reduce((a,b)=>a+b,0)/v.length);
    for(let k=0;k<2;k++) {
      const candidate={mean:mean[k],margin:mean[k]-mean[1-k],
        hybrid:mean[k]-.5*mean[1-k],nearest:Math.min(...values[k])};
      for (const mode of modes) {
        const loss=candidate[mode], prev=hits[mode][k];
        if (prev===null || loss<prev.loss) {
          const first=mode==="nearest" ? groups[k][values[k].indexOf(loss)].start[j] :
            median(groups[k].map(s=>s.start[j]));
          hits[mode][k]={loss,a:first/100,b:j/100+.025};
        }
      }
    }
  }
  if(modes.some(k=>hits[k].some(x=>!x))) throw Error("No admissible end time");
  return hits;
}
function trials(refs,targets,make=profiles) {
  const result=Object.fromEntries(modes.map(k=>[k,[]]));
  targets.forEach((file,j)=>{
    const found=search(make(refs,file,j));
    for(const mode of modes) found[mode].forEach((hit,k)=>{
      result[mode].push({...hit,source:k,target:j,positive:j%2===k,
        near50:spot.fits(hit,file,50),near80:spot.fits(hit,file,80),
        near120:spot.fits(hit,file,120)});
    });
  });
  return result;
}
function compare(dev,test) {
  return Object.fromEntries(modes.map(k=>{
    const cut=spot.gate(dev[k]);
    return [k,{development:spot.report(dev[k],cut),transfer:spot.report(test[k],cut)}];
  }));
}
module.exports={modes,profiles,search,trials,compare};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const a=panel.clips(panel.pairs,read).map(spot.prepare);
  const b=panel.clips(panel.extra,read).map(spot.prepare);
  console.log(JSON.stringify(compare(trials(a,a),trials(a,b))));
}
