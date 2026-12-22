// node scripts/test_vocal_digit_readers.cjs
"use strict";
const model=require("./vocal_digit_emissions.cjs");
const readers=require("./vocal_digit_readers.cjs");
const labels=require("./vocal_digit_permutations.cjs");
let n=0;
function close(x,y,tol=1e-8) {
  if (Math.abs(x-y)>tol || !Number.isFinite(x)) throw Error(x+" vs "+y);
  n++;
}
const eye=model.emission(0), swap=model.emission(1,true);
const group=[eye,eye,eye,eye,eye,swap];
const example=readers.compare(group,.8);
close(example.asOne.bits,.9033303342083263);
close(example.perVoice.bits,0);
close(example.asOne.rate,.4160493827160494);
close(example.perVoice.rate,.2);
for (const c of [eye,model.emission(.15),model.emission(.3,true)]) {
  for (const p of [.1,.4,.9]) {
    const r=readers.compare([c,c],p);
    close(r.asOne.bits,r.perVoice.bits);
    close(r.asOne.rate,r.perVoice.rate);
    close(r.asOne.bits,model.predict(c,p).gain);
  }
}
const C=model.emission(.2,true), D=model.emission(.3,false);
const A=model.switches(model.pairs(C,.8)).table;
const B=model.switches(model.pairs(D,.7)).table;
const ab=labels.permutations(A,B);
close(ab.n,3628800);
close(ab.forward.gain,model.score(A,B));
close(ab.forward.tail,ab.n);
close(ab.reverse.gain,0);
close(ab.reverse.tail,ab.n);
close(ab.forward.mean,ab.forward.gain);
const aa=labels.permutations(A,A);
close(aa.forward.tail,3840); // 5! * 2^5 assignments preserve the 5 pairs
close(aa.reverse.tail,3840);
close(aa.forward.gain,1.01321947301557);
close(aa.forward.mean,aa.reverse.mean);
console.log(n+" checks passed");
module.exports=n;
