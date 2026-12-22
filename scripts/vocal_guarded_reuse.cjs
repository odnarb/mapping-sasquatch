// Offline sensitivity check for a proposed relation between two PCM clocks.
// No inference of source identity. Priors, edits and alignment choices may
// already depend on these samples. A match is not independent replication.
// The public regression fixtures use 8 kHz. Caller supplies sample rates and
// origin samples on a common nominal rate. 'ratio' is target / source time.
"use strict";
function interp(x,t) {
  const i=Math.floor(t);
  if(i<0 || i+1>=x.length) throw Error("Interpolation out of bounds");
  return x[i]+(t-i)*(x[i+1]-x[i]);
}
function overlap(a,b) {return a[0]<b[1] && b[0]<a[1];}
function correlation(x,y,difference=false) {
  if(x.length!==y.length || x.length<3) throw Error("Mismatched sizes");
  let sx=0,sy=0,xx=0,yy=0,xy=0;
  const first=difference?1:0, n=x.length-first;
  for(let i=first;i<x.length;i++) {
    const u=difference?x[i]-x[i-1]:x[i],v=difference?y[i]-y[i-1]:y[i];
    sx+=u; sy+=v; xx+=u*u; yy+=v*v; xy+=u*v;
  }
  xx-=sx*sx/n; yy-=sy*sy/n;
  return Math.min(xx,yy)<n*1e-10 ? 0 : (xy-sx*sy/n)/Math.sqrt(xx*yy);
}
function finite(x,range) {
  for(let i=range[0];i<range[1];i++) if(!Number.isFinite(x[i])) return false;
  return true;
}
function lag(x,y,q,pad,sr) {
  const n=x.length, size=2*pad+1;
  if(q-pad<0 || q+pad+n>y.length) throw Error("Registration out of bounds");
  if(!finite(x,[0,n]) || !finite(y,[q-pad,q+pad+n])) return null;
  let xx=0, mean=0;
  for(const v of x) mean+=v/n;
  const z=x.map(v=>v-mean);
  for(const v of z) xx+=v*v;
  if(xx<n*1e-10) return null;
  const a=new Float64Array(size);
  let s=0,ss=0,k=0;
  for(let i=0;i<n;i++) {const t=y[q-pad+i];s+=t;ss+=t*t;}
  for(let j=0;j<size;j++) {
    const start=q-pad+j;
    let xy=0;
    for(let i=0;i<n;i++) xy+=z[i]*y[start+i];
    const yy=ss-s*s/n;
    a[j]=yy<n*1e-10 ? 0 : Math.abs(xy/Math.sqrt(xx*yy));
    if(!Number.isFinite(a[j])) return null;
    if(a[j]>a[k]) k=j;
    if(j<size-1) {
      const u=y[start+n],v=y[start];
      s+=u-v; ss+=u*u-v*v;
    }
  }
  if(a[k]===0 || !Number.isFinite(a[k])) return null;
  let next=0, delta=0;
  for(let j=0;j<size;j++) if(Math.abs(j-k)>=Math.ceil(.002*sr)) next=Math.max(next,a[j]);
  if(k>0 && k<size-1) {
    const curve=a[k-1]-2*a[k]+a[k+1];
    if(curve<0) delta=.5*(a[k-1]-a[k+1])/curve;
  }
  if(!Number.isFinite(delta) || !Number.isFinite(a[k]-next)) return null;
  return {offset:k-pad+delta,best:a[k],margin:a[k]-next,edge:k===0||k===size-1};
}
function fit(rows) {
  if(rows.length<2) throw Error("Two or more fits required");
  const mid=rows.reduce((s,z)=>s+z.center,0)/rows.length;
  const level=rows.reduce((s,z)=>s+z.offset,0)/rows.length;
  let xy=0,xx=0;
  for(const v of rows) {xy+=(v.center-mid)*(v.offset-level);xx+=(v.center-mid)**2;}
  if(!xx) throw Error("Equal registration times");
  const drift=xy/xx;
  return {slope:1+drift,intercept:level-drift*mid};
}
function verify(x,y,{sr=8000,a,b,ratio=1,count=5,masksA=[],masksB=[],same=x.buffer===y.buffer}={}) {
  if (!Number.isInteger(sr) || sr<8000 || sr>96000 || !Number.isFinite(ratio) || !(ratio>=.975 && ratio<=1.025) ||
      !Number.isInteger(a) || !Number.isInteger(b) || !Number.isInteger(count) || count<2 ||
      count>100 || !(x instanceof Float64Array) || !(y instanceof Float64Array))
    throw Error("Check PCM arrays, integer origins, rate or count");
  if(x.buffer===y.buffer && (x.byteOffset!==y.byteOffset || !same))
    throw Error("Use a single full array and shared clock for self-comparisons");
  for(const mask of [...masksA,...masksB])
    if(!Array.isArray(mask)||mask.length!==2||!mask.every(Number.isInteger)||mask[0]>=mask[1])
      throw Error("Invalid half-open sample mask");
  const ms=n=>Math.round(sr*n/1000);
  const step=ms(170),pad=ms(30),size=ms(35),hold=ms(75),duration=ms(55);
  const fits=[],scores=[];
  const blocked=(arm,range)=>{
    const masks=same?[...masksA,...masksB]:arm==="a"?masksA:masksB;
    return range[0]<0 || range[1]>(arm==="a"?x:y).length || masks.some(m=>overlap(m,range));
  };
  const skip=reason=>({status:"excluded",reason});
  // Each source interval includes both raw interpolation neighbors.
  for(let i=0;i<count;i++) {
    const t=i*step;
    const left=[Math.floor(a+t/ratio),Math.floor(a+(t+size-1)/ratio)+2];
    const right=[b+t-pad,b+t+pad+size];
    if(blocked("a",left)||blocked("b",right)) return skip("registration bounds or mask");
    if(!finite(x,left) || !finite(y,right)) return skip("invalid registration samples");
    fits.push({t,left,right});
  }
  for(const f of fits) {
    const probe=Float64Array.from({length:size},(_,j)=>interp(x,a+(f.t+j)/ratio));
    const r=lag(probe,y,b+f.t,pad,sr);
    if(!r) return skip("unmeasurable registration");
    Object.assign(f,r,{center:f.t+(size-1)/2});
  }
  const model=fit(fits);
  if(!Number.isFinite(model.intercept) || !Number.isFinite(model.slope) || !(model.slope>0)) return skip("invalid fit");
  const pos=t=>a+(t-model.intercept)/(ratio*model.slope);
  for(const f of fits) {
    const t=f.t+hold;
    const left=[Math.floor(pos(t)),Math.floor(pos(t+duration-1))+2];
    const right=[b+t,b+t+duration];
    if(blocked("a",left)||blocked("b",right)) return skip("score bounds or mask");
    if(fits.some(q=>overlap(q.left,left)||overlap(q.right,right)||
        (same&&(overlap(q.right,left)||overlap(q.left,right))))) return skip("shared fit support");
    if(same && (overlap(left,right)||scores.some(q=>overlap(q.left,right)||overlap(q.right,left))))
      return skip("shared score support");
    if(!finite(x,left) || !finite(y,right)) return skip("invalid score samples");
    scores.push({t,left,right});
  }
  for(const s of scores) {
    const xx=Float64Array.from({length:duration},(_,j)=>interp(x,pos(s.t+j)));
    const yy=y.subarray(...s.right);
    const r=correlation(xx,yy),d=correlation(xx,yy,true);
    if(!Number.isFinite(r+d)) return skip("invalid samples");
    Object.assign(s,{r,d,pass:Math.abs(r)>=.70&&Math.abs(d)>=.50&&r*d>0});
  }
  const pass=scores.every(s=>s.pass);
  const ambiguous=fits.some(f=>f.edge||f.margin<.05);
  const status=ambiguous?"ambiguous":pass?"supported":"below";
  return {status,pass,ambiguous,model,fits,scores};
}
module.exports={interp,overlap,correlation,lag,fit,verify};
