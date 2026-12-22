// Sensitivity check for the threshold used by vocal_digit_consensus.cjs.
// Run: node scripts/vocal_digit_panels.cjs PATH_TO_RECORDINGS
// Same FSDD revision, same 6 voices, different takes. Strictly beating the
// r-th smallest of 20 corresponds to r/21 on a fresh continuous exchangeable
// score, not (r-1)/20. Clustering here prevents treating that as a guarantee.
"use strict";
const dsp = require("./vocal_pcm.cjs");
const bench = require("./vocal_digit_consensus.cjs");
const panels = [[23,34,45],[17,29,41]];
const voices = bench.voices.map((_,i) => i);
function threshold(rows,v,pool,gate,rank) {
  if (![1,2].includes(rank)) throw Error("Use rank 1 or 2");
  const {cal,refs} = bench.split(v);
  const absent = cal.flatMap(s => Array.from({length:10},(_,d) =>
    bench.evidence(bench.ranking(rows[s*10+d],refs,pool,d),gate)));
  return absent.sort((a,b) => a-b)[rank-1];
}
function rules(rows) {
  const cuts = {};
  for (const pool of ["one","best","median"]) {
    for (const gate of ["absolute","ratio"]) {
      for (const rank of [1,2]) {
        cuts[[pool,gate,rank]] = voices.map(v => threshold(rows,v,pool,gate,rank));
      }
    }
  }
  return cuts;
}
function score(rows,cuts) {
  const output = {};
  for (const [id,values] of Object.entries(cuts)) {
    const [p,g] = id.split(",");
    const folds = voices.map(v => bench.test(rows,v,p,g,values[v]));
    const count = k => folds.reduce((a,b) => a+b[k],0);
    output[id] = {closed:count("closed"),right:count("right"),wrong:count("wrong"),
      falseAlarm:count("falseAlarm"),folds};
  }
  return output;
}
function run(read, report) {
  const audio = {};
  const collect = takes => {
    for (const id of bench.keys(takes)) audio[id] = dsp.pcm(read(id+".wav"));
    bench.assertDistinct(audio);
  };
  const primary = {};
  for (const [index,[ref,cal,probe]] of panels.entries()) {
    collect([ref,cal]);
    const gallery = bench.features(audio,ref,"clean");
    const distances = (take,c,r) => bench.matrix(bench.features(audio,take,c,r),gallery,"dynamic");
    const locks = {};
    for (const c of ["white12","clean"]) {
      locks[c] = rules(distances(cal,c,0));
      if (!index) primary[c] = locks[c];
    }
    report({panel:index,takes:[ref,cal,probe],locks});
    collect([probe]);
    for (const c of ["white12","clean"]) {
      for (let r=0; r < (c === "white12" ? 5 : 1); r++) {
        const rows = distances(probe,c,r);
        const out = {panel:index,condition:c,repeat:r,own:score(rows,locks[c])};
        if (index) out.first = score(rows,primary[c]);
        report(out);
      }
    }
  }
}
module.exports = {threshold,rules,score,run};
if (require.main === module) {
  const fs = require("node:fs"), path = require("node:path");
  if (process.argv.length !== 3) throw Error("Pass the local FSDD recordings directory");
  run(k => fs.readFileSync(path.join(process.argv[2],k)),
      row => console.log(JSON.stringify(row)));
}
