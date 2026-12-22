// Audit a noise floor on paired, known-delay public speech examples.
// Follow-up to vocal_noisy_cuts. Same synthetic 8 kHz clock and levels.
// No independent lag estimate, room or field noise model.
// node scripts/vocal_residual_floor.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const {conditions}=require("./vocal_noisy_cuts.cjs");
const {residual}=require("./vocal_continuity.cjs");
const {overlap}=require("./vocal_guarded_reuse.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const {names}=require("./vocal_reuse_calibration.cjs");
const {waveform}=require("./vocal_word_fixtures.cjs");
function screen(x,y) {
  const r=residual(x,y,{intercept:64,slope:1});
  if(!r) return null;
  const e=Float64Array.from({length:6480},(_,i)=>Math.abs(y[400+i]-r.gain*x[336+i]));
  const sorted=e.slice().sort();
  const scale=(sorted[3239]+sorted[3240])/(2*.6744897501960817);
  const flags=r.flags.filter(([a,b])=>{
    let ss=0;
    for(let i=a;i<b;i++) ss+=e[i]*e[i];
    return ss>4*(b-a)*scale*scale;
  });
  return {scale,flags};
}
function score({left,original,edited,cuts}) {
  const a=screen(left,original),b=screen(left,edited);
  if(!a||!b) return null;
  const hit=(r,c)=>r.flags.some(f=>overlap(c,f));
  const all=cuts.every(c=>hit(b,c));
  const outside=b.flags.some(f=>!cuts.some(c=>overlap(c,f)));
  return {pairs:1,anyIntact:+!!a.flags.length,anyEdited:+!!b.flags.length,
    sites:cuts.length,intactHits:cuts.filter(c=>hit(a,c)).length,
    editedHits:cuts.filter(c=>hit(b,c)).length,all:+all,outside:+outside,only:+(all&&!outside)};
}
function run(items,levels=[40,30,20,12,6]) {
  const rows=[];
  for(const db of levels) for(const length of [6,30]) {
    const q={db,length,missing:0};
    items.forEach(({id,x},i)=>{
      const other=items[(i+2)%items.length],z=other.x;
      if(id.split("-")[0]===other.id.split("-")[0] ||
          Math.min(x.length,z.length)<8000) throw Error("Need separate readers and full seconds");
      for(let k=0;k<Math.floor(x.length/8000);k++) {
        const j=k%Math.floor(z.length/8000);
        const r=score(conditions(x.subarray(k*8000,k*8000+8000),
          z.subarray(j*8000,j*8000+8000),817901+137*i+k,db,length));
        if(!r) {q.missing++;continue;}
        for(const [key,v] of Object.entries(r)) q[key]=(q[key]||0)+v;
      }
    });
    rows.push(q);
  }
  return rows;
}
module.exports={screen,score,run};
if(require.main===module) {
  const fs=require("node:fs"),path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  console.log(JSON.stringify(run(panel.clips([...panel.pairs,...panel.extra],read))));
  const transfer=names.map(id=>({id,x:waveform(read("librispeech_test_clean/"+id.split("-")[0]+"/"+id+".wav"))}));
  console.log(JSON.stringify(run(transfer)));
}
