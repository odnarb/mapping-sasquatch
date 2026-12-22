// LibriSpeech, Vassil Panayotov et al., CC BY 4.0 https://openslr.org/12/
// MFA timings: MontrealCorpusTools/aligned-librispeech, revision
// 5143690d1a6ebcd37b7f4d1b0f9fa8c83944aba5. No assets are included.
// node scripts/vocal_reader_pairs.cjs PATH_TO_ALIGNED_LIBRISPEECH
// Each row specifies a reader/chapter and two utterance indices. Selection
// used the test-clean transcripts, chapter overlap and size, not scores.
// This is an aligned, closed two-choice comparison, not phrase spotting.
"use strict";
const dsp=require("./vocal_pcm.cjs");
const fx=require("./vocal_word_fixtures.cjs");
const pairs=[["1089-134686",25,20],["1221-135766",5,9],["1284-1180",6,26],["1580-141083",25,31],["2961-960",0,7],["3575-170457",45,55],["3729-6852",8,42],["4077-13751",20,12],["4970-29093",2,6],["672-122797",30,25],["6829-68769",18,6],["7176-88083",27,3],["8224-274381",7,12],["8230-279154",35,9]];
const extra=[["61-70970",29,7],["237-134493",2,13],["260-123288",15,2],["1320-122617",14,21],["1995-1837",18,9],["2830-3980",21,54],["4992-41806",0,15]];
const phrases=["from the","with the"];
function parseGrid(s) {
  const tier=s.replace(/\r/g,"").split(/\n\s*item \[\d+\]:/).find(t=>/name\s*=\s*"words"/.test(t));
  if (!tier) throw Error("No word alignment");
  const words=[];
  const matches=[...tier.matchAll(/intervals \[\d+\]:\s*xmin = ([\d.]+)\s*xmax = ([\d.]+)\s*text = "(.*?)"/g)];
  if (!matches.length || matches.length!==Number(tier.match(/intervals: size = (\d+)/)?.[1]))
    throw Error("Incomplete word alignment");
  let prev=0;
  for (const m of matches) {
    const a=+m[1],b=+m[2],w=m[3].toLowerCase();
    if (!(a>=prev && b>a)) throw Error("Bad time");
    if (w && w!=="<eps>") words.push({a,b,w});
    prev=b;
  }
  return {seconds:prev,words};
}
function findPhrases(list, text) {
  const pattern=text.split(" "), out=[];
  for (let i=0;i<=list.length-pattern.length;i++) {
    if (pattern.every((w,j)=>list[i+j].w===w &&
        (!j || list[i+j].a-list[i+j-1].b<=.150001))) {
      out.push({a:list[i].a,b:list[i+pattern.length-1].b});
    }
  }
  return out;
}

