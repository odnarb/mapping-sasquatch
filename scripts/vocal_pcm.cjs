// Small, deterministic signal controls. No microphone, model, or network access.
// Mono PCM16, 8 kHz. Run with the companion vocal_digit_consensus.cjs.
"use strict";

function pcm(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length);
  const name = i => String.fromCharCode(...bytes.subarray(i, i + 4));
  const size = i => view.getUint32(i, true);
  if (bytes.length < 44 || name(0) !== "RIFF" || name(8) !== "WAVE" ||
      size(4) + 8 !== bytes.length) throw Error("Invalid RIFF length or type");
  let fmt = false, data;
  for (let p = 12; p < bytes.length;) {
    if (p + 8 > bytes.length) throw Error("Truncated chunk");
    const n = size(p + 4), s = p + 8;
    if (s + n + n % 2 > bytes.length) throw Error("Incomplete data");
    if (name(p) === "fmt ") {
      if (fmt || n < 16 || size(s) !== 65537 || size(s + 4) !== 8000 ||
          size(s + 8) !== 16000 || size(s + 12) !== 1048578) throw Error("Need mono 8k PCM16");
      fmt = true;
    } else if (name(p) === "data") {
      if (data || n % 2 || n < 400) throw Error("Need a single PCM chunk of at least 25 ms");
      data = Float64Array.from({length:n/2}, (_, i) => view.getInt16(s+2*i, true)/32768);
    }
    p = s + n + n % 2;
  }
  if (!fmt || !data || !data.some(x => x !== 0)) throw Error("Empty waveform");
  return data;
}

const hann = Float64Array.from({length:200}, (_, i) => .5 - .5 * Math.cos(2*Math.PI*i/199));
const cos = Float64Array.from({length:128}, (_, i) => Math.cos(2*Math.PI*i/256));
const sin = Float64Array.from({length:128}, (_, i) => Math.sin(2*Math.PI*i/256));
function power(frame) {
  if (frame.length !== 200) throw Error("Expected 25 ms");
  const x = new Float64Array(256), y = new Float64Array(256);
  for (let i = 0, j = 0; i < 200; i++) {
    x[j] = frame[i] * hann[i];
    let bit = 128;
    while (j & bit) { j ^= bit; bit >>= 1; }
    j ^= bit;
  }
  for (let n = 1; n <= 128; n *= 2) {
    for (let start = 0; start < 256; start += 2*n) {
      for (let k = 0; k < n; k++) {
        const t = k*128/n, i = start+k, j = i+n;
        const a = x[j]*cos[t] + y[j]*sin[t], b = y[j]*cos[t] - x[j]*sin[t];
        x[j] = x[i]-a; y[j] = y[i]-b;
        x[i] += a; y[i] += b;
      }
    }
  }
  return Float64Array.from({length:129}, (_, i) => x[i]*x[i]+y[i]*y[i]);
}

const edges = Array.from({length:26}, (_, i) =>
  700*((1+60/700)*Math.pow((700+3900)/(700+60), i/25)-1)*256/8000);
const basis = Array.from({length:12}, (_, c) => Float64Array.from({length:24}, (_, k) =>
  Math.cos(Math.PI*(k+.5)*(c+1)/24)/Math.sqrt(12)));

function unit(a) {
  let ss = 0;
  for (const e of a) ss += e*e;
  const norm = Math.sqrt(Math.max(ss, 1e-18));
  return a.map(x => x/norm);
}

function describe(samples) {
  if (samples.length < 200 || !samples.every(Number.isFinite)) throw Error("Bad samples");
  const mel = [], mfcc = [];
  for (let start=0; start+200<=samples.length; start+=80) {
    const bins = power(samples.subarray(start, start+200));
    let m = new Float64Array(24);
    for (let i=0; i<24; i++) {
      const a = edges[i], b = edges[i+1], c = edges[i+2];
      for (let k=Math.ceil(a); k<c; k++) {
        m[i] += bins[k]*Math.min((k-a)/(b-a), (c-k)/(c-b));
      }
    }
    const floor = Math.max(...m)*1e-6 + 1e-18;
    m = m.map(x => Math.log(x+floor));
    const mean = m.reduce((a,b) => a+b, 0)/24;
    m = m.map(x => x-mean);
    mel.push(unit(m));
    mfcc.push(unit(Float64Array.from(basis, v => v.reduce((a,b,k) => a+b*m[k],0))));
  }
  const at = i => mfcc[Math.min(mfcc.length-1, Math.max(0,i))];
  const dynamic = mfcc.map((v,i) => unit(Float64Array.of(...v, ...v.map((_,k) =>
    (2*(at(i+2)[k]-at(i-2)[k])+at(i+1)[k]-at(i-1)[k])/5))));
  return {mel, mfcc, dynamic};
}

// Symmetric step weights. A diagonal costs two local distances.
// The denominator is constant for every complete path.
function distance(a,b) {
  if (!a.length || !b.length || a[0].length !== b[0].length) throw Error("Invalid contours");
  const m = a.length, n = b.length;
  let prev = new Float64Array(n+1).fill(Infinity), now = new Float64Array(n+1);
  prev[0] = 0;
  const band = .25 + 1/Math.min(m,n);
  for (let i=1; i<=m; i++) {
    now.fill(Infinity);
    const first = Math.max(1,Math.ceil(n*(i/m-band)-1e-9));
    const last = Math.min(n,Math.floor(n*(i/m+band)+1e-9));
    const x = a[i-1];
    for (let j=first; j<=last; j++) {
      const y = b[j-1];
      let d = 0;
      for (let k=0; k<x.length; k++) { const z = x[k]-y[k]; d += z*z; }
      now[j] = d + Math.min(prev[j],now[j-1],prev[j-1]+d);
    }
    const swap = prev; prev = now; now = swap;
  }
  return prev[n]/(m+n);
}

module.exports = {pcm, power, describe, distance};
