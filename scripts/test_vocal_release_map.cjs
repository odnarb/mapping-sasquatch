// node scripts/test_vocal_release_map.cjs
// Simulated DOM, temporary metadata and audio element stubs. No media read.
"use strict";
const view=require("./vocal_release_map.js");
let n=0;
function check(ok,msg) {if(!ok) throw Error(msg); n++;}
function throws(f) {try{f();} catch(e){return true;}return false;}
function close(x,y) {return Math.abs(x-y)<1e-9;}
const model=view.graph(view.demo);
const r=model.routes[0];
check(model.routes.length===3 && model.clocks.size===2,"parse graph");
check(view.filtered(model,"cross").length===2 && view.filtered(model,"self").length===1,"filter");
check(view.filtered(model,"core").length===2,"strong blocks");
check(view.position(r,-10).a===9 && view.position(r,500).a===43,"clamp");
check(view.position(r,12).strong && !view.position(r,21).strong,"half-open");
check(view.nextCore(r,13)===28 && view.nextCore(r,39)===12,"cycle");
check(close(view.position(model.routes[2],0).b,0),"mapped crop");
check(view.clock(59.9998)==="1:00.000" && view.clock(0)==="0:00.000","clock");
check(view.spans(r,"a").length===4,"range count");
for(const t of model.routes) for(const side of ["a","b"]) {
  for(const [a,b] of view.spans(t,side)) check(a>=0 && a<b && b<=1,"band bounds");
}
for(const bad of [{a:"Z"},{rate:0},{rate:Infinity},{offset:500},{core:[[2,1]]},{begin:1000}])
  check(throws(()=>view.graph({...view.demo,routes:[{...r,...bad}]})),"bad route");
const hash="a".repeat(64), hashB="b".repeat(64);
const csv="id,path,seconds,sha256\r\nAlpha,\"a, b\",90,"+hash+"\r\nBeta,\"a\"\"c\",77,"+hashB;
const index=view.inventory("\uFEFF"+csv,model);
check(view.verified(index,"Beta",hashB) && !view.verified(index,"Beta",hash),"match");
check(view.csv(csv)[2][1]==='a"c',"embedded quote");
check(view.csv('a,"b\nc"')[0][1]==="b\nc","embedded newline");
check(throws(()=>view.csv('"a')),"malformed quote");
for(const data of [csv.replace(",90,",",91,"),csv.replace("Alpha","Beta"),csv.split("\n")[0],
  csv.replace(hash,"short")]) check(throws(()=>view.inventory(data,model)),"bad index");
const report={graph_sha256:hash,results:model.routes.map((v,i)=>({
  ...v,samples:{"0":{runs:i?[]:[[1,2]]},"-2.3":{runs:[[5,6]]}}}))};
const verified=view.checks(report,model,hash);
check(verified[0].shifted===1 && view.filtered(model,"check",verified).length===1,"shift count");
check(throws(()=>view.checks(report,model,hashB)),"mismatched graph bytes");
check(throws(()=>view.checks({...report,results:report.results.slice().reverse()},model,hash)),
  "order mismatch");
class Node {
  constructor() {
    this.events={}; this.children=[]; this.style={}; this.value=""; this.disabled=false;
    this.options=Array.from({length:5},()=>({}));
  }
  append(z) {this.children.push(z);}
  replaceChildren() {this.children=[];}
  get lastElementChild() {return this.children.at(-1);}
  setAttribute(k,v) {this[k]=v;}
  addEventListener(k,f) {this.events[k]=f;}
  fire(k) {return this.events[k]();}
}
async function exercise(html) {
  const ids=Array.from(html.matchAll(/\bid="([^"]+)"/g),m=>m[1]);
  check(ids.length===new Set(ids).size,"unique element ids");
  const nodes=Object.fromEntries(ids.map(id=>[id,new Node()]));
  const doc={getElementById:k=>{
    if(!nodes[k]) throw Error("Missing "+k);
    return nodes[k];
  },createElement:()=>new Node()};
  let starts=0,pauses=0,revokes=0;
  class AudioStub extends Node {
    async play(){starts++;}
    pause(){pauses++;}
    removeAttribute(k){delete this[k];}
    load(){}
  }
  const api={
    addEventListener(){},Audio:AudioStub,clearTimeout(){},setTimeout(){return 1;},
    URL:{createObjectURL(){return "blob:fixture";},revokeObjectURL(){revokes++;}},
    TextDecoder:class {decode(s){return s;}},
    crypto:{subtle:{digest:async(_,s)=>new Uint8Array(32).fill(s==="B"?187:170)}}
  };
  view.mount(doc,api);
  check(nodes.playA.disabled && nodes.checks.disabled && nodes.index.disabled,"demo disabled");
  nodes.filter.value="self";nodes.filter.fire("change");
  check(nodes.route.children.length===1 && nodes.jump.disabled,"within-file selection");
  async function choose(k,s,type="") {
    nodes[k].files=[{size:s.length,arrayBuffer:async()=>s,type}];
    await nodes[k].fire("change");
  }
  await choose("graph","{}");
  check(nodes.status.className==="bad" && nodes.index.disabled,"invalid graph");
  await choose("graph",JSON.stringify(view.demo));
  check(!nodes.index.disabled && !nodes.checks.disabled,"graph ready");
  await choose("checks",JSON.stringify(report));
  check(!nodes.filter.options[4].disabled,"verified report");
  nodes.filter.value="check"; nodes.filter.fire("change");
  check(nodes.route.children.length===1 && !nodes.jump.disabled,"verified route filter");
  nodes.jump.fire("click");
  check(nodes.timeA.textContent==="0:12.000" && nodes.state.textContent==="Strong block","seek");
  nodes.time.value="100000";nodes.time.fire("input");
  check(nodes.timeA.textContent==="0:43.000","end");
  await choose("index",csv);
  check(!nodes.fileA.disabled && nodes.playA.disabled,"await hash");
  await choose("fileA","B","audio/wav");
  check(nodes.playA.disabled && nodes.status.className==="bad","mismatch rejected");
  await choose("fileA","A","audio/wav");
  await choose("fileB","B","audio/wav");
  check(!nodes.playA.disabled && !nodes.playB.disabled && !starts,"no autoplay");
  nodes.jump.fire("click");
  await nodes.playA.fire("click");
  await nodes.playB.fire("click");
  check(starts===2 && pauses===1,"alternate playback");
  nodes.reset.fire("click");
  check(revokes===2 && pauses===2 && nodes.index.disabled && nodes.playA.disabled,"reset");
  await choose("graph",JSON.stringify({clocks:{},routes:[]}));
  check(nodes.detail.hidden && !nodes.empty.hidden,"no matching routes");
  return n;
}
module.exports=exercise;
if (require.main===module) {
  const fs=require("node:fs"),path=require("node:path");
  const html=fs.readFileSync(path.join(__dirname,"vocal_release_map.html"),"utf8");
  exercise(html).then(count=>console.log(count+" checks passed")).catch(e=>{
    console.error(e);process.exitCode=1;
  });
}
