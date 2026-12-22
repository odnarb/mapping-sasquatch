// Transfer the registration checks to another 42 public recordings.
// Voice, book, and microphone can recur across panels. Treat the new
// thresholds only as comparisons. Do not overwrite the original screen.
"use strict";
const g=require("./vocal_guarded_reuse.cjs");
const controls=require("./vocal_reuse_calibration.cjs");
const panel=require("./vocal_reader_pairs.cjs");
function decisions(check) {
  if (check.status==="excluded") return {excluded:1};
  const good=check.fits.map(f=>f.margin>=.05 && !f.edge);
  const k=good.filter(Boolean).length;
  const ready=check.pass && !check.fits.some(f=>f.edge);
  return {raw:+check.pass,strict:+(check.status==="supported"),
    three:+(ready && k>=3),
    ends:+(ready && good.slice(0,2).some(Boolean) && good.slice(-2).some(Boolean)),
    ambiguous:+check.ambiguous};
}
const labels=["aligned","plus2","minus2","plus5","speed","wobble","transfer",
  "adjacent","unrelated","closeTone","echo","shared20","shared80"];
function run(items,which=labels) {
  const result={};
  for (const c of which) {
    if (!labels.includes(c)) throw Error("Unknown case");
    const total={n:0,excluded:0,raw:0,strict:0,three:0,ends:0,ambiguous:0,files:[]};
    items.forEach(({x:audio},i)=>{
      const other=items[(i+2)%items.length].x;
      const m=Math.floor(audio.length/8000);
      if (m<2 || other.length<8000) throw Error("Short recording");
      const per={n:0,strict:0,three:0,ends:0};
      for(let k=0;k<m;k++) {
        let x=audio.subarray(k*8000,k*8000+8000),y;
        const j=k%Math.floor(other.length/8000);
        const z=other.subarray(j*8000,j*8000+8000);
        if(c==="adjacent") {
          const q=(k+1)%m;
          y=audio.slice(q*8000,q*8000+8000);
        } else if(c==="unrelated") y=z;
        else if(c==="echo") y=x.map((v,l)=>v+.2*(x[l-30]||0));
        else if(c==="shared20" || c==="shared80") {
          // Common source contributes 20% or 80% of nominal summed
          // component energy before any correlation between x and z.
          const ss=v=>v.reduce((s,b)=>s+b*b,0);
          const scale=(c==="shared20"?2:.5)*Math.sqrt(ss(x)/Math.max(ss(z),1e-12));
          y=x.map((v,l)=>v+scale*z[l]);
        } else if(c==="closeTone") {
          const hz=233+(i+k)%30;
          x=Float64Array.from({length:8000},(_,l)=>.7*Math.sin(2*Math.PI*hz*l/8000));
          y=Float64Array.from({length:8000},(_,l)=>.7*Math.sin(2*Math.PI*(hz+.25)*l/8000+.4));
        } else y=controls.probe(x,c,668735+100*i+k);
        const result=decisions(g.verify(x,y,{a:400,b:400,ratio:c==="speed"?.9907/1.002:1}));
        total.n++; per.n++;
        for(const [name,value] of Object.entries(result)) {
          total[name]+=value;
          if(Object.hasOwn(per,name)) per[name]+=value;
        }
      }
      total.files.push(per);
    });
    result[c]=total;
  }
  return result;
}
module.exports={decisions,labels,run};
if(require.main===module) {
  const fs=require("node:fs"),path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  const items=panel.clips([...panel.pairs,...panel.extra],read);
  console.log(JSON.stringify(run(items)));
}
