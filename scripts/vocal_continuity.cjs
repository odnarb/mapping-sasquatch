// Inspect the samples between registration and score intervals.
// This is an in-sample residual diagnostic on synthetic 8 kHz channels,
// not independent evidence for a match, an edit detector or a field test.
// Run with: node scripts/vocal_continuity.cjs PATH_TO_ALIGNED_LIBRISPEECH
"use strict";
const guard=require("./vocal_guarded_reuse.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const paths=require("./vocal_shared_input.cjs");

// Simulated pairs always have a common nominal rate, separate arrays,
// origin 400 on each arm, and 810 ms of target time. No field masks.
function residual(x,y,model) {
  if(!(x instanceof Float64Array) || !(y instanceof Float64Array) ||
      x.buffer===y.buffer || x.length!==8000 || y.length!==8000)
    throw Error("Use separate synthetic one-second channels");
  if(!model || !Number.isFinite(model.intercept) ||
      !Number.isFinite(model.slope) || !(model.slope>0)) return null;
  const n=6480, base=400;
  const pos=t=>base+(t-model.intercept)/model.slope;
  if(pos(0)<0 || pos(n-1)>=x.length-1) return null;
  const ref=new Float64Array(n);
  let xx=0,yy=0,xy=0;
  for(let i=0;i<n;i++) {
    const a=ref[i]=guard.interp(x,pos(i)),b=y[base+i];
    xx+=a*a; yy+=b*b; xy+=a*b;
  }
  if(!Number.isFinite(xx+yy+xy) || Math.min(xx,yy)<n*1e-10) return null;
  const gain=xy/xx;
  let sum=0,max=0;
  const flags=[];
  for(let i=0;i<n;i+=32) {
    let part=0,total=0;
    const end=Math.min(n,i+32);
    for(let j=i;j<end;j++) {
      const fit=gain*ref[j],value=y[base+j];
      part+=(value-fit)**2;
      total+=value*value+fit*fit;
    }
    const fraction=part/(total+.01*(end-i)*yy/n);
    sum+=part;
    max=Math.max(max,fraction);
    if(fraction>.25) flags.push([i,end]);
  }
  return {gain,relativeEnergy:sum/yy,max,flags};
}

const oracle={intercept:64,slope:1};
const labels=["clean","noisyCopy","gain","omitted","interruption","blocksInverted",
  "snr30","snr20","filter30","common","unrelated"];
function run(items,selected=labels) {
  const totals={};
  for(const kind of selected) {
    if(!labels.includes(kind)) throw Error("Unknown arm");
    const s={n:0,known:0,knownFlags:0,strict:0,measured:0,flags:0,
      globalOnePercent:0,hitFive:0,noOutside:0};
    items.forEach((item,i)=>{
      const next=items[(i+2)%items.length],x=item.x,y=next.x;
      if(item.id.split("-")[0]===next.id.split("-")[0] ||
          x.buffer===y.buffer || Math.min(x.length,y.length)<8000)
        throw Error("Need full seconds and distinct readers");
      for(let k=0;k<Math.floor(x.length/8000);k++) {
        const j=k%Math.floor(y.length/8000);
        const left=x.subarray(k*8000,k*8000+8000),right=y.subarray(j*8000,j*8000+8000);
        const pair=kind==="gain"?[left,paths.delay(left.map(t=>-.37*t))]:
          paths.calibrate(left,right,kind,817901+137*i+k);
        const [a,b]=pair;
        s.n++;
        // The unrelated arm has no true lag.
        const truth=kind==="unrelated"?null:residual(a,b,oracle);
        if(truth) {s.known++;s.knownFlags+=+(truth.flags.length>0);}
        const result=guard.verify(a,b,{a:400,b:400});
        if(result.status!=="supported") continue;
        s.strict++;
        const r=residual(a,b,result.model);
        if(!r) continue;
        s.measured++;
        if(r.relativeEnergy>.01) s.globalOnePercent++;
        if(r.flags.length) s.flags++;
        if(kind==="omitted" || kind==="interruption") {
          const short=kind==="omitted";
          const cuts=Array.from({length:5},(_,v)=>{
            const start=1360*v+64+(short?472:288);
            return [start,start+(short?48:240)];
          });
          if(cuts.every(c=>r.flags.some(f=>guard.overlap(c,f)))) s.hitFive++;
          if(r.flags.length && r.flags.every(f=>cuts.some(c=>guard.overlap(c,f)))) s.noOutside++;
        }
      }
    });
    totals[kind]=s;
  }
  return totals;
}
module.exports={residual,labels,run};
if(require.main===module) {
  const fs=require("node:fs"),path=require("node:path");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  console.log(JSON.stringify(run(panel.clips([...panel.pairs,...panel.extra],read))));
}