function ids(list) {
  return list.flatMap(([p,a,b])=>[a,b].map(v=>p+"-"+String(v).padStart(4,"0")));
}
function clips(list,read) {
  const readers=new Set(list.map(v=>v[0].split("-")[0]));
  const names=ids(list);
  if (readers.size!==list.length || new Set(names).size!==names.length)
    throw Error("Expected disjoint readers and utterances");
  return names.map((id,k)=>{
    const who=id.split("-")[0];
    const grid=parseGrid(read("librispeech_aligned/"+who+"/"+id+".TextGrid","utf8"));
    const found=phrases.map(p=>findPhrases(grid.words,p));
    if (found[k%2].length!==1 || found[1-k%2].length!==0) throw Error("Ambiguous phrase "+id);
    const x=fx.waveform(read("librispeech_test_clean/"+who+"/"+id+".wav"));
    if (Math.abs(x.length/8000-grid.seconds)>.01) throw Error("Mismatched clock "+id);
    return {id,x,...found[k%2][0]};
  });
}
function rescale(a,n=26) {
  if (a.length<1 || n<2) throw Error("Short track");
  return Array.from({length:n},(_,i)=>{
    const t=(a.length-1)*i/(n-1);
    const j=Math.floor(t), k=Math.min(a.length-1,j+1);
    return a[j].map((v,h)=>v+(t-j)*(a[k][h]-v));
  });
}
function average(x) {
  return x[0].map((_,k)=>x.reduce((s,r)=>s+r[k],0)/x.length);
}
function feature(c,shift=0) {
  const a=c.a+shift,b=c.b+shift;
  const {seconds,mfcc,dynamic}=fx.put(c.x,{a,b});
  return {seconds,mfcc,dynamic,equal:rescale(dynamic),mean:average(mfcc)};
}
function metric(x,y) {
  // Average the two directions of the order ablation. A step-weighted
  // path need not have the same cost after reversing its time axis.
  return {duration:Math.abs(Math.log(x.seconds/y.seconds)),
    mean:x.mean.reduce((s,v,i)=>s+(v-y.mean[i])**2,0),
    static:dsp.distance(x.mfcc,y.mfcc),dynamic:dsp.distance(x.dynamic,y.dynamic),
    equal:dsp.distance(x.equal,y.equal),
    reverse:(dsp.distance(x.mfcc,y.mfcc.slice().reverse())+
      dsp.distance(y.mfcc,x.mfcc.slice().reverse()))/2};
}
function contrasts(f) {
  if (f.length%2 || f.length<4) throw Error("Two clips per reader needed");
  const N=f.length/2, tables={};
  for(let i=0;i<N;i++) for(let j=0;j<i;j++) {
    const aa=metric(f[2*i],f[2*j]), bb=metric(f[2*i+1],f[2*j+1]);
    const ab=metric(f[2*i],f[2*j+1]), ba=metric(f[2*i+1],f[2*j]);
    for(const k of Object.keys(aa)) {
      if (!tables[k]) tables[k]=Array.from({length:N},()=>Array(N).fill(0));
      tables[k][i][j]=tables[k][j][i]=(ab[k]+ba[k]-aa[k]-bb[k])/2;
    }
  }
  return tables;
}
// A speaker flip switches both that reader's labels simultaneously.
// A global flip always ties, so enumerate a fixed first sign and double.
// Tail fractions are conditional diagnostics of this selected pair.
function exact(t) {
  const n=t.length;
  if(n<2 || n>20 || t.some(r=>r.length!==n || !r.every(Number.isFinite)))
    throw Error("Expected a small finite square table");
  const delta=t.map(r=>r.reduce((s,x)=>s+x,0)/(n-1));
  const observed=delta.reduce((a,b)=>a+b,0)/n;
  const agree=delta.filter(d=>d>1e-10).length;
  const ties=delta.filter(d=>Math.abs(d)<=1e-10).length;
  let tail=0, wins=0;
  for(let order=0;order<2**(n-1);order++) {
    let score=0, correct=0;
    for(let i=0;i<n;i++) {
      let row=0;
      for(let j=0;j<n;j++) row+=((order>>i ^ order>>j)&1 ? -1 : 1)*t[i][j];
      score+=row;
      correct+=+(row/(n-1)>1e-10);
    }
    tail+=2*+(score/(n*(n-1))>=observed-1e-10);
    wins+=2*+(correct>=agree);
  }
  return {n,observed,agree,ties,tail,wins,arrangements:2**n,delta};
}
function analyze(items,shift=0) {
  const t=contrasts(items.map(c=>feature(c,shift)));
  return Object.fromEntries(Object.entries(t).map(([k,v])=>[k,exact(v)]));
}
function heldout(train,test) {
  const f=train.map(c=>feature(c)), atoms=test.map(c=>feature(c));
  const result={};
  for (let i=0;i<atoms.length;i+=2) {
    const d={};
    for (let j=0;j<f.length;j+=2) {
      const aa=metric(atoms[i],f[j]),bb=metric(atoms[i+1],f[j+1]);
      const ab=metric(atoms[i],f[j+1]),ba=metric(atoms[i+1],f[j]);
      for (const k of Object.keys(aa))
        d[k]=(d[k]||0)+(ab[k]+ba[k]-aa[k]-bb[k])/f.length;
    }
    for(const k of Object.keys(d)) (result[k]||(result[k]=[])).push(d[k]);
  }
  return result;
}
module.exports={parseGrid,findPhrases,ids,pairs,extra,phrases,clips,rescale,feature,metric,contrasts,exact,analyze,heldout};
if(require.main===module) {
  const path=require("node:path"), fs=require("node:fs");
  if(process.argv.length!==3) throw Error("Pass the aligned LibriSpeech directory");
  const read=(f,enc)=>fs.readFileSync(path.join(process.argv[2],f),enc);
  if (new Set([...pairs,...extra].map(r=>r[0].split("-")[0])).size!==pairs.length+extra.length)
    throw Error("Reader overlap between panels");
  const base=clips(pairs,read), other=clips(extra,read);
  console.log(JSON.stringify({aligned:analyze(base),earlier:analyze(base,-.5),
    later:analyze(base,.5),transfer:heldout(base,other),extra:analyze(other)}));
}
