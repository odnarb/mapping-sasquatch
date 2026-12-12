import {createIndex,MAX_ZOOM} from './indexer.mjs';
import {screen,frame,between,clamp} from './projection.mjs';
import {useGoogle} from './google.mjs';

const paths={
  search:'M20 20l-5-5 M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0',
  map:'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16m6-14v16',
  info:'M12 3a9 9 0 1 0 .01 0 M12 11v5 M12 7.6v.3',
  filter:'M3 7h5m4 0h9M3 17h10m4 0h4M8 7a2 2 0 1 0 4 0 2 2 0 0 0-4 0m5 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0',
  stack:'M3 8l9-5 9 5-9 5-9-5Zm0 4 9 5 9-5M3 16l9 5 9-5',
  down:'M6 9l6 6 6-6',up:'M6 15l6-6 6 6',right:'M9 5l7 7-7 7',back:'M20 12H4m7-7-7 7 7 7',
  close:'M5 5l14 14M19 5 5 19',external:'M6 18 18 6M6 6h12v12',plus:'M4 12h16M12 4v16',minus:'M4 12h16',
  pin:'M12 22S4 14 4 10a8 8 0 1 1 16 0c0 4-8 12-8 12ZM9 10a3 3 0 1 0 6 0 3 3 0 0 0-6 0',
  fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  layers:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
  mountain:'M2 20 10 4l4 7 2-3 6 12ZM7 10l3 2 3-2',
  list:'M3 5h2m4 0h12M3 12h2m4 0h12M3 19h2m4 0h12'
};
const foot=`<svg class="foot svg" viewBox="0 0 30 38" aria-hidden="true" fill="currentColor"><g transform="rotate(13 15 19)"><path d="M5 15C6 9 23 7 25 13C27 18 21 23 21 28C21 37 11 37 10 30C10 24 4 20 5 15Z"/><ellipse cx="21.8" cy="5.3" rx="3.6" ry="4.3"/><ellipse cx="14" cy="4.5" rx="2.7" ry="3.1"/><ellipse cx="8.1" cy="6" rx="2.2" ry="2.5"/><circle cx="4" cy="9.6" r="1.8"/><circle cx="1.8" cy="13.8" r="1.35"/></g></svg>`;
const icon=(name,n=18)=>name==='foot'?foot:`<svg aria-hidden="true" class="svg" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
const $=s=>document.querySelector(s);
const escapeHTML=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const num=n=>n.toLocaleString('en-US');
const total=n=>num(n)+(n===1?' report':' reports');
const btn=(action,label)=>`<button data-action="${action}">${label}</button>`;
const action=a=>$(`[data-action="${a}"]`);
for(const el of document.querySelectorAll('i[data-icon]'))el.outerHTML=icon(el.dataset.icon);

const view=$('#view'),surface=$('#surface'),pins=$('#pins'),fan=$('#fan'),tip=$('#tip'),sheet=$('#sheet');
const modal=$('dialog'),list=$('#rows'),search=$('#q'),notice=$('#notice'),detail=$('#detail');
const reduced=matchMedia('(prefers-reduced-motion: reduce)'),mobile=matchMedia('(max-width: 820px)');
const clean=()=>({state:'',cls:'',period:'',coverage:''});
let reports=[],matches=[],lookup=new Map(),index,driver,sourceName,filters=clean();
let camera,flight=0,refresh=0,nodes=new Map(),lastLevel=-1;
let trail=[],group=null,spread=null,selected=null,listing=false,order='recent',limit=50,tab='home',timer;
let focusRows=null,previousFocus=null,fullIndex,returnCamera=null;
const byId=id=>lookup.get(+id);
const home=()=>{
  const target=frame([{lat:50,lng:-127},{lat:24,lng:-65}],view,5.5);
  if(view.clientWidth<500)target.zoom=Math.max(target.zoom,3.01);
  if(view.clientWidth<360){target.zoom=3;target.lng=-97.15}
  return target;
};
const locate=r=>[r.county,r.state].filter(Boolean).join(', ');
const mounted=()=>Boolean(index&&camera&&driver);
const announce=text=>$('#live').textContent=text;
const entries=()=>group?group.rows:matches;
const orderByDate=rows=>rows.sort((a,b)=>a.rank-b.rank);
const mapped=rows=>rows.filter(r=>r.position);
const titleOf=r=>r.title.replace(/^(?:RECENT|YESTERDAY)(?:\s*\([^)]*\))?:\s*/i,'');
function installIndex(next){
  if(index===next)return;
  index=next;lastLevel=-1;nodes.clear();pins.replaceChildren();
}

function onCamera(c){
  camera={...c};
  if(!refresh)refresh=requestAnimationFrame(paint);
}
function apply({fit=true}={}){
  clearTimeout(timer);interrupt();collapse();trail=[];selected=null;group=null;tab='home';tip.hidden=true;
  const q=search.value.trim().toLowerCase().replace(/^#/,'');
  const tokens=q.split(/\s+/);
  matches=reports.filter(r=>
    (!filters.state||r.state===filters.state)&&(!filters.cls||r.cls===filters.cls)&&
    (!filters.period||(filters.period==='unknown'?!r.year:Math.floor(r.year/10)*10===Number(filters.period)))&&
    (!filters.coverage||(filters.coverage==='mapped')===Boolean(r.position))&&
    (!q||(/^(\d+)$/.test(q)?String(r.id)===q:tokens.every(t=>r.search.includes(t))))
  );
  installIndex(matches.length===reports.length?fullIndex:createIndex(matches));
  render();paint();
  if(fit&&driver&&index.mappedCount)go(q||Object.values(filters).some(Boolean)?frame(mapped(matches).map(r=>r.position),view):home());
}
function clearGroup(){
  interrupt();group=null;selected=null;collapse();trail=[];listing=false;
  if(tab==='olympic')installIndex(fullIndex);
  tab='home';
  render();
  paint();
}
function back(){
  if(selected!==null){closeReport();return}
  const prev=trail.pop();
  if(!prev){clearGroup();return}
  interrupt();collapse();
  if(tab==='olympic'&&prev.tab!=='olympic')installIndex(fullIndex);
  group=prev.group;tab=prev.tab;listing=!!prev.spread;
  render();
  go(prev.camera,()=>{if(prev.spread&&group)buildFan(prev.spread,group.rows)});
}
function zoom(d){
  interrupt();collapse();
  go({...camera,zoom:clamp(Math.floor(camera.zoom+.001)+d,2,MAX_ZOOM)});
}
function preset(name){
  search.value='';filters=clean();listing=false;apply({fit:false});tab=name;
  if(name==='shared'){
    const r=byId(1680);
    const p=index.query([-123,46,-122,47],12).find(p=>p.kind==='stack'&&index.members(p).includes(r));
    trail=[{camera:home(),tab:'home',group:null,spread:null}];
    group={rows:index.members(p).sort((a,b)=>a.id-b.id),kind:'shared'};
    listing=true;render();
    go({...r.position,zoom:12},()=>buildFan(p,group.rows));return;
  }
  if(name==='olympic'){
    const counties=['Clallam County','Jefferson County','Grays Harbor County','Mason County'];
    group={rows:reports.filter(r=>r.state==='Washington'&&counties.includes(r.county)),kind:'olympic'};
    installIndex(createIndex(group.rows));
    trail=[{camera:home(),tab:'home',group:null,spread:null}];
    render();go(frame(mapped(group.rows).map(r=>r.position),view));return;
  }
  if(name==='ozette'){
    const p=index.query([-125,48,-124,49],9).find(item=>index.members(item).includes(byId(65667)));
    group={rows:orderByDate(index.members(p)),kind:'ozette',guide:p.key};
    trail=[{camera:home(),tab:'home',group:null,spread:null}];
    render();go({lat:p.lat,lng:p.lng,zoom:9.15});return;
  }
  render();go(home());
}
function closeReport(fold=false){
  selected=null;
  if(fold)listing=false;
  if(spread&&!['shared','close'].includes(group?.kind))collapse();
  render({preserve:true});
  paint();
  if(returnCamera&&!spread)go(returnCamera);
  returnCamera=null;
  if(listing||!mobile.matches)list.querySelector('.picked')?.focus({preventScroll:true});
}
function openReport(id,fromList){
  const r=byId(id);
  if(!r)return;
  if(spread&&!index.members(spread).includes(r))collapse();
  if(selected===null)returnCamera=r.position&&!spread&&(fromList||mobile.matches)?{...camera}:null;
  selected=r.id;tip.hidden=true;
  render({preserve:true});
  paint();
  if(r.position&&!spread&&fromList){
    const p=index.query([r.position.lng-.001,r.position.lat-.001,r.position.lng+.001,r.position.lat+.001],MAX_ZOOM)
      .find(p=>index.members(p).includes(r));
    // Increase only as far as necessary to isolate the selected point.
    let z=Math.max(9,Math.floor(camera.zoom));
    while(z<MAX_ZOOM&&p&&!index.query([p.lng-.0001,p.lat-.0001,p.lng+.0001,p.lat+.0001],z).some(v=>v.key===p.key))z++;
    go({...r.position,zoom:z},()=>{
      if(p&&p.count>1)buildFan(p,index.members(p));
    });
  }else if(r.position&&!spread&&mobile.matches)go({...r.position,zoom:camera.zoom});
}
function row(r){
  const text=titleOf(r);
  return `<button class="result" data-id="${r.id}" title="${escapeHTML(text)}">
    <span class="grade ${r.cls}">${r.cls}</span>
    <span><b>${escapeHTML(text)}</b><small>${escapeHTML(r.date)} · ${escapeHTML(r.state)}${r.position?'':' · List only'}</small></span>
    ${icon('right',16)}</button>`;
}
function renderRows(){
  const rows=entries();
  const sorted=order==='oldest'?rows.slice().sort((a,b)=>(a.year??Infinity)-(b.year??Infinity)||b.rank-a.rank):rows;
  list.innerHTML=rows.length?sorted.slice(0,limit).map(row).join('')+
    (rows.length>limit?btn('more','Show '+Math.min(50,rows.length-limit)+' more '+icon('down',16)).replace('<button','<button class="load"'):''):
    `<div class="nothing">No reports match this search.${btn('reset','Clear search and filters')}</div>`;
}
function render({preserve=false}={}){
  const rows=entries(),n=mapped(rows).length,shared=['shared','close'].includes(group?.kind);
  if(previousFocus!==group){
    previousFocus=group;
    focusRows=['area','ozette'].includes(group?.kind)?new Set(rows.map(r=>r.id)):null;
    for(const entry of nodes.values())entry.focus=undefined;
  }
  const scope=group?.kind==='olympic'?'Olympic Peninsula':group?.kind==='ozette'?'Ozette Lake':shared?(group.kind==='shared'?'Shared location':'Overlapping points'):'Selected group';
  document.body.classList.toggle('listing',listing);
  document.body.classList.toggle('shared-mode',shared);
  document.body.classList.toggle('reading-mode',selected!==null);
  for(const b of document.querySelectorAll('nav button')){
    if(tab===b.dataset.action)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
  }
  action('back').hidden=!trail.length;
  $('#browsing').hidden=selected!==null;
  detail.hidden=selected===null;
  sheet.setAttribute('aria-expanded',String(listing||selected!==null));
  sheet.dataset.action=listing?'fold':'list';
  sheet.innerHTML=listing?`${icon('map',20)}<i><strong>Return to map</strong></i>`:`${icon('list',21)}<i><strong>${total(rows.length)}${group?' · '+scope:''}</strong>
    <small>${num(n)} mapped · ${num(rows.length-n)} list only</small></i><em>List</em>${icon('up',17)}`;
  const filterText=[filters.state,filters.cls?'Class '+filters.cls:'',filters.period==='unknown'?'Year unclear':filters.period?filters.period+'s':'',filters.coverage==='mapped'?'Mapped only':filters.coverage?'List only':''].filter(Boolean);
  $('#applied').innerHTML=filterText.length?btn('reset',escapeHTML(filterText.join(' · '))+' '+icon('close',15)):'';
  $('#list-head').innerHTML=`${group?`<div class="list-title scope">${scope}${btn('clearGroup','All results '+icon('close',15))}</div>`:''}
    <div class="summary"><div><b>${total(rows.length)}</b>
      <small>${shared?escapeHTML(locate(rows[0])):num(n)+' mapped · '+num(rows.length-n)+' list only'}</small></div>
      ${shared?btn('fold',mobile.matches?'Map '+icon('down',15):'Collapse '+icon('minus',15)):btn('sort',(order==='recent'?'Newest':'Oldest')+' '+icon(order==='recent'?'down':'up',16))}
    </div>`;
  if(!preserve){
    limit=50;renderRows();list.scrollTop=0;
  }
  if(selected!==null){
    const r=byId(selected);
    list.querySelector('.picked')?.classList.remove('picked');
    list.querySelector(`[data-id="${r.id}"]`)?.classList.add('picked');
    const peers=spread?index.members(spread).filter(other=>other.id!==selected):[];
    const where=r.position?(r.id===65984?'Location reported by source':'Approximate location'):'List only · No usable coordinates';
    detail.innerHTML=`<div class="details-nav">${btn('closeReport',icon('back',18)+(group?'Back to group':'Back to results'))}
      <button data-action="fold" aria-label="Close report">${icon('close',21)}</button></div>
      <article class="reading">
        <p class="eyebrow">BFRO #${r.id} · Class ${r.cls}</p>
        <h2>${escapeHTML(titleOf(r))}</h2>
        <small>${escapeHTML(r.date)} · ${escapeHTML(locate(r))}</small>
        <div class="label">${icon('pin',16)}${where}</div>
        ${r.excerpt?`<h3>Witness excerpt</h3><blockquote>“${escapeHTML(r.excerpt)}”</blockquote>`:''}
        ${r.url?`<a class="cta" target="_blank" rel="noreferrer" href="${escapeHTML(r.url)}">Full BFRO report ${icon('external',17)}</a>`:'<p>Archived report · Source unavailable</p>'}
        ${peers.length?`<div class="others"><b>Other reports at this point</b>${peers.map(v=>`<button data-id="${v.id}">#${v.id} · ${v.date} ${icon('right',14)}</button>`).join('')}</div>`:''}
      </article>`;
    detail.querySelector('button').focus({preventScroll:true});
  }
  if(driver){
    notice.hidden=!!index.mappedCount;
    if(!index.mappedCount)notice.textContent=matches.length?'Matching reports are list only':'No matching reports';
  }
}
function interrupt(){
  cancelAnimationFrame(flight);flight=0;tip.hidden=true;
  if(spread)collapse();
}
function go(target,after){
  cancelAnimationFrame(flight);flight=0;tip.hidden=true;
  if(!driver)return;
  const start={...camera},now=performance.now();
  const distance=Math.abs(target.zoom-start.zoom);
  const duration=reduced.matches?0:Math.min(820,335+distance*90);
  function step(time){
    const t=duration?Math.min(1,(time-now)/duration):1;
    const u=t*t*(3-2*t);
    driver.move(t>=1?target:between(start,target,u));
    if(refresh)cancelAnimationFrame(refresh);
    paint();
    if(t<1)flight=requestAnimationFrame(step);
    else{flight=0;after?.();paint()}
  }
  flight=requestAnimationFrame(step);
}
function actionFor(p){
  if(p.kind==='single')return 'Read report';
  return p.kind==='stack'||index.expansion(p)>MAX_ZOOM?'Show reports':'Zoom to split';
}
function markerName(p){
  if(p.kind==='single')return 'Open BFRO #'+p.id+' · '+titleOf(byId(p.id));
  return actionFor(p)+' · '+total(p.count)+(p.kind==='stack'?' at a shared location':'');
}
function hover(p,node){
  if(flight||spread||mobile.matches)return;
  const rows=index.members(p);
  const regions=[...new Set(rows.map(r=>r.state))];
  const hint=p.kind==='single'?rows[0].date+' · '+locate(rows[0]):(regions.length===1?regions[0]:regions.slice(0,2).join(', ')+(regions.length>2?' + '+(regions.length-2):''));
  tip.innerHTML=`<b>${p.kind==='single'?escapeHTML(titleOf(rows[0])):total(p.count)+' · '+actionFor(p)}</b><small>${escapeHTML(hint)}</small>`;
  tip.hidden=false;
  const [x,y]=screen(view,camera).point(p),offset=node.offsetHeight/2+12;
  tip.style.left=clamp(x-tip.offsetWidth/2,8,view.clientWidth-tip.offsetWidth-8)+'px';
  tip.style.top=(y<tip.offsetHeight+offset+10?y+offset:y-tip.offsetHeight-offset)+'px';
}
function makeNode(p){
  const node=document.createElement('div'),motion=document.createElement('div'),el=document.createElement('button');
  node.className='node';
  node.append(motion);motion.append(el);
  const n=p.count;
  const compact=view.clientWidth<360;
  const size=p.kind==='single'?28:p.kind==='stack'?37:compact&&n>=100?38:n>=400?51:n>=100?45:n>=25?39:n>=10?34:29;
  const level=n>=400?'massive':n>=100?'big':'';
  el.className=`dot ${p.kind} ${level} ${p.kind==='single'?byId(p.id).cls:''} ${n>=1000?'wide':''}`;
  el.style.setProperty('--size',size+'px');
  el.style.setProperty('--type',(size>=45?16:size>=34?14:12)+'px');
  el.innerHTML=p.kind==='single'?foot:num(n);
  el.setAttribute('aria-label',markerName(p));
  el.onclick=()=>choose(p);
  el.onpointerenter=el.onfocus=()=>hover(p,el);
  el.onpointerleave=el.onblur=()=>tip.hidden=true;
  pins.append(node);
  return {p,node,motion,el};
}
function parents(collection){
  const keys=new Map();
  for(const {p} of collection.values()){
    if(p.kind==='cluster')for(const child of index.children(p))keys.set(child.key,p);
  }
  return keys;
}
function shift(el,dx,dy,reverse=false){
  if(reduced.matches)return;
  el.animate([{transform:`translate(${dx}px,${dy}px) scale(.55)`,opacity:.15},{transform:'none',opacity:1}],
    {duration:reverse?160:260,easing:'cubic-bezier(.2,.8,.3,1)',direction:reverse?'reverse':'normal'});
}
function paint(){
  refresh=0;
  if(!index||!camera)return;
  const projection=screen(view,camera);
  const z=Math.floor(camera.zoom+1e-6);
  const items=index.query(projection.bounds,z);
  const next=new Map(),opening=z>lastLevel&&lastLevel>=0,closing=z<lastLevel;
  const from=opening?parents(nodes):null;
  for(const p of items){
    const [x,y]=projection.point(p);
    const entry=nodes.get(p.key)||makeNode(p);
    const {node,motion}=entry;
    node.style.transform=`translate3d(${x}px,${y}px,0)`;
    node.classList.toggle('highlight',p.key===spread?.key);
    node.classList.toggle('guide',p.key===group?.guide&&!flight);
    node.classList.toggle('active',selected!==null&&p.kind==='single'&&p.id===selected);
    if(entry.focus!==focusRows){
      entry.focus=focusRows;
      const related=focusRows&&index.members(p).some(r=>focusRows.has(r.id));
      node.classList.toggle('related',!!related);
      node.classList.toggle('outside',!!focusRows&&!related);
    }
    entry.el.tabIndex=spread?-1:0;
    if(!nodes.has(p.key)&&opening){
      const origin=from.get(p.key);
      if(origin){
        const [a,b]=projection.point(origin);
        shift(motion,a-x,b-y);
      }
    }
    next.set(p.key,entry);
  }
  const to=closing?parents(next):null;
  for(const [key,{node,el,p}] of nodes){
    if(next.has(key))continue;
    const dest=to?.get(key);
    if(!dest||reduced.matches){node.remove();continue}
    const [x,y]=projection.point(p),[a,b]=projection.point(dest);
    el.disabled=true;el.style.pointerEvents='none';
    node.setAttribute('aria-hidden','true');
    node.style.transform=`translate3d(${x}px,${y}px,0)`;
    const fade=node.animate([{opacity:1},{opacity:0,transform:`translate3d(${a}px,${b}px,0) scale(.45)`}],{duration:160,fill:'forwards'});
    fade.onfinish=()=>node.remove();
  }
  nodes=next;lastLevel=z;
  pins.classList.toggle('open',!!spread);
  if(spread)positionFan(projection);
  action('plus').disabled=camera.zoom>=MAX_ZOOM-.01;
  action('minus').disabled=camera.zoom<=2.01;
}
function buildFan(p,rows){
  spread=p;fan.replaceChildren();
  const shown=rows.slice().sort((a,b)=>a.id-b.id);
  for(const r of shown){
    const line=document.createElement('div'),node=document.createElement('div');
    line.className='arm';node.className='node branch';
    node.innerHTML=`<button class="dot" data-id="${r.id}" aria-label="BFRO #${r.id} · ${escapeHTML(r.title)}">${foot}#${r.id}</button>`;
    fan.append(line,node);
  }
  const hub=document.createElement('div');hub.className='node hub highlight';
  hub.innerHTML=`<button class="dot stack" style="--size:37px;--type:15px" aria-label="Collapse ${p.count} reports">${p.count}</button>`;
  hub.firstChild.onclick=()=>{if(group?.kind==='shared'||group?.kind==='close')clearGroup();else collapse()};
  fan.append(hub);
  paint();
  if(!reduced.matches)for(const n of fan.querySelectorAll('.branch')){
    n.animate([{transform:fan.dataset.origin,opacity:0},{transform:n.style.transform,opacity:1}],{duration:280,easing:'ease-out'});
  }
}
function positionFan(projection){
  const [x,y]=projection.point(spread);
  fan.dataset.origin=`translate(${x}px,${y}px)`;
  fan.lastElementChild.style.transform=fan.dataset.origin;
  const children=fan.children,count=(children.length-1)/2;
  const rx=Math.min(112,projection.width/2-61),ry=Math.min(80,projection.height/2-43);
  for(let i=0;i<count;i++){
    const theta=2*Math.PI*i/count-(count===2?0:Math.PI/2);
    const a=clamp(x+rx*Math.cos(theta),54,projection.width-54),b=clamp(y+ry*Math.sin(theta),25,projection.height-27);
    const line=children[i*2],node=children[i*2+1];
    line.style.width=Math.hypot(a-x,b-y)+'px';
    line.style.transform=`translate(${x}px,${y}px) rotate(${Math.atan2(b-y,a-x)}rad)`;
    node.style.transform=`translate(${a}px,${b}px)`;
    node.classList.toggle('active',+node.firstChild.dataset.id===selected);
  }
}
function collapse(){
  spread=null;fan.replaceChildren();pins.classList.remove('open');
  if(mounted())paint();
}
function remember(){
  trail.push({camera:{...camera},group,tab,spread});
  if(trail.length>35)trail.shift();
}
function choose(p){
  if(!mounted())return;
  tip.hidden=true;
  if(spread?.key===p.key){clearGroup();return}
  if(p.kind==='single'){openReport(p.id,false);return}
  const rows=orderByDate(index.members(p)),zoom=index.expansion(p);
  remember();collapse();selected=null;
  if(zoom&&zoom<=MAX_ZOOM){
    group={rows,kind:'area'};
    listing=false;
    const children=index.children(p);
    const center=frame(children,view,zoom);
    go({...center,zoom:Math.min(MAX_ZOOM,zoom+.28)});
    announce(total(p.count)+' in this group. Split into '+children.length+' map markers.');
  }else{
    group={rows,kind:p.kind==='stack'?'shared':'close'};
    listing=true;
    go({lat:p.lat,lng:p.lng,zoom:camera.zoom},()=>buildFan(p,rows));
    announce(total(p.count)+' at this location. Select a report number.');
  }
  render();
}

