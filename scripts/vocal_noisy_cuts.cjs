// Counterfactual interruption test on public speech with an oracle clock.
// Each pair has the same two noise draws. Only the five replacements differ.
// No reuse score selection. Run: node scripts/vocal_noisy_cuts.cjs DATA_ROOT
"use strict";
const {overlap}=require("./vocal_guarded_reuse.cjs");
const {residual}=require("./vocal_continuity.cjs");
const {noise,delay}=require("./vocal_shared_input.cjs");
const panel=require("./vocal_reader_pairs.cjs");
function conditions(x,z,seed,db,length) {
  if(![6,30].includes(length) || !Number.isFinite(db) || x.length!==8000 ||
      z.length!==8000 || x.buffer===z.buffer) throw Error("Check source, distractor and condition");
  const obs=noise(x,db,seed),ref=noise(x,db,seed+730117);
  const mod=ref.slice(),cuts=[];
  for(let i=0;i<5;i++) {
    const a=1360*i+(length===6?472:288);
    const b=a+8*length;
    cuts.push([a+64,b+64]);
    for(let j=400+a;j<400+b;j++) mod[j]=z[j]+(ref[j]-x[j]);
  }
  return {left:obs,original:delay(ref),edited:delay(mod),cuts};
}
function compare({left,original,edited,cuts}) {
  const map={intercept:64,slope:1};
  const a=residual(left,original,map),b=residual(left,edited,map);
  if(!a || !b) return null;
  const contains=(r,c)=>r.flags.some(f=>overlap(f,c));
  const before=cuts.map(c=>contains(a,c)),after=cuts.map(c=>contains(b,c));
  const outside=r=>r.flags.some(f=>!cuts.some(c=>overlap(f,c)));
  return {pairs:1,intactAny:+!!a.flags.length,editedAny:+!!b.flags.length,
    intactOutside:+outside(a),editedOutside:+outside(b),
    windows:cuts.length,intact:before.filter(Boolean).length,
    edited:after.filter(Boolean).length,newHit:after.filter((v,i)=>v&&!before[i]).length,
    lostHit:before.filter((v,i)=>v&&!after[i]).length,
    allFive:+after.every(Boolean),allFiveOnly:+(after.every(Boolean)&&!outside(b))};
}
function run(items,levels=[40,30,20,12,6]) {
  const rows=[];
  for(const db of levels) for(const length of [6,30]) {
    const q={db,length,missing:0};
    items.forEach((item,i)=>{
      const other=items[(i+2)%items.length],x=item.x,z=other.x;
      if(item.id.split("-")[0]===other.id.split("-")[0] ||
          Math.min(x.length,z.length)<8000) throw Error("Need distinct readers and complete seconds");
      for(let k=0;k<Math.floor(x.length/8000);k++) {
        const j=k%Math.floor(z.length/8000);
        const result=compare(conditions(x.subarray(k*8000,k*8000+8000),
          z.subarray(j*8000,j*8000+8000),817901+137*i+k,db,length));
        if(!result) {q.missing++;continue;}
        for(const [name,value] of Object.entries(result)) q[name]=(q[name]||0)+value;
      }
    });
    rows.push(q);
  }
  return rows;
}
module.exports={conditions,compare,run};
if(require.main===module) {
  const fs=require("node:fs"),path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  console.log(JSON.stringify(run(panel.clips([...panel.pairs,...panel.extra],read))));
}
