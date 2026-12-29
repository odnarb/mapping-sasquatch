const paths = {
  search:'M20 20l-5-5 M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0',
  bookmark:'M6 3h12v18l-6-4-6 4z', saved:'M6 3h12v18l-6-4-6 4z',
  map:'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16m6-14v16',
  patterns:'M4 19V9m5 10V4m5 15v-7m5 7V7',
  notes:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  sources:'M12 3a9 9 0 1 0 .01 0 M12 11v5 M12 7.6v.3',
  filter:'M3 7h5m4 0h9M3 17h10m4 0h4M8 7a2 2 0 1 0 4 0 2 2 0 0 0-4 0m5 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0',
  down:'M6 9l6 6 6-6',right:'M9 5l7 7-7 7',left:'M15 5l-7 7 7 7',
  arrow:'M3 12h17m-7-7 7 7-7 7',close:'M5 5l14 14M19 5 5 19',
  external:'M6 18 18 6M6 6h12v12', plus:'M4 12h16M12 4v16',minus:'M4 12h16',
  focus:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  pin:'M12 22S4 14 4 10a8 8 0 1 1 16 0c0 4-8 12-8 12ZM9 10a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  layers:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
  mountain:'M2 20 10 4l4 7 2-3 6 12ZM7 10l3 2 3-2',
  list:'M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12',
  sort:'M8 4v16m-4-4 4 4 4-4m4 4V4m-4 4 4-4 4 4',
  time:'M12 3a9 9 0 1 0 .01 0 M12 7v5l4 2',
  back:'M20 12H4m7-7-7 7 7 7', compass:'M12 2a10 10 0 1 0 .01 0M17 7l-3 7-7 3 3-7z',
  calendar:'M4 5h16v16H4zM4 10h16M8 3v4m8-4v4',
  menu:'M3 5h18M3 12h18M3 19h18'
};
const foot=`<svg viewBox="0 0 30 38" aria-hidden="true" fill="currentColor"><g transform="rotate(13 15 19)"><path d="M5 15C6 9 23 7 25 13C27 18 21 23 21 28C21 37 11 37 10 30C10 24 4 20 5 15Z"/><ellipse cx="21.8" cy="5.3" rx="3.6" ry="4.3"/><ellipse cx="14" cy="4.5" rx="2.7" ry="3.1"/><ellipse cx="8.1" cy="6" rx="2.2" ry="2.5"/><circle cx="4" cy="9.6" r="1.8"/><circle cx="1.8" cy="13.8" r="1.35"/></g></svg>`;
function icon(name,size=19){
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="${name==='saved'?'currentColor':'none'}" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}
const esc=str=>String(str??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const button=(ic,label,action)=>`<button class="icon" data-do="${action}" title="${label}" aria-label="${label}">${icon(ic)}</button>`;
const record=id=>selection.reports.find(r=>r.id===Number(id));
const $=s=>document.querySelector(s);
const main=$('main'), modal=$('dialog'), modes=['atlas','patterns','journal'];
const months='January February March April May June July August September October November December'.split(' ');
const views=['Atlas','Patterns','Field notes'];
const illustrated=[57781,28087,1106];
const stories={
  57781:{art:'hoh', place:'Hoh Rain Forest', location:'Upper Hoh Road', title:'A crossing on Upper Hoh Road', deck:'On the drive back from the Hoh Rain Forest, two visitors described a figure crossing the road in three strides.',quote:'There was very little traffic in either direction and we pretty much had the road to ourselves.', note:'The investigator placed the couple roughly 400 yards away. At that distance, they said they could make out the stride but little detail.'},
  28087:{art:'beach',place:'Shi Shi Beach', location:'Shi Shi Beach',title:'Moonlight on Shi Shi Beach',deck:'Three backpackers woke to the sound of a dog giving chase. In the moonlight, one of them saw a figure near the ridge between two beaches.',quote:'At 3:45 in the morning on Shi Shi Beach N., myself and two other backpackers woke up to the sounds of my dog running after something.',note:'In the follow-up interview the witness described the evening meal and the food left near the campsite.'},
  1106:{art:'ridge',place:'Elk Mountain',location:'Elk Mountain Trail',title:'Two figures on the ridge',deck:'After a day alone in the Olympic Mountains, a hiker stopped near Obstruction Peak and spotted what looked like two other hikers on a distant trail.',quote:"I looked at them with my binoculars because I didn't see anyone for the whole day and I was curious.",note:'The witness estimated the distance at about 500 meters and described the difficulty of judging height on an open, treeless slope.'}
};
let mode, selected=57781, order='near', monthGroup='Month', bucket='July', context=true, story=0, fullList=false;
const clean=()=>({county:'',cls:'',period:'',q:'',mapped:''});
let filters=clean(), saved=new Set();
try{saved=new Set(JSON.parse(localStorage.getItem('peninsula-bookmarks')||'[]'))}catch{}
function format(r,long=false){
  if(!r.date)return r.precision==='multiple_incidents'?'Multiple dates':'Year unclear';
  const [y,m,d]=r.date.split('-');
  if(!m)return y;
  return (long?months[m-1]:months[m-1].slice(0,3))+' '+(d?Number(d)+', ':'')+y;
}
const where=r=>stories[r.id]?.location||(r.town&&r.town.length<25&&r.town!=='none'?r.town.replace(/,? (WA|Washington)$/i,''):r.county+' County');
const link=r=>`<a target="_blank" rel="noreferrer" href="${esc(r.url)}">BFRO #${r.id} ${icon('external',16)}</a>`;
const bookmark=id=>`<button class="icon" data-save="${id}" aria-label="${saved.has(id)?'Unsave':'Save'} report ${id}" aria-pressed="${saved.has(id)}">${icon(saved.has(id)?'saved':'bookmark')}</button>`;
function base(){
  return selection.reports.filter(r=>(!filters.county||r.county===filters.county)&&
    (!filters.cls||r.cls===filters.cls)&&(!filters.period||period(r)===filters.period)&&
    (!filters.mapped||Boolean(r.point)===(filters.mapped==='yes'))&&
    filters.q.toLowerCase().trim().split(/\s+/).every(q=>
      [r.title,r.sourceTitle,r.town,r.county,'#'+r.id].join(' ').toLowerCase().includes(q)));
}
const period=r=>r.date?r.date.slice(0,3)+'0s':'Unclear';
const field=r=>monthGroup==='Month'?(months[Number(r.date?.slice(5,7))-1]||'Unknown'):monthGroup==='Decade'?period(r):r.season;
const matching=()=>base().filter(r=>mode!=='patterns'||!bucket||field(r)===bucket);
function dist(r){
  if(!r.point)return Infinity;
  const [x,y]=project(r.point),[x0,y0]=project(record(57781).point);
  return Math.hypot(x-x0,y-y0);
}
function list(){
  const rows=matching();
  if(order==='near')rows.sort((a,b)=>dist(a)-dist(b));
  if(order==='old')rows.sort((a,b)=>(a.date||'z').localeCompare(b.date||'z'));
  return rows;
}
function nav(){
  const nav=views.map((v,i)=>`<a href="#${modes[i]}" ${mode===modes[i]?'aria-current="page"':''}>${icon(['map','patterns','notes'][i])}${v}</a>`).join('');
  $('header').innerHTML=`<a href="#atlas" class="brand"><span>${foot}</span>Mapping Sasquatch</a>
    <nav aria-label="Main">${nav}</nav>
    <div class="utilities"><button data-do="bookmarks" aria-label="Saved reports">${icon('bookmark')}<span>Saved${saved.size?' ('+saved.size+')':''}</span></button>
    <button data-do="sources" aria-label="Sources">${icon('sources')}<span>Sources</span></button>
    ${button('menu','Navigation','menu')}</div>`;
}
function counter(rows){
  const mapped=rows.filter(r=>r.point).length;
  return `<span>${mapped} mapped</span><span>${rows.length-mapped} list only</span>`;
}
const filterCount=()=>Object.values(filters).filter(Boolean).length;
function search(){
  return `<div class="search"><label>${icon('search',18)}<input aria-label="Search reports" type="search" placeholder="Place, keyword or report #" value="${esc(filters.q)}"></label><button data-do="filters">${icon('filter',18)}Filters${filterCount()?' ('+filterCount()+')':''}</button></div>`;
}
const empty=`<div class="empty">No matching reports.<button data-do="reset">Clear filters</button></div>`;
function row(r){
  return `<button class="row ${r.id===selected?'chosen':''}" data-select="${r.id}" aria-pressed="${r.id===selected}">
    <span class="classification c${r.cls}">${r.cls}</span><span class="rowcopy"><b>${esc(r.title)}</b>
    <small>${format(r)}<em>·</em>${esc(r.county)} Co.${r.point?'':' · List only'}</small></span>${icon('right',16)}</button>`;
}
function atlas(){
  main.innerHTML=`<aside>
      <img class="panorama" src="art/olympic.png" alt="">
      <div class="area"><h1>Olympic Peninsula</h1><button data-do="filters" class="region">${icon('pin',15)} Washington · ${filters.county?filters.county+' County':'4 counties'} ${icon('down',14)}</button>
      ${search()}</div>
      <div id="results"></div>
    </aside>
    ${mapShell()}
    <div class="filters-map">${button('search','Search reports','search')}<button data-do="filters">${icon('filter',16)}Filters</button></div>
    <div class="layers"><button class="${density?'':'on'}" data-do="points">${icon('pin',16)}Reports</button><button class="${density?'on':''}" data-do="density">${icon('layers',16)}Density</button></div>
    <div id="preview"></div>
    <div id="sheetbar"></div>`;
  updateAtlas();
  activateMap();
}
function updateAtlas(){
  const rows=list(), chosen=rows.find(r=>r.id===selected);
  if(!chosen)selected=null;
  $('#results').innerHTML=`<div class="total"><div><strong>${rows.length} report${rows.length===1?'':'s'}</strong>
  <span class="split">${counter(rows)}</span></div>
  <label class="sort">${icon('sort',16)}${order==='near'?'Near Hoh':order==='new'?'Newest':'Oldest'}${icon('down',14)}
    <select aria-label="Sort reports" id="sort">${[['near','Near Upper Hoh Rd'],['new','Newest first'],['old','Oldest first']].map(([v,t])=>`<option value="${v}" ${order===v?'selected':''}>${t}</option>`).join('')}</select></label></div>
    <div class="rows">${rows.map(row).join('')||empty}</div>`;
  main.classList.toggle('listed',fullList);
  $('#sheetbar').innerHTML=`<button data-do="list" class="mobile-choice">${icon(fullList?'map':'list')} ${fullList?'Return to map':rows.length+' report'+(rows.length===1?'':'s')} ${icon('right',15)}</button>`;
  $('.filters-map button[data-do=filters]').classList.toggle('active',!!filterCount());
  $('#preview').hidden=!!(chosen&&!chosen.point);
  $('#preview').innerHTML=chosen?`<article class="peek">
    ${stories[chosen.id]?`<figure><img src="art/${stories[chosen.id].art}.png" alt=""><figcaption>Illustration</figcaption></figure>`:''}
    <div><div class="peekmeta">BFRO #${chosen.id} <em>·</em> Class ${chosen.cls}</div>
    <h2>${esc(where(chosen))}</h2><small>${format(chosen)} · ${chosen.point?'Approx. location':'List only'}</small>
    <button data-open="${chosen.id}" class="read">Read report ${icon('arrow',17)}</button></div>${button('close','Dismiss','clear')}</article>`:'';
  drawMap();
}
function patterns(){
  const rows=matching(), all=base(), hits=rows.filter(r=>r.point);
  const ticks=monthGroup==='Month'?months:monthGroup==='Decade'?Array.from({length:9},(_,i)=>1940+i*10+'s'):['Winter','Spring','Summer','Fall'];
  const counts=ticks.map(t=>all.filter(r=>field(r)===t).length);
  const missing=all.length-counts.reduce((a,b)=>a+b,0);
  const peak=Math.max(...counts,1);
  const label=monthGroup==='Month'?'month':monthGroup==='Season'?'season':'single year';
  main.innerHTML=`${mapShell()}
    <section class="analysis"><div class="summary">
      <div class="location"><h1>Olympic Peninsula</h1><button data-do="filters">${icon('filter',18)}Filters${filterCount()?' ('+filterCount()+')':''}</button></div>
      <div class="scope"><span>${filters.county||'4 counties'}, WA</span><span>${all.length} reports</span>${filters.cls?'<span>Class '+filters.cls+'</span>':''}${filters.period?'<span>'+filters.period+'</span>':''}
      ${filterCount()?'<button data-do="reset">Reset</button>':''}</div>
      <div class="charthead"><h2>Encounter ${monthGroup.toLowerCase()}</h2><div class="seg">${['Month','Season','Decade'].map(t=>`<button data-axis="${t}" aria-pressed="${t===monthGroup}" class="${t===monthGroup?'on':''}">${t}</button>`).join('')}</div></div>
      <div class="chart ${monthGroup}">${ticks.map((t,i)=>`<button data-bucket="${t}" aria-label="${t}, ${counts[i]} reports" aria-pressed="${t===bucket}" class="${t===bucket?'hot':''}"><span style="height:${Math.round(75*counts[i]/peak)}%"><b>${counts[i]}</b></span><small>${monthGroup==='Month'?t.slice(0,3):monthGroup==='Decade'?'’'+t.slice(2):t}</small></button>`).join('')}</div>
      <div class="counts"><button data-bucket="${monthGroup==='Decade'?'Unclear':'Unknown'}" aria-pressed="${['Unclear','Unknown'].includes(bucket)}">${missing} without a ${label}</button><button data-bucket="" ${!bucket?'disabled':''}>All ${monthGroup.toLowerCase()}s</button></div></div>
      <div class="tablehead"><strong>${bucket?(bucket==='Unknown'||bucket==='Unclear'?'Unknown '+label:bucket):'All dates'} · ${rows.length} reports</strong><span class="split">${counter(rows)}</span></div>
      <div class="rows">${rows.map(r=>`<button class="tablerow" data-open="${r.id}"><span>${format(r)}</span><span><b>${esc(r.title)}</b><small>${r.county} County${r.point?'':' · List only'}</small></span><span class="classification c${r.cls}">${r.cls}</span>${icon('right',16)}</button>`).join('')||empty}</div>
    </section>
    <div class="key"><span><i></i>${hits.length} mapped${bucket?' · '+bucket:''}</span>
      <label><input type="checkbox" id="context" ${context?'checked':''}>Other months</label></div>`;
  $('.key label').lastChild.textContent='Show others';
  if(!filters.period) $('.scope').insertAdjacentHTML('beforeend','<span>All years</span>');
  if(!bucket)$('.key label').remove();
  activateMap();
}
function journal(){
  const r=record(illustrated[story]), s=stories[r.id];
  main.innerHTML=`<figure><img src="art/${s.art}.png" alt="Interpretive illustration of ${s.place}"><figcaption>Illustration · ${s.place}</figcaption></figure>
  <section class="story">
    <div class="edition"><button data-do="contents">${icon('list',18)} Olympic Peninsula</button><span>0${story+1} / 03</span></div>
    <div class="copy">
      <h1>${s.title}</h1>
      <div class="facts">${format(r,true)} <em>·</em> ${r.county} County, WA <em>·</em> Class ${r.cls}</div>
      <p>${s.deck}</p>
      <blockquote>“${s.quote}”</blockquote>
      <div class="story-actions"><button class="cta" data-open="${r.id}">Read account ${icon('arrow')}</button>
      <button data-locate="${r.id}">${icon('map',18)} View map</button>${bookmark(r.id)}</div>
      <div class="source">Witness excerpt from ${link(r)}</div>
    </div>
    <div class="turn"><button aria-label="Previous story" data-shift="-1">${icon('back')}</button>
      <button data-shift="1"><img src="art/${stories[illustrated[(story+1)%3]].art}.png" alt=""><span><small>Next account</small>${stories[illustrated[(story+1)%3]].title}</span>${icon('arrow',22)}</button></div>
  </section>`;
}
function render(){
  const part=location.hash.slice(1);
  mode=modes.includes(part)?part:'atlas';
  document.body.className=mode;
  document.title=views[modes.indexOf(mode)]+' · Mapping Sasquatch';
  modal.close();
  nav();
  ({atlas,patterns,journal})[mode]();
  window.scrollTo(0,0);
}
function show(title,body,kind=''){
  modal.className=kind;
  modal.innerHTML=`<div class="dhead"><h2 id="dialog-title">${title}</h2>${button('close','Close','dismiss')}</div>${body}`;
  if(!modal.open)modal.showModal();
  modal.scrollTop=0;
}
function openReport(id){
  const r=record(id);
  const s=stories[id];
  if(mode!=='journal'){
    selected=r.id;
    if(mode==='atlas'){
      const offset=$('.rows').scrollTop;updateAtlas();$('.rows').scrollTop=offset;
    }else drawMap();
  }
  let quote=r.excerpt;
  if(quote.length===240)quote=quote.slice(0,quote.lastIndexOf(' '))+'…';
  show(`BFRO #${r.id} · Class ${r.cls}`,`<article class="detail">
    <h1>${esc(r.title)}</h1>
    <p class="details">${format(r,true)} · ${r.season==='Unknown'?'Season unclear':r.season} · ${r.county} County, WA</p>
    <div class="locator">${icon('pin',17)}${r.point?'Approximate location · Accuracy unknown':'No usable coordinates'}</div>
    <h3>Witness excerpt</h3><blockquote>“${esc(quote)}”</blockquote>
    ${s?`<h3>${r.id===1106?'From the account':'Investigator follow-up'}</h3><p>${s.note}</p>`:''}
    <div class="story-actions"><a class="cta" href="${esc(r.url)}" target="_blank" rel="noreferrer">Full BFRO report ${icon('external')}</a>${bookmark(r.id)}
    ${s&&mode!=='journal'?`<button data-story="${illustrated.indexOf(r.id)}">${icon('notes')} Field notes</button>`:''}
    ${r.point&&mode!=='atlas'?`<button data-locate="${r.id}">${icon('map')} View map</button>`:''}</div>
    <p class="source">Source title · ${esc(r.sourceTitle)}</p></article>`,'reading');
}
function reportList(title,rows){
  show(title,`<div class="shortlist">${rows.map(r=>row(r).replace('data-select','data-open')).join('')||'<p>Save a report with the bookmark button to find it here.</p>'}</div>`);
}
function sources(){
  show('Data & sources',`<article class="about">
    <h3>Olympic Peninsula, Washington</h3>
    <p>This selection includes ${selection.reports.length} BFRO reports in Clallam, Jefferson, Grays Harbor and Mason counties from the September 14, 2026 snapshot. Counts describe reports and can include retellings. An account records a claim, with no independent verification implied.</p>
    <h3>Reading the map</h3>
    <p>Points mark approximate locations. In Atlas, solid dots indicate Class A, open circles Class B and dashed circles Class C. The orange footprint marks your selection. Numbers count grouped reports.</p>
    <p>Density shows overlapping points at the current scale. Nine reports have no usable coordinates and appear only in lists.</p>
    <p>Letters refer to <a href="https://www.bfro.net/GDB/classify.asp" target="_blank" rel="noreferrer">BFRO classifications</a>. Month and decade use the reviewed encounter date. Season uses the original season field. Reports with unclear or multiple dates stay in the archive.</p>
    <h3>Field notes</h3><p>Headlines and summaries are editorial. Quotes are from the linked reports. The illustrations are AI-generated interpretations of the accounts.</p>
    <h3>Map credits</h3><p><a href="https://openfreemap.org/">OpenFreeMap</a> · <a href="https://openmaptiles.org/">© OpenMapTiles</a> · Data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL). Generalized coastlines and major roads.</p>
    <p>Shaded relief derived from <a href="https://registry.opendata.aws/terrain-tiles/">Mapzen Terrain Tiles</a> on December 12, 2026. 3DEP, SRTM and GMTED2010 courtesy of the U.S. Geological Survey. ETOPO1 from NOAA’s National Centers for Environmental Information. Contains information licensed under the Open Government Licence – Canada.</p>
    <p><a href="index.html" target="_top">Compare all four design concepts</a></p>
  </article>`);
}
function filtersDialog(){
  const select=(key,title,options)=>`<label>${title}<select name="${key}">${options.map(([v,t])=>`<option value="${v}" ${filters[key]===v?'selected':''}>${t}</option>`).join('')}</select></label>`;
  const choices=(all,values)=>[['',all],...values.map(v=>[v,v])];
  show('Filter reports',`<form><label>Find reports<input name="q" value="${esc(filters.q)}" placeholder="Place, keyword or report #"></label>
    ${select('county','County',choices('All four counties',selection.counties))}
    ${select('cls','BFRO class',[['','All classes'],['A','Class A'],['B','Class B'],['C','Class C']])}
    ${select('period','Encounter decade',choices('All dates',[...new Set(selection.reports.map(period))]))}
    ${select('mapped','Map coverage',[['','All reports'],['yes','Mapped only'],['no','List only']])}
    <div class="story-actions"><button class="cta" type="submit">Apply filters</button><button type="button" data-do="reset">Reset all</button></div>
  </form>`);
  modal.querySelector('form').onsubmit=e=>{
    e.preventDefault();filters=Object.fromEntries(new FormData(e.currentTarget));bucket='';resetView();render();
  };
}
function setMode(name){
  modal.close();
  if(location.hash==='#'+name)render();
  else location.hash=name;
}
const actions={
  'zoom-in':()=>{zoom=Math.min(4,zoom*1.42);drawMap()},
  'zoom-out':()=>{zoom=Math.max(1,zoom/1.42);drawMap()},
  fit:()=>{resetView();drawMap()},
  list:()=>{fullList=!fullList;updateAtlas()},
  search:()=>{fullList=true;updateAtlas();$('.search input').focus()},
  clear:()=>{selected=null;updateAtlas()},
  reset:()=>{filters=clean();bucket='';resetView();render()},
  points:()=>{density=false;atlas()},
  density:()=>{density=true;selected=null;atlas()},
  filters:filtersDialog,
  bookmarks:()=>reportList('Saved reports',selection.reports.filter(r=>saved.has(r.id))),
  dismiss:()=>modal.close(),sources,
  menu:()=>show('Mapping Sasquatch',`<div class="menu">${$('nav').innerHTML}<button data-do="sources">${icon('sources')} Data & sources</button><button data-do="bookmarks">${icon('bookmark')} Saved reports</button></div>`),
  contents:()=>show('Olympic Peninsula',`<div class="chapters">${illustrated.map((n,i)=>`<button data-story="${i}"><img alt="" src="art/${stories[n].art}.png"><span>${stories[n].title}<small>${format(record(n))}</small></span></button>`).join('')}</div>`)
};
document.addEventListener('click',e=>{
  if(e.target===modal){
    const b=modal.getBoundingClientRect();
    if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)modal.close();
    return;
  }
  const el=e.target.closest('button,a');
  if(!el)return;
  const d=el.dataset;
  if(el.matches('a[href^="#"]'))modal.close();
  if(d.do)actions[d.do]();
  if(d.select){
    if(selected===+d.select && !fullList)return openReport(selected);
    const fromMap=el.classList.contains('spot');
    if(!record(d.select).point) return openReport(d.select);
    const prev=$('.rows').scrollTop;
    selected=+d.select;fullList=false;density=false;
    if(!fromMap)focusReport(record(selected));
    $('.layers .on')?.classList.remove('on');
    $('[data-do=points]').classList.add('on');
    updateAtlas();
    if(fromMap)$('.chosen')?.scrollIntoView({block:'nearest'});
    else $('.rows').scrollTop=prev;
  }
  if(d.open)openReport(d.open);
  if(d.group) {
    const rows=d.group.split(',').map(record);
    show(rows.length+' reports here',`<div class="shortlist">${rows.map(r=>row(r).replace('data-select','data-open')).join('')}</div>`);
  }
  if(d.save){
    const id=+d.save;
    if(saved.has(id))saved.delete(id);else saved.add(id);
    try{localStorage.setItem('peninsula-bookmarks',JSON.stringify([...saved]))}catch{}
    document.querySelectorAll('[data-save="'+id+'"]').forEach(b=>b.outerHTML=bookmark(id));
    nav();
  }
  if(d.axis){monthGroup=d.axis;bucket='';patterns()}
  if('bucket' in d){bucket=bucket===d.bucket?'':d.bucket;patterns()}
  if(d.shift){story=(story+Number(d.shift)+3)%3;journal();window.scrollTo(0,0)}
  if('story' in d){story=+d.story;setMode('journal')}
  if(d.locate){
    selected=+d.locate;
    if(!base().includes(record(selected)))filters=clean();
    density=false;fullList=false;focusReport(record(selected));setMode('atlas');
  }
});
document.addEventListener('input',e=>{
  if(e.target.matches('.search input')){
    filters.q=e.target.value;updateAtlas();
    $('.search button').innerHTML=icon('filter',18)+'Filters'+(filterCount()?' ('+filterCount()+')':'');
  }
});
document.addEventListener('change',e=>{
  if(e.target.id==='sort'){order=e.target.value;updateAtlas()}
  if(e.target.id==='context'){context=e.target.checked;drawMap()}
});
window.addEventListener('resize',drawMap);
window.addEventListener('hashchange',()=>{
  if(location.hash==='#patterns')resetView();
  render();
});
render();
document.fonts.ready.then(drawMap);
