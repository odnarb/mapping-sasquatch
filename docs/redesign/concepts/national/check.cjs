// Local UI regression checks. Use the outline by default to avoid repeated Google API requests.
const {join,resolve}=require('node:path');
const {existsSync,mkdirSync}=require('node:fs');
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,join(process.env.USERPROFILE||'','.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const chrome=process.env.CHROME||'C:/Program Files/Google/Chrome/Application/chrome.exe';
const scratch=resolve(__dirname,'../../../../tmp/national-checks');
const previews=resolve(__dirname,'../previews');
const google=process.argv.includes('google');
const sizes=google?[[1440,900]]:[[1440,900],[390,844],[320,712],[768,955],[890,670],[1280,720]];
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({executablePath:existsSync(chrome)?chrome:undefined});
  mkdirSync(scratch,{recursive:true});
  try{
    const check=async([width,height])=>{
      const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1});
      const errors=[];
      const redact=t=>t.replace(/AIza[\w-]+/g,'[redacted]');
      page.on('pageerror',e=>{console.warn(redact(e.message));errors.push(redact(e.message))});
      page.on('console',c=>{if(c.text().includes('Google Maps JavaScript API error'))console.warn(redact(c.text().slice(0,100)))});
      page.setDefaultTimeout(3500);
      const selector=sel=>page.locator(sel);
      const click=a=>selector('[data-action="'+a+'"]').first().click();
      const snap=async(label)=>{
        await page.screenshot({path:join(scratch,(google?'g-':'')+label+'-'+width+'.png')});
        if(!google&&[1440,390].includes(width)){
          await page.screenshot({path:join(previews,'national'+(label==='home'?'':'-'+label)+(width===390?'-mobile':'')+'.png')});
        }
      };
      await page.goto('http://127.0.0.1:5188/concepts/national/'+(google?'':'?map=outline'),{waitUntil:'domcontentloaded'});
      await page.waitForSelector('#pins button',{timeout:10000});
      await page.waitForSelector('#notice[hidden]',{state:'attached',timeout:18000});
      await page.evaluate(()=>document.fonts.ready);
      await page.waitForTimeout(google?2200:140);
      const engine=await selector('#fallback').isVisible()?'outline':'google';
      console.log(width,engine,await selector('#pins .dot').count(),'markers',await selector('#fallback').getAttribute('title')||'');
      await snap('home');
      const bodyWidth=await page.evaluate(()=>document.documentElement.scrollWidth);
      assert(bodyWidth<=width,'page width');
      const locations=()=>selector('#pins .cluster').evaluateAll(elements=>elements.map(el=>{
        const b=el.getBoundingClientRect();
        return [el.textContent,Math.round(b.x),Math.round(b.y)].join('/');
      }).sort());
      const before=await locations();
      await page.evaluate(()=>{
        window.samples=[];
        let last,first;
        function time(ts){first??=ts;if(last)window.samples.push(ts-last);last=ts;if(ts-first<750)requestAnimationFrame(time)}
        requestAnimationFrame(time);
      });
      const chosen=await page.evaluate(()=>{
        const keys=[...document.querySelectorAll('#pins .cluster')].filter(n=>{
          const b=n.getBoundingClientRect();
          return document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)?.closest('.dot')===n;
        });
        const top=keys.sort((a,b)=>parseInt(b.innerText.replace(',',''))-parseInt(a.innerText.replace(',','')))[0];
        top.click();return top.innerText;
      });
      await page.waitForTimeout(940);
      await snap('split');
      const head=await selector('#list-head').innerText();
      assert(head.includes(chosen),head+' missing '+chosen);
      const metrics=await page.evaluate(()=>{
        const x=window.samples.slice().sort((a,b)=>a-b);
        return {frames:x.length,p95FrameIntervalMs:+x[Math.floor(.95*x.length)].toFixed(1),longestIntervalMs:+x.at(-1).toFixed(1)};
      });
      console.log(width,'split',chosen,metrics);
      await click('back');
      await page.waitForTimeout(940);
      assert.deepEqual(await locations(),before);
      await click('olympic');
      await page.waitForTimeout(google?2300:1000);
      await snap('olympic');
      assert((await selector('#list-head').textContent()).includes('101 reports'));
      assert.equal(await selector('#pins .dot').evaluateAll(nodes=>nodes.reduce((n,el)=>n+(Number(el.textContent)||1),0)),92,'Olympic Peninsula points');
      await click('ozette');
      await selector('.guide .cluster').click();
      await page.waitForTimeout(google?1600:830);
      await snap('ozette');
      assert.equal(await selector('.related .single').count(),2);
      await selector('.related .single[aria-label*="65667"]').click();
      assert((await selector('#detail').innerText()).includes('65667'));
      await click('closeReport');
      await click('back');
      await selector('.guide .cluster').waitFor();
      await click('shared');
      await page.waitForTimeout(1150);
      await snap('shared');
      assert.equal(await selector('.branch button').count(),3);
      for(const id of [1680,1681,1682]){
        const el=selector('.branch button[data-id="'+id+'"]');
        await el.click();assert((await selector('#detail').innerText()).includes('#'+id));
        if(id===1681)await snap('detail');
        await click('closeReport');
      }
      await click('home');
      if(width<=820)await click('search');
      await selector('#q').fill('47855');
      await page.waitForTimeout(210);
      await selector('.result').first().click();
      assert((await selector('#detail').innerText()).includes('No usable coordinates'));
      await click('closeReport');
      await selector('#q').fill('');
      await page.waitForTimeout(210);
      await click('filters');
      await selector('select[name="state"]').selectOption('Washington');
      await selector('form .cta').click();
      await page.waitForTimeout(900);
      assert((await selector('#list-head').textContent()).includes('569 mapped'));
      if(width<=820){
        await selector('#sheet').click();
        await selector('#sheet').click();
        assert.equal(await selector('aside').isVisible(),false);
      }
      if(!google&&width===1440){
        await selector('#rows .result').first().click();
        await page.waitForTimeout(950);
        await click('closeReport');
        await page.waitForTimeout(950);
        assert((await selector('#list-head').innerText()).includes('569 mapped'));
      }
      if(google){
        await page.setViewportSize({width:390,height:844});
        await click('home');
        await page.waitForTimeout(1400);
        await snap('mobile');
        await click('satellite');
        await click('shared');
        await page.waitForTimeout(1600);
        await snap('triplet');
        await selector('.branch button[data-id="1680"]').click();
        await click('closeReport');
        assert(await selector('.branch button[data-id="1682"]').isVisible());
      }
      assert.deepEqual(errors,[]);
      if(google)assert.equal(engine,'google','Google did not load');
      await page.close();
    };
    for(let i=0;i<sizes.length;i+=2)await Promise.all(sizes.slice(i,i+2).map(check));
    console.log('Checks passed.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
