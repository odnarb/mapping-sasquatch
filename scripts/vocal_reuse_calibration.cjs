// Known-copy controls on 14 public LibriSpeech files. Test at 8 kHz.
// node scripts/vocal_reuse_calibration.cjs PATH_TO_ALIGNED_LIBRISPEECH
// The same 1-second source blocks recur under every transformation.
"use strict";
const g=require("./vocal_guarded_reuse.cjs");
const fx=require("./vocal_word_fixtures.cjs");
const {classes}=require("./vocal_long_phrases.cjs");
const names=classes.flatMap(row=>row[1]);
const conditions=["aligned","gain","plus2","minus2","plus5","minus5","speed","wobble",
  "transfer","adjacent","unrelated","periodic","toneCopy"];
function probe(x,condition,seed) {
  const r={plus2:1.002,minus2:.998,plus5:1.005,minus5:.995,speed:.9907,transfer:1.002}[condition]||1;
  const amps=condition==="gain"?-.35:1;
  const rms=Math.sqrt(x.reduce((s,v)=>s+v*v,0)/x.length);
  let state=seed>>>0;
  const noise=()=>{state=(Math.imul(1664525,state)+1013904223)>>>0;
    return (state/4294967296-.5)*Math.sqrt(12)*rms*.1;};
  const sample=t=>t<0||t>=x.length-1?0:g.interp(x,t);
  return Float64Array.from({length:x.length},(_,j)=>{
    const drift=condition==="wobble"?.8*Math.sin(4*Math.PI*j/8000):0;
    const t=400+(j-400-64-drift)/r;
    if(condition==="transfer") return .8*(sample(t)+.18*sample(t-30.4)+noise());
    return amps*sample(t);
  });
}
function trials(arrays,conditionsToRun=conditions) {
  const totals={};
  for(const c of conditionsToRun) {
    if(!conditions.includes(c)) throw Error("Unknown condition");
    const z={n:0,excluded:0,supported:0,below:0,ambiguous:0,pass:0,files:[]};
    arrays.forEach((audio,f)=>{
      const next=arrays[(f+1)%arrays.length];
      let supported=0;
      const len=Math.floor(audio.length/8000);
      if(len<2 || next.length<8000) throw Error("Need complete adjacent blocks");
      for(let k=0;k<len;k++) {
        let x=audio.subarray(k*8000,k*8000+8000),y;
        if(c==="adjacent") {
          const j=(k+1)%len;
          y=audio.slice(j*8000,j*8000+8000);
        } else if (c==="unrelated") {
          const j=k%Math.floor(next.length/8000);
          y=next.slice(j*8000,j*8000+8000);
        } else if (c==="periodic" || c==="toneCopy") {
          const hz=233+(f+k)%30;
          const tone=(i,phase)=>.7*Math.sin(2*Math.PI*hz*i/8000+phase);
          x=Float64Array.from({length:8000},(_,i)=>tone(i,.1*f));
          y=Float64Array.from({length:8000},(_,i)=>
            c==="toneCopy"?tone(i-64,.1*f):tone(i,1+.31*k));
        } else y=probe(x,c,67199+100*f+k);
        const ratio=c==="speed"?.9907/1.002:1;
        const out=g.verify(x,y,{a:400,b:400,ratio});
        z.n++; z[out.status]++; z.pass+=+!!out.pass;
        supported+=+(out.status==="supported");
      }
      z.files.push(supported);
    });
    totals[c]=z;
  }
  return totals;
}
module.exports={names,conditions,probe,trials};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if (process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const waves=names.map(id=>fx.waveform(fs.readFileSync(path.join(process.argv[2],
    "librispeech_test_clean",id.split("-")[0],id+".wav"))));
  console.log(JSON.stringify(trials(waves)));
}
