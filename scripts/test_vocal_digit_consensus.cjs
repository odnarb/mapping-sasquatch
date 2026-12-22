// node scripts/test_vocal_digit_consensus.cjs
"use strict";
const dsp = require("./vocal_pcm.cjs");
const bench = require("./vocal_digit_consensus.cjs");
let checks = 0;
function check(ok, msg) {
  if (!ok) throw Error(msg);
  checks++;
}
function rejects(fn) {
  try { fn(); } catch (e) { return true; }
  return false;
}
const samples = Float64Array.from({length:600}, (_,i) => Math.sin(Math.PI*i/8));
function wav() {
  const buf = new Uint8Array(44+2*samples.length);
  const v = new DataView(buf.buffer);
  const tag = (p,t) => buf.set(Array.from(t,x=>x.charCodeAt(0)),p);
  tag(0,"RIFF"); tag(8,"WAVE"); tag(12,"fmt "); tag(36,"data");
  for (const [i,x] of [[4,buf.length-8],[16,16],[24,8000],[28,16000],[40,buf.length-44]])
    v.setUint32(i,x,true);
  for (const [i,x] of [[20,1],[22,1],[32,2],[34,16]]) v.setUint16(i,x,true);
  samples.forEach((s,i) => v.setInt16(44+2*i,Math.round(s*16000),true));
  return buf;
}
const input = wav();
const pcm = dsp.pcm(input);
check(pcm.length === 600 && pcm[4] === 16000/32768 && pcm[12] === -pcm[4],"decode");
const copied = new Uint8Array(input.length+5);
copied.set(input,5);
check(dsp.pcm(copied.subarray(5))[4] === pcm[4],"respect view offset");
for (const pos of [0,4,8,12,16,20,22,24,28,32,34,36,40]) {
  const bad = input.slice();
  bad[pos] ^= 1;
  check(rejects(() => dsp.pcm(bad)), "header "+pos);
}
check(rejects(() => dsp.pcm(wav().fill(0,44))),"silence");
check(rejects(() => bench.assertDistinct({x:pcm,y:pcm.slice()})),"same samples");
const frame = samples.slice(0,200), power = dsp.power(frame);
check(power.indexOf(Math.max(...power)) === 16,"500 Hz");
let err = 0;
for (let k=0;k<=128;k++) {
  let re=0, im=0;
  frame.forEach((x,i) => {
    const y = x*(.5-.5*Math.cos(2*Math.PI*i/199));
    re += y*Math.cos(2*Math.PI*k*i/256);
    im -= y*Math.sin(2*Math.PI*k*i/256);
  });
  err = Math.max(err,Math.abs(re*re+im*im-power[k]));
}
check(err < 1e-8,"direct Fourier comparison");
const u = dsp.describe(samples), scaled = dsp.describe(samples.map(y => -.4*y));
for (const method of bench.methods) {
  const a = u[method], b = scaled[method];
  check(a.length === 6 && a.every(v => v.every(Number.isFinite)),method);
  check(dsp.distance(a,a) === 0, "self");
  check(dsp.distance(a,b) < 1e-14,"level and sign");
  check(Math.abs(dsp.distance(a,b.slice(2))-dsp.distance(b.slice(2),a)) < 1e-10,"symmetry");
}
check(dsp.distance([[1],[2]],[[1],[1],[2]]) === 0,"zero cost stretch");
check(dsp.distance([[1]],[[3]]) === 4,"squared difference");
check(rejects(() => dsp.distance([],[[1]])),"empty sequence");
check(bench.keys([23,34,45]).length === 180,"panel");
for (let v=0;v<6;v++) {
  const {cal,refs} = bench.split(v);
  check(new Set([v,...cal,...refs]).size===6,"holdout");
}
const row = Array(60).fill(3);
row[0]=.1; row[10]=.3; row[20]=.5;
row[2]=.2; row[12]=.2; row[22]=.2;
check(bench.ranking(row,[0,1,2],"best")[0].d===0,"nearest");
check(bench.ranking(row,[0,1,2],"median")[0].d===2,"median");
check(bench.ranking(row,[0,1,2],"median",2)[0].d===0,"remove correct class");
check(bench.evidence([{score:0},{score:0}],"ratio")===1,"tie");
const rows = Array.from({length:60},(_,i) =>
  Array.from({length:60},(_,j) => i%10 === j%10 ? 0 : 1 + (i%20)/100));
const cut = bench.calibrate(rows,0,"median","absolute");
check(cut===1.01,"second of twenty");
const score = bench.test(rows,0,"median","absolute",cut);
check(score.closed===10 && score.right===10 && score.falseAlarm===0,"exact labels, tied decoys");
for (const r of rows) r.fill(0);
check(bench.test(rows,0,"best","absolute",cut).right===0,"tie rejection");
const noisy = bench.distort(samples,"white12",7);
const db = 10*Math.log10(samples.reduce((s,y)=>s+y*y,0)/
  samples.reduce((s,y,i)=>s+(y-noisy[i])**2,0));
check(Math.abs(db-12)<1e-8,"noise level");
check(bench.distort(samples,"slow",1).every(Number.isFinite),"slow interpolation");
console.log(checks+" checks passed");
module.exports = checks;
