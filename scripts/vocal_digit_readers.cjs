// Compare the contribution of digit confusions within a voice and across
// voices. Group equal time per voice before normalizing to observed switches.
// Input is JSON lines from vocal_digit_panels.cjs. Voice means an FSDD reader,
// and is confounded with gallery assignment, session and microphone here.
"use strict";
const model=require("./vocal_digit_emissions.cjs");
function average(matrices) {
  if (!matrices.length) throw Error("Empty set");
  return matrices[0].map((row,i)=>row.map((_,j)=>
    matrices.reduce((sum,m)=>sum+m[i][j],0)/matrices.length));
}
function compare(cs,p) {
  const asOne=model.pairs(average(cs),p);
  const perVoice=average(cs.map(c=>model.pairs(c,p)));
  const asOneDiffuse=model.pairs(model.diffuse(average(cs)),p);
  const perVoiceDiffuse=average(cs.map(c=>model.pairs(model.diffuse(c),p)));
  const out={};
  for (const [k,v] of Object.entries({asOne,perVoice,asOneDiffuse,perVoiceDiffuse})) {
    const {table,p:rate}=model.switches(v);
    out[k]={rate,bits:model.score(table,table)};
  }
  return out;
}
function run(rows) {
  model.run(rows);
  const results=[];
  const ids=[0,1,2,3,4,5];
  for (const panel of [0,1]) {
    const subset=rows.filter(r=>r.panel===panel && r.condition==="white12");
    for (const pool of ["one","best","median"]) {
      for (const alpha of [0,.1,.5]) {
        const conf=ids.map(v=>model.learned(subset,pool,ids.filter(i=>i!==v),alpha));
        for (const p of [.1,.4,.7,.8]) {
          const full=compare(conf,p);
          const removed=ids.map(i=>compare(conf.filter((_,j)=>j!==i),p));
          results.push({panel,pool,alpha,p,full,removed});
        }
      }
    }
  }
  return results;
}
module.exports={average,compare,run};
if (require.main===module) {
  if(process.argv.length!==3) throw Error("Pass a panel output file");
  const data=require("node:fs").readFileSync(process.argv[2],"utf8").trim().replace(/^\uFEFF/,"");
  console.log(JSON.stringify(run(data.split(/\r?\n/).map(row=>JSON.parse(row)))));
}