function show(title,body){
  modal.innerHTML=`<div class="modal-head"><h2 id="modal-title">${title}</h2><button data-action="dismiss" aria-label="Close">${icon('close',22)}</button></div>${body}`;
  modal.showModal();
}
function showFilters(){
  const states=[...new Set(reports.map(r=>r.state))].sort();
  const dates=[...new Set(reports.filter(r=>r.year).map(r=>String(Math.floor(r.year/10)*10)))].sort().reverse();
  const select=(name,label,values)=>`<label>${label}<select name="${name}">${values.map(([v,t])=>`<option value="${escapeHTML(v)}" ${filters[name]===v?'selected':''}>${escapeHTML(t)}</option>`).join('')}</select></label>`;
  show('Filter reports',`<form><div class="filter-grid">
    ${select('state','Region',[['','All regions'],...states.map(s=>[s,s])])}
    ${select('cls','BFRO class',[['','All classes'],['A','Class A'],['B','Class B'],['C','Class C']])}
    ${select('period','Encounter decade',[['','All dates'],...dates.map(d=>[d,d+'s']),['unknown','No single year']])}
    ${select('coverage','Location',[['','All reports'],['mapped','Mapped only'],['unmapped','List only']])}
    </div><div class="filter-actions"><button type="button" data-action="reset">Reset all</button><button class="cta">Apply filters</button></div></form>`);
  modal.querySelector('form').onsubmit=e=>{
    e.preventDefault();filters=Object.fromEntries(new FormData(e.target));modal.close();listing=false;apply();if(!index.mappedCount){listing=true;render()}
  };
}
function help(){
  show('Map key',`<div class="help">
    <p><b>Numbered circles</b> show the number of reports in a group. Select one to zoom to its next split. The list keeps the reports from that group together.</p>
    <p><b>Footprints</b> open individual reports. A stacked square means several reports share a point. Select it to fan out the report numbers. The lines lead back to the recorded location.</p>
    <p><b>Locations are approximate.</b> Counts describe reports, which may include multiple accounts of one event. The overview centers the contiguous US. Use Fit to include Alaska, Hawaii and Canada.</p>
    <p>BFRO · September 14, 2026. The reviewed archive contains 5,541 reports, including 1,138 with no usable point. These remain searchable. <a href="https://www.bfro.net/GDB/classify.asp" target="_blank" rel="noreferrer">BFRO classes</a></p>
    <p class="caption">${sourceName||'Loading map…'} · Supercluster. The header is an AI-generated illustration.</p>
    <p><a href="../">Compare all designs</a></p></div>`);
}
function setType(name){
  driver.type?.(name);
  for(const n of ['terrain','satellite'])action(n).setAttribute('aria-pressed',String(name===n));
}
const actions={
  key:help,dismiss:()=>modal.close(),filters:showFilters,
  reset:()=>{modal.close();filters=clean();search.value='';apply()},
  home:()=>preset('home'),shared:()=>preset('shared'),olympic:()=>preset('olympic'),ozette:()=>preset('ozette'),
  plus:()=>zoom(1),minus:()=>zoom(-1),back,clearGroup,closeReport,
  fit:()=>{const points=mapped(entries()).map(r=>r.position);interrupt();if(points.length)go(frame(points,view))},
  terrain:()=>setType('terrain'),satellite:()=>setType('satellite'),
  sort:()=>{order=order==='recent'?'oldest':'recent';render()},
  more:()=>{limit+=50;const y=list.scrollTop;renderRows();list.scrollTop=y},
  list:()=>{listing=true;render({preserve:true})},
  fold:()=>{
    if(selected!==null){closeReport(true);return}
    if(!mobile.matches&&group){clearGroup();return}
    selected=null;listing=false;render({preserve:true});paint();
  },
  search:()=>{if(spread||group?.kind==='shared'||group?.kind==='close')clearGroup();listing=true;render({preserve:true});search.focus()}
};
document.addEventListener('click',e=>{
  const el=e.target.closest('button[data-action],button[data-id]');
  if(!el||!index)return;
  if(el.dataset.id)openReport(el.dataset.id,el.classList.contains('result'));
  else actions[el.dataset.action]?.();
});
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||modal.open||e.target===search)return;
  if(selected!==null)closeReport();
  else if(listing&&!spread)actions.fold();
  else if(spread||trail.length)back();
});
search.addEventListener('input',()=>{
  clearTimeout(timer);timer=setTimeout(()=>apply(),150);
});
search.addEventListener('keydown',e=>{
  if(e.key==='Enter'){
    apply();
    if(matches.length===1)openReport(matches[0].id,true);
    else if(index.mappedCount)actions.fold();
    search.blur();
  }
});
new ResizeObserver(()=>{if(camera)onCamera(camera)}).observe(view);

