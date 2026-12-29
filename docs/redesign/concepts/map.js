// Project each report in the same Web Mercator frame as the offline basemap.
const frame = { w: 1792, h: 1536 };
const project = ({lat, lng}) => [
  ((lng+180)/360*512 - 77)*256,
  ((1 - Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)*256 - 176)*256
];
const placeNames = [
  ['Seattle',47.606,-122.332,'city'],['Port Angeles',48.118,-123.43,'town'],
  ['Olympia',47.04,-122.9,'city'],['Victoria',48.428,-123.365,'city'],
  ['Forks',47.951,-124.385,'town'],['Tacoma',47.25,-122.44,'city'],
  ['Mt Olympus',47.801,-123.711,'summit'],['Aberdeen',46.976,-123.816,'town'],
  ['PACIFIC OCEAN',47.46,-124.96,'ocean'],['Sequim',48.08,-123.10,'town'],
  ['Strait of Juan de Fuca',48.258,-123.765,'strait'],
  ['OLYMPIC NATIONAL PARK',47.616,-123.73,'park'],
  ['Port Townsend',48.116,-122.76,'town'],['Shelton',47.212,-123.102,'town'],
  ['Neah Bay',48.368,-124.62,'town'],['Ocean Shores',47.008,-124.16,'town'],
  ['Bremerton',47.566,-122.63,'town'],['Quinault',47.467,-123.85,'town'],
  ['Lake Crescent',48.056,-123.82,'lake'],['Eatonville',46.868,-122.264,'town'],
  ['La Push',47.908,-124.636,'town'],['Elma',47.003,-123.402,'town'],
  ['Port Orchard',47.54,-122.645,'town'],['Lake Cushman',47.447,-123.24,'lake'],
  ['Everett',47.98,-122.205,'town'],['Sooke',48.377,-123.72,'town']
];
let center=null, zoom=1, density=false, dragging, inMotion=false;
function resetView(){center=null;zoom=1}
function focusReport(report){
  center=project(report.point);
  zoom=1.65;
}
function mapShell(){
  return `<section class="map" aria-label="Map of approximate report locations">
    <div class="world"></div>
    <div class="maptools">${button('plus','Zoom in','zoom-in')}${button('minus','Zoom out','zoom-out')}${button('focus','Reset map','fit')}</div>
    <div class="north" aria-hidden="true">N<svg viewBox="0 0 18 22"><path d="M9 1 1 21 9 16 17 21Z" fill="currentColor"/><path d="M9 3 9 15 15 19Z" fill="var(--paper)"/></svg></div>
    <div class="scale"></div>
    <button class="credit" data-do="sources">OpenFreeMap · © OpenMapTiles · © OpenStreetMap · Mapzen</button>
  </section>`;
}
// Join nearby markers in screen space. Keep the selected report out of every group.
function groups(points, radius){
  const result=[];
  for (const point of points){
    const g=result.find(k=>Math.hypot(k.x-point.x,k.y-point.y)<radius);
    if(!g){result.push({...point,rows:[point.r]});continue}
    g.rows.push(point.r);
    g.x+=(point.x-g.x)/g.rows.length;
    g.y+=(point.y-g.y)/g.rows.length;
  }
  // As the centers shift, two groups can end up touching. Join them until disjoint.
  for(let i=0;i<result.length;i++){
    for(let j=i+1;j<result.length;j++){
      const a=result[i],b=result[j];
      if(Math.hypot(a.x-b.x,a.y-b.y)>=radius)continue;
      const weight=b.rows.length/(a.rows.length+b.rows.length);
      a.x+=(b.x-a.x)*weight;a.y+=(b.y-a.y)*weight;
      a.rows.push(...b.rows);result.splice(j,1);i=-1;break;
    }
  }
  return result;
}
function drawMap(){
  const root=document.querySelector('.world');
  if(!root) return;
  const w=root.clientWidth,h=root.clientHeight;
  if(!w||!h)return;
  const dark=mode==='patterns', small=w<550;
  const mobile=window.innerWidth<=760;
  const scale=zoom*Math.max(w/frame.w,h/frame.h,Math.min(w/(small?960:1140),h/(small?1110:1030)));
  const [cx,cy]=center||[small&&!dark?800:848,793];
  const X=Math.min(Math.max(cx,w/(2*scale)),frame.w-w/(2*scale));
  const Y=Math.min(Math.max(cy,h/(2*scale)),frame.h-h/(2*scale));
  root.dataset.x=X;
  root.dataset.y=Y;
  const xy=pos=>{const [a,b]=project(pos);return [(a-X)*scale+w/2,(b-Y)*scale+h/2]};
  root.dataset.scale=scale;
  const layout=(x,y)=>`left:${x}px;top:${y}px;`;
  root.style.backgroundSize=`${frame.w*scale}px ${frame.h*scale}px`;
  root.style.backgroundPosition=`${w/2-X*scale}px ${h/2-Y*scale}px`;
  const visible=matching(), ids=new Set(visible.map(r=>r.id));
  const points=(dark&&context?base():visible).filter(r=>r.point).map(r=>{
    const [x,y]=xy(r.point);return {x,y,r};
  }).filter(({x,y})=>x>-8&&x<w+8&&y>-8&&y<h+8);
  let html='', labels='', reserve=[];
  if(dark){
    for(const {r,x,y} of points){
      const hit=ids.has(r.id);
      html+=hit?`<button data-open="${r.id}" aria-label="${esc(r.title)}" title="${esc(r.title)}" class="light ${r.id===selected?'bright':''}" style="${layout(x,y)}"></button>`:
        `<i class="ghost" style="${layout(x,y)}"></i>`;
      if(hit)reserve.push([x-9,y-9,x+9,y+9]);
    }
  }else if(density){
    const canvas=document.createElement('canvas');
    canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext('2d');
    for(const {x,y} of points){
      const radius=Math.max(24, Math.min(w,h)*.064);
      const g=ctx.createRadialGradient(x,y,0,x,y,radius);
      g.addColorStop(0,'rgba(0,0,0,.40)'); g.addColorStop(1,'transparent');
      ctx.fillStyle=g;ctx.fillRect(x-radius,y-radius,radius*2,radius*2);
    }
    const img=ctx.getImageData(0,0,w,h), d=img.data;
    for(let i=0;i<d.length;i+=4){
      const t=d[i+3]/255;
      d[i]=Math.min(255,t*450);d[i+1]=150-t*85;d[i+2]=Math.max(20,170-t*215);d[i+3]=Math.min(220,t*405);
    }
    ctx.putImageData(img,0,0);canvas.setAttribute('aria-hidden','true');
    root.replaceChildren(canvas);
  }else{
    const focus=points.find(p=>p.r.id===selected);
    const others=points.filter(p=>p!==focus);
    for(const {x,y,rows} of groups(others,small?39:44)){
      const single=rows.length===1, r=rows[0], n=rows.length;
      const label=single?r.title:`${n} reports in this group`;
      html+=`<button class="spot ${single?'single c'+r.cls:n>=6?'large':''}" style="${layout(x,y)}" aria-label="${esc(label)}" title="${esc(label)}" ${single?`data-select="${r.id}"`:`data-group="${rows.map(r=>r.id)}"`}>${single?'':n}</button>`;
      const d=single?10:18;
      reserve.push([x-d,y-d,x+d,y+d]);
    }
    if(focus){
      const {x,y,r}=focus;
      html+=`<button data-open="${r.id}" class="focuspin" aria-label="Open ${esc(r.title)}" style="${layout(x,y)}">${foot}</button>`;
      reserve.push([x-22,y-49,x+22,y+4]);
    }
  }
  // Suppress a label when no legible placement is available next to its point.
  const measure=document.createElement('canvas').getContext('2d');
  for(const [name,lat,lng,type] of placeNames){
    const [x,y]=xy({lat,lng});
    if(small && ['park','strait','ocean','lake'].includes(type))continue;
    const city=type==='city',town=city||type==='town',water=['ocean','lake','strait'].includes(type);
    const size=city?(small?13:16):(small?11:13);
    measure.font=`650 ${size}px "DM Sans"`;
    const width=measure.measureText(name).width+8+(water||type==='park'?name.length*2:10);
    const shifts=town?[[8,-10],[-width,-10],[-width/2,-26],[-width/2,6]]:[[ -width/2,-10 ]];
    for(const [dx,dy] of shifts){
      const l=x+dx,t=y+dy,rr=l+width,b=t+20;
      if(l<6||rr>w-6||t<6||b>h-14||(rr>w-72&&t<230)||(!dark&&l<240&&t<72))continue;
      if(mobile&&(!dark&&t<124||dark&&t<48))continue;
      if(reserve.some(([a,b1,c,d])=>l<c&&rr>a&&t<d&&b>b1))continue;
      labels+=`<span aria-hidden="true" class="place ${type}" style="${layout(l,t)}width:${width}px;font-size:${size}px">${type==='summit'?icon('mountain',15):''}${name}</span>`;
      if(town)labels+=`<i class="town-dot" style="${layout(x,y)}"></i>`;
      reserve.push([l-3,t-2,rr+3,b+2]);break;
    }
  }
  if(!dark&&density) root.insertAdjacentHTML('beforeend',labels);
  else root.innerHTML=labels+html;
  const miles=zoom>2?5:zoom>1.1||w<360?10:20;
  const latitude=Math.atan(Math.sinh(Math.PI*(1-2*(Y/256+176)/512)));
  const len=miles*1609.344*scale/(40075016.686/131072*Math.cos(latitude));
  root.parentElement.querySelector('.scale').innerHTML=`<span style="width:${len}px">${miles} mi</span>`;
}
function activateMap(){
  const root=document.querySelector('.world');
  if(!root)return;
  root.addEventListener('pointerdown',e=>{
    if(e.target.closest('button'))return;
    root.setPointerCapture(e.pointerId);
    dragging={x:e.clientX,y:e.clientY,origin:[+root.dataset.x,+root.dataset.y]};
  });
  root.addEventListener('pointermove',e=>{
    if(!dragging||inMotion)return;
    inMotion=true;
    requestAnimationFrame(()=>{
      if(dragging){
        center=[dragging.origin[0]+(dragging.x-e.clientX)/root.dataset.scale,
          dragging.origin[1]+(dragging.y-e.clientY)/root.dataset.scale];
        drawMap();
      }
      inMotion=false;
    });
  });
  root.addEventListener('lostpointercapture',()=>dragging=null);
  drawMap();
}
