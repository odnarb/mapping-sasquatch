// Simulated switch sequences. Inputs are forced choices, never field labels.
// Feed this script the JSON lines output of vocal_digit_panels.cjs.
"use strict";
const model = require("./vocal_digit_emissions.cjs");
const K = 10;
function rng(seed) {
  let state=seed>>>0;
  return () => {
    state=(state+0x6D2B79F5)>>>0;
    let t=Math.imul(state^(state>>>15),1|state);
    t^=t+Math.imul(t^(t>>>7),61|t);
    return ((t^(t>>>14))>>>0)/4294967296;
  };
}
function sampling(c) {
  const bounds=c.map(row => {
    let sum=0;
    return row.map(x=>sum+=x);
  });
  return (i,u) => {
    let j=0;
    while (j<K-1 && u>=bounds[i][j]) j++;
    return j;
  };
}
function sample(emit, repeat, next, sizes) {
  let i=Math.floor(K*next()), last=emit(i,next());
  const table=Array.from({length:K},()=>Array(K).fill(0));
  const output=[];
  let count=0,steps=0;
  for (const n of sizes) {
    if (!Number.isInteger(n) || n<=count) throw Error("Non-increasing switch count");
    while (count<n) {
      if (++steps>1000*n) throw Error("Too few observed changes");
      const a=next(), b=next();
      if (a>=repeat) i=(i+1+Math.floor((K-1)*b))%K;
      const j=emit(i,next());
      if (last!==j) {
        table[last][j]++;
        last=j;
        count++;
      }
    }
    output.push(table.map(r=>r.slice()));
  }
  return output;
}
function trial(first,second,repeat,draws,seed) {
  const tr=[28,200,1000], te=[47,200,1000];
  const a=sampling(first), b=sampling(second);
  const next=rng(seed);
  const groups=tr.map(()=>[]);
  for (let i=0;i<draws;i++) {
    const train=sample(a,repeat,next,tr), test=sample(b,repeat,next,te);
    groups.forEach((g,k) => g.push(model.score(train[k],test[k],.5,4)));
  }
  return groups.map((g,k)=>{
    const mean=g.reduce((s,x)=>s+x,0)/draws;
    const se=Math.sqrt(g.reduce((s,x)=>s+(x-mean)**2,0)/draws/(draws-1));
    return {training:tr[k],target:te[k],mean,se,positive:g.filter(x=>x>0).length};
  });
}
function experiment(rows, draws=4096, seed=639901) {
  if (!Number.isInteger(draws) || draws<2) throw Error("Need multiple draws");
  model.run(rows); // validate panel structure before selection
  const [a,b] = [0,1].map(k => model.learned(
    rows.filter(r=>r.panel===k && r.condition==="white12"),"median"));
  const x=model.diffuse(a), y=model.diffuse(b), perfect=model.emission(0);
  const arms=[
    ["ideal",perfect,perfect],["A to A",a,a],["B to B",b,b],["A to B",a,b],
    ["B to A",b,a],["diffuse A",x,x],["diffuse B",y,y],["diffuse A to B",x,y]
  ];
  const out=[];
  for (const repeat of [.1,.4,.7,.8]) {
    for (const [arm,p,q] of arms) {
      const population=model.score(model.switches(model.pairs(p,repeat)).table,
                                   model.switches(model.pairs(q,repeat)).table);
      const estimate=trial(p,q,repeat,draws,seed+out.length);
      out.push({repeat,arm,population,estimate});
    }
  }
  return {draws,seed,out};
}
module.exports = {rng,sampling,sample,trial,experiment};
if (require.main === module) {
  if (process.argv.length!==3) throw Error("Pass a panel output file");
  const text=require("node:fs").readFileSync(process.argv[2],"utf8").trim().replace(/^\uFEFF/,"");
  console.log(JSON.stringify(experiment(text.split(/\r?\n/).map(row=>JSON.parse(row)))));
}
