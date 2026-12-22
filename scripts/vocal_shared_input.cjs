// Can a waveform match identify how two versions were made?
// Synthetic channel paths applied to the public reader-pair panel.
// Node: node scripts/vocal_shared_input.cjs PATH_TO_ALIGNED_LIBRISPEECH
// No microphone placement, device model or field rate is inferred.
"use strict";
const panel=require("./vocal_reader_pairs.cjs");
const {verify}=require("./vocal_guarded_reuse.cjs");
const {decisions}=require("./vocal_guard_transfer.cjs");
const arms=["clean","noisyCopy","snr30","snr20","snr12","snr6","filter30",
  "filter12","unrelated","common","interruption","omitted","blocksInverted"];
const ss=x=>x.reduce((s,v)=>s+v*v,0);
function noise(x,db,seed) {
  let state=seed>>>0;
  const u=()=>{
    state=(Math.imul(1664525,state)+1013904223)>>>0;
    return (state+.5)/4294967296;
  };
  const n=x.map(()=>Math.sqrt(-2*Math.log(u()))*Math.cos(2*Math.PI*u()));
  const scale=Math.sqrt(ss(x)/ss(n))*10**(-db/20);
  return x.map((v,i)=>v+scale*n[i]);
}
function delay(x) {
  const y=new Float64Array(x.length);
  y.set(x.subarray(0,x.length-64),64);
  return y;
}
function calibrate(x,z,kind,seed) {
  if(!arms.includes(kind) || x.length!==8000 || z.length!==8000) throw Error("Known case and full seconds required");
  if(kind==="clean") return [x,delay(x)];
  if(kind==="noisyCopy") {
    const v=noise(x,6,seed);
    return [v,delay(v)];
  }
  if(kind==="unrelated") return [x,z];
  if(kind==="common") {
    // Different speech in each arm with the same deliberately dominant
    // broadband interference. This is a common recording component.
    const base=noise(x,-15,seed).map((v,i)=>v-x[i]);
    const scale=Math.sqrt(ss(x)/Math.max(ss(z),1e-12));
    return [x.map((v,i)=>v+base[i]),delay(z.map((v,i)=>v*scale+base[i]))];
  }
  if(kind==="interruption" || kind==="omitted") {
    // With the known 8 ms target delay, scoring on the source starts
    // at 67 ms. The 36-66 ms cut avoids the correct fit and the score
    // but changes rival lag samples. The 59-65 ms cut avoids both the
    // full target lag search and the score on this synthetic mapping.
    const y=x.slice();
    for(let i=0;i<5;i++) {
      const short=kind==="omitted";
      const begin=400+1360*i+(short?472:288);
      y.set(z.subarray(begin,begin+(short?48:240)),begin);
    }
    return [x,delay(y)];
  }
  if(kind==="blocksInverted") {
    const y=x.map((v,i)=>Math.floor((i-400)/1360)%2===0?v:-v);
    return [x,delay(y)];
  }
  const db=Number(kind.match(/\d+$/)[0]);
  let other=x;
  if(kind.startsWith("filter")) {
    other=x.map((v,i)=>.8*v+.2*(x[i-1]||0)+.18*(x[i-31]||0));
  }
  return [noise(x,db,seed),delay(noise(other,db,seed+730117))];
}
function experiment(items,cases=arms) {
  const results={};
  for(const kind of cases) {
    const z={n:0,raw:0,strict:0,three:0,excluded:0,ambiguous:0,mixedSign:0};
    items.forEach((item,i)=>{
      const x=item.x, y=items[(i+2)%items.length].x;
      if(x.buffer===y.buffer || item.id.split("-")[0]===items[(i+2)%items.length].id.split("-")[0] ||
          Math.min(x.length,y.length)<8000) throw Error("Require different full voices");
      for(let k=0;k<Math.floor(x.length/8000);k++) {
        const j=k%Math.floor(y.length/8000);
        const [a,b]=calibrate(x.subarray(8000*k,8000*k+8000),
          y.subarray(8000*j,8000*j+8000),kind,817901+137*i+k);
        const result=verify(a,b,{a:400,b:400});
        const pass=decisions(result);
        z.n++;
        for(const key of ["raw","strict","three","excluded","ambiguous"]) z[key]+=pass[key]||0;
        if(result.pass && new Set(result.scores.map(q=>Math.sign(q.r))).size>1) z.mixedSign++;
      }
    });
    results[kind]=z;
  }
  return results;
}
module.exports={noise,delay,calibrate,arms,experiment};
if(require.main===module) {
  const fs=require("node:fs"), path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  console.log(JSON.stringify(experiment(panel.clips([...panel.pairs,...panel.extra],read))));
}
