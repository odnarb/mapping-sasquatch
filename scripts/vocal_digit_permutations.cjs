// Exhaustively realign the second panel's class names. The comparison
// preserves both trained systems and tests whether their error patterns
// agree more at the actual class correspondence than under relabeling.
// This is descriptive. Digits need not be exchangeable.
"use strict";
const model=require("./vocal_digit_emissions.cjs");
function weights(train) {
  const w=model.weights(train);
  return train.map((row,i)=>{
    const sum=row.reduce((a,b)=>a+b,0);
    return row.map((x,j)=>{
      if (i===j) return 0;
      const value=Math.log2((x/sum)*(1-w[i])/w[j]);
      if (!Number.isFinite(value)) throw Error("Need strictly supported switches");
      return value;
    });
  });
}
function permutations(A,B) {
  const k=A.length;
  const a=weights(A), b=weights(B);
  const ab=model.score(A,B), ba=model.score(B,A);
  // Each new index adds its two directed contributions to earlier indices.
  const used=Array(k).fill(false), perm=Array(k).fill(0);
  let n=0,abTail=0,baTail=0,positiveA=0,positiveB=0,meanA=0,meanB=0;
  function visit(i,x,y) {
    if (i===k) {
      if (!n && (Math.abs(x-ab)>1e-9 || Math.abs(y-ba)>1e-9)) throw Error("Index mismatch");
      n++; abTail+=+(x>=ab-1e-10); baTail+=+(y>=ba-1e-10);
      positiveA+=+(x>1e-10); positiveB+=+(y>1e-10);
      meanA+=x; meanB+=y;
      return;
    }
    for(let v=0;v<k;v++) {
      if(used[v]) continue;
      let u=x,z=y;
      for(let j=0;j<i;j++) {
        const h=perm[j];
        u+=a[i][j]*B[v][h]+a[j][i]*B[h][v];
        z+=b[v][h]*A[i][j]+b[h][v]*A[j][i];
      }
      used[v]=true; perm[i]=v;
      visit(i+1,u,z);
      used[v]=false;
    }
  }
  visit(0,0,0);
  return {n,forward:{gain:ab,tail:abTail,positive:positiveA,mean:meanA/n},
            reverse:{gain:ba,tail:baTail,positive:positiveB,mean:meanB/n}};
}
function run(rows,alpha) {
  model.run(rows);
  const matrices=[0,1].map(id=>model.learned(
    rows.filter(r=>r.condition==="white12" && r.panel===id),"median",[],alpha));
  return permutations(...matrices.map(c=>model.switches(model.pairs(c,.7)).table));
}
module.exports={weights,permutations,run};
if (require.main===module) {
  if(process.argv.length!==3) throw Error("Pass a panel output file");
  const data=require("node:fs").readFileSync(process.argv[2],"utf8").trim().replace(/^\uFEFF/,"");
  const rows=data.split(/\r?\n/).map(row=>JSON.parse(row));
  for (const alpha of [0,.5]) console.log(JSON.stringify({alpha,results:run(rows,alpha)}));
}