async function boot(){
  const params=new URLSearchParams(location.search);
  const dataset=await fetch('./reports.json').then(r=>r.json());
  reports=dataset.reports;
  reports.forEach((r,rank)=>{
    r.rank=rank;r.search=[r.title,r.county,r.state,r.date,r.excerpt].join(' ').toLowerCase();
    lookup.set(r.id,r);
  });
  fullIndex=createIndex(reports);
  camera=home();apply({fit:false});
  const start=params.get('example');
  function ready(){
    notice.hidden=true;paint();
    if(['olympic','shared','ozette'].includes(start))preset(start);
  }
  let failed=false;
  async function outline(reason){
    if(failed)return;
    failed=true;
    driver?.destroy();surface.replaceChildren();
    $('#basemap').hidden=true;
    $('#fallback').hidden=false;
    sourceName='Outline map · Natural Earth. Generalized geography only. '+reason+'.';
    $('#fallback').title=sourceName;
    const {createOutline}=await import('./outline.mjs');
    driver=await createOutline(surface,camera,onCamera,interrupt);
    ready();
  }
  if(params.get('map')==='outline')return outline('Outline preview selected');
  try{
    const real=await useGoogle(surface,camera,onCamera,interrupt,outline);
    if(failed){real.destroy();return}
    driver=real;sourceName='Google Maps · Live terrain and satellite imagery';
    $('#basemap').hidden=false;ready();
  }catch(error){
    await outline(error.message);
  }
}
boot().catch(()=>{notice.hidden=false;notice.textContent='Map unavailable. Reload the local preview.'});
