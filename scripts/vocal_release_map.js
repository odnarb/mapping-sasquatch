// Offline, unblinded release viewer. Open vocal_release_map.html locally.
// No uploads, remote resources, saved state or automatic audio playback.
"use strict";
(function () {
const demo={clocks:{Alpha:{seconds:90},Beta:{seconds:77}},routes:[
  {a:"Alpha",b:"Beta",begin:9,end:43,rate:.993,offset:17,core:[[12,21],[28,30],[35,40]],
    median:.88,displaced:.18,n:22},
  {a:"Alpha",b:"Alpha",begin:1,end:4,rate:1,offset:70,core:[],median:.74,displaced:.21,n:6},
  {a:"Beta",b:"Alpha",begin:10,end:22,rate:1.006,offset:-11,core:[[13,16],[17,20]],
    median:.91,displaced:.22,n:12}]};
const finite=Number.isFinite;
const clamp=(v,l,h)=>Math.max(l,Math.min(v,h));
function valid(ok,message) { if(!ok) throw Error(message); }
function graph(raw) {
  valid(raw && raw.clocks && !Array.isArray(raw.clocks) && Array.isArray(raw.routes) &&
        raw.routes.length<=50000,"Choose an edit graph with a route list.");
  const clocks=new Map(Object.entries(raw.clocks).map(([id,entry])=>{
    valid(id.length>0 && id.length<=160 && entry && finite(entry.seconds) &&
      entry.seconds>0 && entry.seconds<=864000,"Invalid release clock.");
    return [id,entry.seconds];
  }));
  const routes=raw.routes.map((r,index)=>{
    valid(r && clocks.has(r.a) && clocks.has(r.b) &&
      [r.begin,r.end,r.offset,r.rate].every(finite) && r.rate>0 &&
      r.rate<10 && r.end>r.begin && Array.isArray(r.core),"Invalid clock mapping.");
    const sizeA=clocks.get(r.a),sizeB=clocks.get(r.b);
    const left=Math.max(0,r.begin,-r.offset/r.rate);
    const right=Math.min(sizeA,r.end,(sizeB-r.offset)/r.rate);
    valid(left<right && finite(left) && finite(right),"Route outside both clocks.");
    const core=r.core.map(pair=>{
      valid(Array.isArray(pair)&&pair.length===2&&pair.every(finite)&&pair[1]>pair[0],
        "Invalid strong interval.");
      return [Math.max(left,pair[0]),Math.min(right,pair[1])];
    }).filter(p=>p[0]<p[1]).sort((a,b)=>a[0]-b[0]);
    return {a:r.a,b:r.b,rate:r.rate,offset:r.offset,begin:r.begin,end:r.end,left,right,
      sizeA,sizeB,core,index,median:r.median,displaced:r.displaced};
  });
  return {routes,clocks};
}
function map(r,t) {return clamp(t*r.rate+r.offset,0,r.sizeB);}
function position(r,seconds) {
  const a=clamp(seconds,r.left,r.right);
  return {a,b:map(r,a),strong:r.core.some(p=>p[0]<=a&&a<p[1])};
}
function nextCore(r,t) {
  if (!r.core.length) return r.left;
  return (r.core.find(p=>p[0]>t+.002)||r.core[0])[0];
}
function spans(r,side) {
  const project=side==="a"?x=>x/r.sizeA:x=>map(r,x)/r.sizeB;
  return [[r.left,r.right],...r.core].map(([x,y])=>[project(x),project(y)]);
}
function clock(t) {
  const ms=Math.round(t*1000);
  return Math.floor(ms/60000)+":"+String(Math.floor(ms/1000)%60).padStart(2,"0")+
    "."+String(ms%1000).padStart(3,"0");
}
function checks(data,g,digest) {
  valid(typeof digest==="string" && /^[a-f0-9]{64}$/.test(digest) &&
    data && data.graph_sha256===digest && Array.isArray(data.results) &&
    data.results.length===g.routes.length,"The channel report belongs to another graph.");
  return data.results.map((t,i)=>{
    const r=g.routes[i];
    valid(t && ["a","b","begin","end","rate","offset"].every(k=>r[k]===t[k]) &&
      t.samples && t.samples["0"],"Mismatched route in channel report.");
    const run=s=>{valid(s && Array.isArray(s.runs),"Invalid channel report.");
      return s.runs.length;};
    const main=run(t.samples["0"]);
    const shifted=Object.entries(t.samples).filter(([k,v])=>Number(k)!==0 && run(v)>0).length;
    return {main,shifted};
  });
}
function csv(text) {
  const rows=[],input=text.replace(/^\uFEFF/,"");
  let field="",row=[],quoted=false;
  for(let i=0;i<input.length;i++) {
    const x=input[i];
    if(x==='"') {
      if(quoted && input[i+1]==='"') {field+='"';i++;}
      else quoted=!quoted;
    } else if(!quoted && (x===","||x==="\r"||x==="\n")) {
      row.push(field); field="";
      if(x!==",") {
        if(row.length>1 || row[0]) rows.push(row);
        row=[];
        if(x==="\r" && input[i+1]==="\n") i++;
      }
    } else field+=x;
  }
  valid(!quoted,"Inventory has an unclosed field.");
  if(row.length || field) rows.push([...row,field]);
  return rows;
}
function inventory(text,g) {
  const [header,...body]=csv(text);
  valid(header && ["id","seconds","sha256"].every(k=>header.includes(k)) &&
    new Set(header).size===header.length,"Choose inventory.csv with hashes.");
  const index=new Map();
  for(const row of body) {
    const value=k=>row[header.indexOf(k)];
    const id=value("id"),hash=value("sha256");
    valid(row.length===header.length && g.clocks.has(id) && !index.has(id) &&
      /^[a-f0-9]{64}$/i.test(hash) && Math.abs(Number(value("seconds"))-g.clocks.get(id))<.001,
      "The inventory does not match this set of clocks.");
    index.set(id,hash.toLowerCase());
  }
  valid(index.size===g.clocks.size,"Some release clocks are absent from the inventory.");
  return index;
}
function filtered(g,mode,report) {
  return g.routes.filter(r=>mode==="all" || (mode==="self"&&r.a===r.b) ||
    (mode==="cross"&&r.a!==r.b) || (mode==="core"&&r.core.length) ||
    (mode==="check"&&report&&report[r.index].main));
}
function verified(index,id,digest) {
  return !!index && index.has(id) && index.get(id)===digest;
}
function mount(doc,api) {
  const el=k=>doc.getElementById(k);
  const put=(k,v)=>{el(k).textContent=v;};
  const insert=(node,tag,cls)=>{const z=doc.createElement(tag);z.className=cls;node.append(z);return z;};
  const event=(id,key,fn)=>el(id).addEventListener(key,fn);
  const say=(v,err=false)=>{put("status",v);el("status").className=err?"bad":"";};
  let g=graph(demo),rawGraph=null,report=null,index=null,r=null,pos=null;
  let generation=0,version={};
  const pool=new Map();
  let active=null,timer=null,playToken=0;
  function stop() {
    playToken++;
    if(timer!==null) api.clearTimeout(timer);
    timer=null;
    if(active) active.pause();
    active=null;
  }
  function clearAudio() {
    stop();
    for(const {url,audio} of pool.values()) {
      audio.removeAttribute("src"); audio.load(); api.URL.revokeObjectURL(url);
    }
    pool.clear();
    for(const side of ["A","B"]) el("file"+side).value="";
  }
  function enable() {
    for(const side of ["A","B"]) {
      const ok=!!(index && r);
      el("file"+side).disabled=!ok;
      el("play"+side).disabled=!(ok && pool.has(r[side.toLowerCase()]));
    }
  }
  function options(id,items) {
    const node=el(id);
    node.replaceChildren();
    for(const [v,label] of items) {
      const opt=insert(node,"option","");
      opt.value=v; opt.textContent=label;
    }
    node.disabled=items.length===0;
    node.value=items.length?items[0][0]:"";
  }
  function seek(t) {
    stop();
    if (!r) return;
    pos=position(r,t);
    el("time").value=String(Math.round((pos.a-r.left)/(r.right-r.left)*100000));
    el("time").setAttribute("aria-valuetext",clock(pos.a)+" and "+clock(pos.b));
    for(const name of ["A","B"]) {
      const v=pos[name.toLowerCase()];
      put("time"+name,clock(v));
      el("track"+name).lastElementChild.style.left=(v/r["size"+name]*100)+"%";
    }
    put("state",pos.strong?"Strong block":"Candidate only");
  }
  function select() {
    stop();
    r=el("route").value===""?null:g.routes[Number(el("route").value)];
    enable();
    el("empty").hidden=!!r; el("detail").hidden=!r;
    if(!r) {pos=null;return;}
    for(const side of ["A","B"]) {
      const k=side.toLowerCase(), track=el("track"+side);
      put("name"+side,side+"  /  "+r[k]); put("length"+side,clock(r["size"+side]));
      track.replaceChildren();
      spans(r,k).forEach(([x,y],j)=>{
        const b=insert(track,"span","band "+(j?"core":"route"));
        b.style.left=(x*100)+"%"; b.style.width=((y-x)*100)+"%";
      });
      insert(track,"span","pointer");
    }
    const value=v=>finite(v)?v.toFixed(3):"n/a";
    put("span",(r.right-r.left).toFixed(3)+" s");
    put("rate",r.rate.toFixed(6));
    put("correlation",value(r.median)+" / "+value(r.displaced));
    put("bounds","A   "+clock(r.left)+" to "+clock(r.right));
    el("jump").disabled=!r.core.length;
    const extra=report&&report[r.index];
    put("diag",r.core.length+" strong intervals. "+
      (extra?extra.main+" alternate-channel runs and "+extra.shifted+
       " displaced settings with runs. Sensitivity only.":"Optional channel report not loaded."));
    el("time").max="100000";
    seek(r.left);
  }
  function routes() {
    const rows=filtered(g,el("filter").value,report).filter(v=>v.a===el("source").value)
      .sort((x,y)=>x.left-y.left);
    options("route",rows.map(v=>[String(v.index),v.b+"   /   "+clock(v.left)+"   ·   "+
      (v.right-v.left).toFixed(1)+" s"]));
    select();
  }
  function refresh() {
    const rows=filtered(g,el("filter").value,report);
    const names=[...new Set(rows.map(v=>v.a))].sort();
    put("count",rows.length+" routes   /   "+names.length+" source clocks");
    options("source",names.map(k=>[k,k]));
    routes();
  }
  function reset(model,buffer) {
    generation++; version={};
    clearAudio(); g=model; rawGraph=buffer; report=null; index=null;
    for(const id of ["checks","index"]) {el(id).value="";el(id).disabled=!buffer;}
    el("filter").value="all"; el("filter").options[4].disabled=true;
    put("mode",buffer?"Local graph":"Example · synthetic");
    el("mode").className=buffer?"real":"";
    refresh();
  }
  async function digest(bytes) {
    valid(api.crypto && api.crypto.subtle,"This browser cannot verify files locally.");
    const result=await api.crypto.subtle.digest("SHA-256",bytes);
    return Array.from(new Uint8Array(result),v=>v.toString(16).padStart(2,"0")).join("");
  }
  function load(id,limit,fn) {
    event(id,"change",async()=>{
      const file=el(id).files[0]; if(!file) return;
      const chosenRoute=r;
      const current=generation, v=version[id]=(version[id]||0)+1;
      const fresh=()=>current===generation && version[id]===v;
      stop();
      try {
        valid(file.size<=limit*1048576,"File exceeds the "+limit+" MiB local limit.");
        const bytes=await file.arrayBuffer();
        if(fresh()) {
          if (id.startsWith("file")) valid(chosenRoute===r,"Route changed while reading.");
          await fn(bytes,file,fresh);
        }
      } catch(e) {
        if(fresh()) {
          el(id).value="";
          say("Could not replace selection. "+e.message+" Previous data remain active.",true);
          enable();
        }
      }
    });
  }
  function parse(bytes) {
    try { return JSON.parse(new api.TextDecoder().decode(bytes)); }
    catch {throw Error("Invalid JSON file.");}
  }
  load("graph",30,bytes=>{
    const model=graph(parse(bytes));
    reset(model,bytes);say("Graph loaded. Optional files must come from the same run.");
  });
  load("checks",64,async(bytes,file,fresh)=>{
    const hash=await digest(rawGraph);
    if(!fresh()) return;
    report=checks(parse(bytes),g,hash);
    el("filter").options[4].disabled=false;
    select(); say("Channel checks verified against the graph.");
  });
  load("index",8,bytes=>{
    const table=inventory(new api.TextDecoder().decode(bytes),g);
    clearAudio(); version.fileA=(version.fileA||0)+1; version.fileB=(version.fileB||0)+1;
    index=table; enable(); say("Clock IDs and durations match. Select local audio for playback.");
  });
  for(const side of ["A","B"]) {
    const k=side.toLowerCase();
    load("file"+side,256,async(bytes,file,fresh)=>{
      const route=r,id=r&&r[k],hash=await digest(bytes);
      if(!fresh()) return;
      valid(route && r===route && verified(index,id,hash),"Audio hash or selected route changed.");
      valid(!file.type || file.type.startsWith("audio/") || file.type==="application/octet-stream",
        "Choose an audio file.");
      if(!pool.has(id)) {
        const url=api.URL.createObjectURL(file);
        const audio=new api.Audio();
        audio.preload="metadata";
        audio.addEventListener("error",()=>{
          if(pool.get(id)?.audio!==audio) return;
          stop(); pool.delete(id); api.URL.revokeObjectURL(url); enable();
          say("The browser could not decode this file.",true);
        });
        pool.set(id,{url,audio});audio.src=url;
      }
      el("file"+side).value=""; enable(); say("Verified local recording for "+id+".");
    });
    event("play"+side,"click",async()=>{
      stop(); if(!r || !pos || !pool.has(r[k])) return;
      const audio=pool.get(r[k]).audio, at=pos[k];
      const end=k==="a"?r.right:map(r,r.right);
      if(end-at<.02) {say("Move the cursor before the end of this route.");return;}
      active=audio;
      const token=playToken;
      try {
        audio.currentTime=at; audio.playbackRate=1;
        await audio.play();
        if(active!==audio || token!==playToken) return;
        timer=api.setTimeout(stop,1000*Math.min(1.2,end-at));
      } catch {
        if(active===audio && token===playToken) { stop(); say("Playback failed. Check browser codec support.",true); }
      }
    });
  }
  event("filter","change",refresh);event("source","change",routes);
  event("route","change",select);
  event("time","input",()=>{if(r) seek(r.left+Number(el("time").value)/100000*(r.right-r.left));});
  event("jump","click",()=>{if(r) seek(nextCore(r,pos.a));});
  event("stop","click",stop);
  event("reset","click",()=>{
    el("graph").value="";reset(graph(demo),null);say("Local selections cleared. Synthetic example shown.");
  });
  api.addEventListener("pagehide",()=>{generation++; clearAudio(); enable();});
  reset(g,null);
  return {stop};
}
const exported={demo,graph,position,nextCore,spans,clock,checks,csv,inventory,filtered,verified,mount};
if (typeof module==="object" && module.exports) module.exports=exported;
else mount(document,window);
})();
