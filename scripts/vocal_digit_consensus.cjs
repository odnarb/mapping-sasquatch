// FSDD (CC BY-SA 4.0), https://github.com/Jakobovski/free-spoken-digit-dataset
// Revision 26eb9aaf76e81b692f806f9140c2d2777410d7a1. No recordings bundled.
// Node 20+: node scripts/vocal_digit_consensus.cjs PATH_TO_RECORDINGS
// A calibrated panel has three gallery voices, two calibration voices and
// a sixth evaluation voice. Rotations share voices, digits and recordings.
// Removing the true class constructs the absent search on the same probe.
"use strict";
const dsp = require("./vocal_pcm.cjs");
const voices = ["george","jackson","lucas","nicolas","theo","yweweler"];
const methods = ["mel","mfcc","dynamic"];
const digits = Array.from({length:10}, (_, k) => k);
const range = Array.from({length:60}, (_, k) => k);
const name = (i, take) => [i%10, voices[Math.floor(i/10)], take].join("_");
const keys = takes => takes.flatMap(t => range.map(i => name(i,t)));

function distort(x, condition, seed) {
  if (condition === "clean") return x;
  if (condition === "white12" || condition === "white0") {
    let state = seed >>> 0;
    const u = () => {
      state = (Math.imul(1664525,state) + 1013904223) >>> 0;
      return (state + .5) / 4294967296;
    };
    const noise = x.map(() => Math.sqrt(-2*Math.log(u()))*Math.cos(2*Math.PI*u()));
    const sum = z => z.reduce((a,b) => a+b*b,0);
    const scale = Math.sqrt(sum(x)/sum(noise)) * (condition === "white12" ? 10**(-12/20) : 1);
    return x.map((v,i) => v + scale*noise[i]);
  }
  if (condition === "echo") {
    return x.map((v,i) => v + .6*(x[i-224]||0) - .3*(x[i-504]||0));
  }
  if (condition === "slow") {
    return Float64Array.from({length:Math.floor((x.length-1)/.9)}, (_,i) => {
      const t = i*.9, j = Math.floor(t);
      return x[j]+(t-j)*(x[j+1]-x[j]);
    });
  }
  throw Error("Unknown condition");
}

function split(v) {
  const next = i => (v+i)%6;
  return {cal:[next(1),next(2)], refs:[next(3),next(4),next(5)]};
}

// Rows contain 10 scores per exemplar voice, with smaller distances preferred.
function ranking(row, refs, rule, drop = -1) {
  if (!["one","best","median"].includes(rule)) throw Error("Unknown pool");
  return digits.filter(d => d !== drop).map(d => {
    const values = refs.map(s => row[10*s+d]);
    if (values.length !== 3 || !values.every(x => Number.isFinite(x) && x >= 0))
      throw Error("Incomplete panel");
    const d0 = rule === "one" ? values[0] :
      values.sort((a,b) => a-b)[rule === "best" ? 0 : 1];
    return {d, score:d0};
  }).sort((a,b) => a.score-b.score);
}
function evidence(list, rule) {
  if (rule === "absolute") return list[0].score;
  if (rule === "ratio") return list[1].score === 0 ? 1 : list[0].score/list[1].score;
  throw Error("Unknown gate");
}
function unique(list) {
  return list[0].score < list[1].score;
}
function calibrate(rows, v, pool, gate) {
  const {cal, refs} = split(v);
  const absent = cal.flatMap(s => digits.map(d =>
    evidence(ranking(rows[10*s+d],refs,pool,d),gate)));
  // Strictly less than the second of 20. At most one empirical false accept.
  return absent.sort((a,b) => a-b)[1];
}
function test(rows, v, pool, gate, cut) {
  const {refs} = split(v);
  let closed = 0, right = 0, wrong = 0, falseAlarm = 0;
  const choices = [];
  for (const d of digits) {
    const row = rows[10*v+d];
    const a = ranking(row,refs,pool), b = ranking(row,refs,pool,d);
    const ok = unique(a) && a[0].d === d;
    const pass = unique(a) && evidence(a,gate) < cut;
    closed += +ok;
    right += +(ok && pass);
    wrong += +(!ok && pass);
    falseAlarm += +(unique(b) && evidence(b,gate) < cut);
    choices.push(unique(a) ? a[0].d : -1);
  }
  return {cut, closed, right, wrong, falseAlarm, choices};
}
function features(audio, take, condition, rep=0) {
  return range.map(i => dsp.describe(distort(audio[name(i,take)],condition,
    79463 + take*100003 + i*15331 + rep*211)));
}
function matrix(probes, gallery, method) {
  return probes.map((x,i) => gallery.map((y,j) =>
    Math.floor(i/10) === Math.floor(j/10) ? null : dsp.distance(x[method],y[method])));
}
const specs = methods.flatMap(m => ["one","best","median"].flatMap(p =>
  ["absolute","ratio"].map(g => [m,p,g])));
function lock(dev, gallery) {
  const table = {};
  for (const m of methods) {
    const rows = matrix(dev,gallery,m);
    for (const [k,p,g] of specs) if (k === m)
      table[[m,p,g]] = voices.map((_,v) => calibrate(rows,v,p,g));
  }
  return table;
}
function assess(probes, gallery, table) {
  const result = {};
  for (const m of methods) {
    const rows = matrix(probes,gallery,m);
    for (const [k,p,g] of specs) if (k === m) {
      const folds = voices.map((_,v) => test(rows,v,p,g,table[[m,p,g]][v]));
      const count = key => folds.reduce((a,f) => a+f[key],0);
      result[[m,p,g]] = {closed:count("closed"),right:count("right"),
        wrong:count("wrong"),falseAlarm:count("falseAlarm"),folds};
    }
  }
  return result;
}

module.exports = {split, ranking, evidence, calibrate, test, distort, features, matrix, keys,
  lock, assess, voices, methods, specs};

function assertDistinct(audio) {
  const seen = new Map();
  for (const [key,x] of Object.entries(audio)) {
    const bucket = seen.get(x.length) || [];
    for (const [id,y] of bucket)
      if (x.every((s,i) => s === y[i])) throw Error("Identical PCM: "+id+" and "+key);
    bucket.push([key,x]);
    seen.set(x.length,bucket);
  }
}

function experiment(read, report) {
  const audio = {};
  // Compute both sets of thresholds before reading any test probe.
  const collect = takes => {
    for (const k of keys(takes)) audio[k] = dsp.pcm(read(k+".wav"));
    assertDistinct(audio);
  };
  collect([23,34]);
  const gallery = features(audio,23,"clean");
  const cuts = {};
  for (const c of ["clean","white12"]) cuts[c] = lock(features(audio,34,c),gallery);
  report({takes:[23,34,45], voices, cuts, trialsPerFold:10});
  collect([45]);
  for (const c of ["white12","clean","white0","echo","slow"]) {
    const source = c.startsWith("white") ? "white12" : "clean";
    for (let r=0; r < (c === "white12" ? 5 : 1); r++) {
      const result = assess(features(audio,45,c,r),gallery,cuts[source]);
      report({condition:c, calibration:source, repeat:r, result});
    }
  }
}
module.exports.assertDistinct = assertDistinct;
module.exports.experiment = experiment;
if (require.main === module) {
  const fs = require("node:fs"), path = require("node:path");
  if (process.argv.length !== 3) throw Error("Pass a local FSDD recordings directory");
  experiment(k => fs.readFileSync(path.join(process.argv[2],k)),
             row => console.log(JSON.stringify(row)));
}
