// node scripts/test_vocal_reader_pairs.cjs
"use strict";
const fx=require("./vocal_word_fixtures.cjs");
const panel=require("./vocal_reader_pairs.cjs");
const spot=require("./vocal_word_spotting.cjs");
const tight=require("./vocal_duration_pairs.cjs");
let n=0;
function check(ok,name) {
  if (!ok) throw Error(name);
  n++;
}
function raises(fn) {
  try { fn(); } catch(e) { return true; }
  return false;
}
const tg=['file','class','','0','2','<exists>','1','"IntervalTier"','"words"',
    '0','2','5','0','0.3','"a"','0.3','.45','""','.45','.6','"b"',
    '.6','1','""','1','2','"c"'].join("\r\n");
const tokens=fx.words(tg);
check(tokens.length===3,"ignore blank");
check(fx.spans(tokens,2).length===1,"keep gap of 150 ms only");
check(fx.spans(tokens,3).length===0,"no bridging pauses");
check(raises(()=>fx.words(tg.replace("words","phones"))),"wrong tier");
check(raises(()=>fx.spans(tokens,0)),"invalid size");
const long=['item []:',' item [1]:',' name = "words"',' intervals: size = 3',
    ' intervals [1]:',' xmin = 0',' xmax = 0.1',' text = "Foo"',
    ' intervals [2]:',' xmin = 0.1',' xmax = 0.2',' text = "<eps>"',
    ' intervals [3]:',' xmin = 0.2',' xmax = 0.3',' text = "bar"',
    ' item [2]:',' name = "phones"'].join("\n");
const z=panel.parseGrid(long);
check(z.seconds===.3 && z.words.length===2,"select long word tier");
check(panel.findPhrases(z.words,"foo bar").length===1,"aligned phrase");
check(panel.findPhrases(z.words,"foo").length===1,"one word");
check(raises(()=>panel.parseGrid(long.replace("size = 3","size = 4"))),"missing token");
check(raises(()=>fx.waveform(new Uint8Array(60))),"invalid WAV");
check(panel.ids(panel.pairs)[0]==="1089-134686-0025","utterance filename");
check(new Set(panel.ids([...panel.pairs,...panel.extra])).size===42,"distinct recordings");
check(new Set([...panel.pairs,...panel.extra].map(r=>r[0].split("-")[0])).size===21,
      "reader holdout");
check(tight.selected.length===8,"timing control");
const re=panel.rescale([[2],[4]],3);
check(re[0][0]===2 && re[1][0]===3 && re[2][0]===4,"temporal interpolation");
const contrast=panel.exact([[0,1,1],[1,0,1],[1,1,0]]);
check(contrast.tail===2 && contrast.arrangements===8 && contrast.agree===3,"flip symmetry");
check(panel.exact([[0,0],[0,0]]).tail===4,"flip ties");
const sine=Float64Array.from({length:12000},(_,i)=>Math.sin(i*.24));
const matched=spot.prepare({x:sine,a:.3,b:.6,id:"1"});
check(matched.all.length===148 && matched.query.length===28,"whole frame indexing");
check(raises(()=>spot.prepare({x:sine,a:.4,b:.405,id:"1"})),"too short");
function slow(x,y) {
  let best=Infinity;
  const d=(i,j)=>(x[i][0]-y[j][0])**2;
  function go(i,j,sum) {
    if(i===x.length) {best=Math.min(best,sum); return;}
    if(j===y.length) return;
    go(i+1,j+1,sum+d(i,j));
    if(j+1<y.length) go(i+1,j+2,sum+(d(i,j)+d(i,j+1))/2);
    if(i+1<x.length) go(i+2,j+1,sum+d(i,j)+d(i+1,j));
  }
  for(let j=0;j<y.length;j++) go(0,j,0);
  return best/x.length;
}
let state=734;
const signal=k=>Array.from({length:k},()=>{
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return [state/4294967296];
});
for(let m=1;m<=7;m++) for(let k=1;k<=6;k++) for(let trial=0;trial<6;trial++) {
  const x=signal(k),y=signal(m);
  if(k>2*m) {check(raises(()=>spot.locate(x,y)),"no path"); continue;}
  const h=spot.locate(x,y);
  check(Math.abs(h.loss-slow(x,y))<1e-10 && h.a>=0 && h.b<=(m-1)/100+.025001,
    "exhaustive subsequence paths");
}
const best=spot.locate([[2],[3],[4]],[[1],[2],[3],[4],[5]]);
check(best.a===.01 && best.b===.055 && best.loss===0,"unique local occurrence");
check(spot.fits({a:0,b:.2},{a:.05,b:.18},50),"edge matching");
check(!spot.fits({a:.04,b:.1},{a:0,b:.2},120),"IoU condition");
check(!spot.fits({a:.1,b:.7},{a:0,b:.7}),"endpoint condition");
const base=Array.from({length:39},(_,i)=>({loss:i,positive:false}));
check(spot.gate(base)===1,"second smallest at 39 absences");
check(raises(()=>spot.gate(base.slice(0,18))),"underpowered calibration");
const fake=[{id:"1-a",query:[[1]]},{id:"1-b",query:[[2]]}];
const targets=[{id:"2-a",all:[[1]],a:0,b:.025},{id:"2-b",all:[[2]],a:0,b:.025}];
const trials=spot.trials(fake,targets);
const score=spot.report(trials,.5);
check(score.acceptedRight===2 && score.falseAlarm===0 && score.absent===2,"absences");
check(spot.trials(fake,[{...targets[0],id:"1-c"}]).length===0,"skip same reader");
const fixture=fx.records([[{id:"one",...panel.feature({x:sine,a:0,b:.25})}],
                          [{id:"two",...panel.feature({x:sine,a:0,b:.25})}]]);
check(fixture.length===8 && fixture.every(r=>!r.positive && !r.correct),"fixture negatives");
console.log(n+" checks passed");
module.exports=n;
