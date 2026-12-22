// Expected apparent switch predictability caused by classification alone.
// No recording is synthesized. This computes a population matrix under a
// specified 10-state repeat process, using forced choices from a digit panel.
// It is not a field model or an estimate of a natural transition matrix.
"use strict";
const K = 10;
const seq = f => Array.from({length:K},(_,i) => f(i));
const grid = f => seq(i => seq(j => f(i,j)));
const total = row => row.reduce((a,b) => a+b,0);
function check(c) {
  if (!Array.isArray(c) || c.length !== K || !c.every(row => Array.isArray(row) &&
    row.length===K && row.every(x => Number.isFinite(x) && x>=0) &&
    Math.abs(total(row)-1)<1e-9)) throw Error("Invalid confusion matrix");
}
function emission(error, pair=false) {
  if (!(error >= 0 && error <= 1)) throw Error("Invalid error rate");
  return grid((i,j) => i===j ? 1-error : pair ? +(j===(i^1))*error : error/(K-1));
}
function diffuse(c) {
  check(c);
  return grid((i,j) => i===j ? c[i][i] : (1-c[i][i])/(K-1));
}
function learned(rows, pool="median", omit=[], alpha=0) {
  if (!Number.isFinite(alpha) || alpha<0 || !rows.length) throw Error("Invalid panel");
  const counts = grid(() => alpha);
  for (const r of rows) {
    // Classification choices include rejected predictions. A tied label is
    // not a class. Do not silently omit it or join across missing labels.
    const folds = r.own[[pool,"absolute",2]].folds;
    if (folds.length!==6) throw Error("Missing speakers");
    folds.forEach((f,v) => {
      if (omit.includes(v)) return;
      if (f.choices.length!==K) throw Error("Missing digits");
      f.choices.forEach((d,i) => {
        if (!Number.isInteger(d) || d<0 || d>=K) throw Error("Unresolved digit");
        counts[i][d]++;
      });
    });
  }
  if (!counts.every(row => total(row) > K*alpha)) throw Error("Empty calibration");
  return counts.map(row => row.map(x => x/total(row)));
}

// Stationary source is uniform. With probability repeat the latent state
// stays put. All distinct next states have probability q. Emissions at each
// step are conditionally independent draws from the corresponding row.
function pairs(c,repeat) {
  check(c);
  if (!Number.isFinite(repeat) || repeat < 0 || repeat > 1) throw Error("Repeat out of range");
  const q=(1-repeat)/(K-1);
  const margins=seq(j => total(c.map(row => row[j]))/K);
  return grid((i,j) => Math.max(0, K*q*margins[i]*margins[j] +
    (repeat-q)*total(c.map(row => row[i]*row[j]))/K));
}
function switches(joint) {
  const z=grid((i,j) => i===j ? 0 : joint[i][j]);
  const p=total(z.map(total));
  if (p<1e-12) throw Error("No switches");
  return {p, table:z.map(row=>row.map(x=>x/p))};
}

// Maximum-likelihood choice of a common destination popularity after
// excluding the current state. Half-counts are optional for finite tables.
function weights(matrix, alpha=0) {
  const a=seq(j => alpha+total(matrix.map(r=>r[j])));
  const d=matrix.map(total);
  let w=a.map(x => x/total(a));
  for (let iter=0;iter<10000;iter++) {
    const exposure=seq(i => d[i]/(1-w[i]));
    const denom=total(exposure) + K*alpha;
    const next=seq(i => a[i]===0 ? 0 : a[i]/(denom-exposure[i]));
    const norm=total(next);
    if (!Number.isFinite(norm) || norm<=0) break;
    const gap=Math.max(...seq(i => Math.abs(next[i]/norm-w[i])));
    w=next.map(x=>x/norm);
    if (gap<1e-12) return w;
  }
  throw Error("Ill-conditioned destination model");
}

function score(train,test,alpha=0,prior=0) {
  const w=weights(train,alpha);
  const den=total(test.map(total));
  if (!(den>0)) throw Error("Missing test transitions");
  let gain=0;
  for (let i=0;i<K;i++) {
    const n=total(train[i]);
    for (let j=0;j<K;j++) {
      if (test[i][j]===0) continue;
      const base=w[j]/(1-w[i]);
      const model=(train[i][j]+prior*base)/(n+prior);
      if (!(base>0 && model>0)) throw Error("Unseen transition, smooth the model");
      gain+=test[i][j]*Math.log2(model/base);
    }
  }
  return gain/den;
}
function predict(c,repeat) {
  const joint=pairs(c,repeat);
  const {p,table}=switches(joint);
  return {accuracy:total(seq(i => c[i][i]))/K, switchRate:p, gain:score(table,table),
    asymmetry:Math.max(...grid((i,j)=>Math.abs(table[i][j]-table[j][i])).flat())};
}

function run(rows) {
  const panels=[0,1].map(id => {
    const set=rows.filter(r=>r.panel===id && r.condition==="white12");
    if (set.length!==5 || ![0,1,2,3,4].every(k=>set.some(r=>r.repeat===k)))
      throw Error("Need both panels and all five repeats");
    return set;
  });
  const output=[];
  for (const pool of ["one","best","median"]) {
    for (const alpha of [0,.5]) {
      for (const omit of [[],[0],[1],[2],[3],[4],[5]]) {
        const conf=panels.map(rows=>learned(rows,pool,omit,alpha));
        for (const repeat of [.1,.4,.7,.8]) {
          const results=conf.map(c => ({measured:predict(c,repeat),
            diffuse:predict(diffuse(c),repeat)}));
          output.push({pool,alpha,omit,repeat,results});
        }
      }
    }
  }
  return output;
}
module.exports = {emission,diffuse,learned,pairs,switches,weights,score,predict,run};
if (require.main === module) {
  // Pass the complete JSON lines output from vocal_digit_panels.cjs.
  if (process.argv.length !== 3) throw Error("Pass a panel output file");
  const data=require("node:fs").readFileSync(process.argv[2],"utf8").trim().replace(/^\uFEFF/,"");
  const rows=data.split(/\r?\n/).map(row => JSON.parse(row));
  console.log(JSON.stringify(run(rows)));
}
