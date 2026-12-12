// Usage: node render.cjs [check] with Playwright and Chrome available.
const {join,resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const {mkdirSync,existsSync}=require('node:fs');
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,join(process.env.USERPROFILE||'','.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const previews=join(__dirname,'previews');
const scratch=resolve(__dirname,'../../../tmp/olympic-screens');
const checking=process.argv.includes('check');
const chrome=process.env.CHROME||'C:/Program Files/Google/Chrome/Application/chrome.exe';
const base=pathToFileURL(join(__dirname,'screen.html')).href;
const sizes=[[1440,900],[390,844],[320,736],[375,812],[414,896],[768,930],[1280,720]];
(async()=>{
  const browser=await chromium.launch({executablePath:existsSync(chrome)?chrome:undefined});
  try{
    mkdirSync(previews,{recursive:true});mkdirSync(scratch,{recursive:true});
    const errors=new Set();
    const capture=async ([width,height],n)=>{
      const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:n===1?2:1});
      page.on('pageerror',e=>errors.add(e.message));
      page.on('requestfailed',e=>errors.add(e.url()));
      for(const mode of ['atlas','patterns','journal']){
        await page.goto(base+'?preview='+mode+'#'+mode);
        await page.waitForSelector('body.'+mode,{timeout:3500});
        await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(im=>im.decode()));window.scrollTo(0,0);await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))});
        const issues=await page.evaluate(()=>{
          const problem=[];
          if(document.body.scrollWidth>innerWidth)problem.push('page overflow');
          for(const el of document.querySelectorAll('button,h1,h2,.rowcopy,.brand,.facts,.analysis,.area,.location,.tablehead,.seg,.utilities,.story-actions,.charthead,nav')){
            if(!el.closest('.world') && el.clientWidth && el.scrollWidth>el.clientWidth+2)problem.push([el.className,el.textContent.slice(0,28),el.scrollWidth-el.clientWidth]);
          }
          return [...new Set(problem.map(JSON.stringify))].slice(0,6);
        });
        if(issues.length)console.warn(width,mode,issues);
        const file=n<2?join(previews,mode+(n?'-mobile':'')+'.png'):join(scratch,mode+'-'+width+'.png');
        await page.screenshot({path:file});
        if(n<2&&mode==='atlas'){
          await page.locator('.read').click({timeout:1500});
          await page.screenshot({path:join(previews,'report'+(n?'-mobile':'')+'.png')});
          await page.keyboard.press('Escape');
          await page.locator(n?'.filters-map [data-do=filters]':'.search button').click({timeout:1500});
          await page.screenshot({path:join(previews,'filters'+(n?'-mobile':'')+'.png')});
          await page.keyboard.press('Escape');
          if(n){
            await page.locator('.mobile-choice').click();
            await page.screenshot({path:join(previews,'list-mobile.png')});
          }
          await page.locator('.search input').fill('47855');
          await page.locator('.rows .row').click({timeout:2000});
          if(!await page.locator('dialog').innerText().then(t=>t.includes('No usable coordinates')))throw Error('List-only case missing');
          await page.keyboard.press('Escape');
          await page.locator('.search input').fill('');
          if(n)await page.locator('.mobile-choice').click();
          await page.locator('[data-do=density]').click();
          await page.screenshot({path:join(previews,'density'+(n?'-mobile':'')+'.png')});
        }
        if(n<2&&mode==='patterns'){
          if(await page.locator('.tablerow').count()!==14)throw Error('July count');
          await page.locator('[data-axis="Season"]').click();
          await page.locator('[data-bucket="Winter"]').click();
          if(await page.locator('.tablerow').count()!==10)throw Error('Winter count');
          await page.screenshot({path:join(previews,'winter'+(n?'-mobile':'')+'.png')});
          await page.locator('[data-axis="Decade"]').click();
          await page.locator('[data-bucket="2000s"]').click();
          if(await page.locator('.tablerow').count()!==36)throw Error('Decade count');
        }
        if(n<2&&mode==='journal'){
          await page.locator('[data-shift="1"]').click();
          if(!await page.locator('main h1').innerText().then(t=>t.includes('Shi Shi')))throw Error('Page turn');
          for (const art of ['beach','ridge']){
            await page.evaluate(async()=>{await Promise.all([...document.images].map(im=>im.decode()))});
            await page.screenshot({path:join(previews,art+(n?'-mobile':'')+'.png')});
            if(art==='beach'){
              await page.locator('[data-locate]').click();
              await page.locator('.focuspin[data-open="28087"]').waitFor({timeout:2500});
              if(!await page.locator('.focuspin').evaluate(el=>{
                const b=el.getBoundingClientRect();
                return document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)?.closest('button')===el;
              }))throw Error('Selected pin obscured');
              await page.goBack();
              await page.waitForSelector('body.journal');
            }
            await page.locator('[data-shift="1"]').click();
          }
        }
      }
      await page.close();
    };
    for(let i=0;i<sizes.length;i+=3)await Promise.all(sizes.slice(i,i+3).map((s,j)=>capture(s,i+j)));
    if(checking){
      const p=await browser.newPage({viewport:{width:1440,height:900}});
      p.on('pageerror',e=>errors.add(e.message));
      p.on('requestfailed',e=>errors.add(e.url()));
      await p.goto(pathToFileURL(join(__dirname,'index.html')).href);
      await p.waitForSelector('#atlas img',{timeout:2500});
      await p.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(im=>im.decode()))});
      await p.screenshot({path:join(previews,'compare.png'),fullPage:true});
      await p.locator('header button').click();
      for(const width of [1440,768,390,320]){
        await p.setViewportSize({width,height:844});
        if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Board overflow '+width);
      }
      for(const select of await p.locator('select').all()){
        for(let i=0;i<await select.locator('option').count();i++){
          await select.selectOption(String(i));
          await p.evaluate(()=>Promise.all([...document.images].map(im=>im.decode())));
        }
      }
      console.log('All preview pairs and original switch passed.');
    }
    if(errors.size)throw Error([...errors].join('\n'));
    console.log('All 3 concepts rendered at 7 sizes. Search, list-only report, chart selections and page turns passed.');
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
