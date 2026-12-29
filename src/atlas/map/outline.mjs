// A local overview for when the Google basemap is unavailable. The layers
// share the north-up, 256-pixel Web Mercator camera used by the report pins.
import { getGeography } from './geography.mjs';
const clamp = (n, a, b) => Math.max(a, Math.min(b, n));
const rad = Math.PI / 180;
const worldX = lng => (lng + 180) / 360;
const worldY = lat => (1 - Math.asinh(Math.tan(clamp(lat, -85.051, 85.051) * rad)) / Math.PI) / 2;
const longitude = x => ((x % 1 + 1) % 1) * 360 - 180;
const latitude = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) / rad;

function shape({rings}) {
  const path = new Path2D();
  let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
  for (const ring of rings) {
    ring.forEach(([lng, lat], i) => {
      const x = worldX(lng), y = worldY(lat);
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
      if (i) path.lineTo(x, y);
      else path.moveTo(x, y);
    });
    path.closePath();
  }
  return {path, left, top, right, bottom};
}

function placeLabels(ctx, labels, x, y, width, height, scale, zoom, dark) {
  const boxes = [];
  for (const label of labels) {
    const {name, kind, lng, lat, minZoom} = label;
    if (zoom < minZoom || (kind === 'country' && zoom > 6.2) ||
        (kind === 'state' && zoom > 8)) continue;
    const d = worldX(lng) - x;
    const px = width / 2 + (d - Math.round(d)) * scale;
    const py = height / 2 + (worldY(lat) - y) * scale;
    if (px < 0 || px > width || py < 10 || py > height - 10) continue;
    const city = kind === 'city', country = kind === 'country', sea = kind === 'water';
    const title = city || sea ? name : name.toUpperCase();
    ctx.font = sea ? 'italic 16px Newsreader,serif' :
      country ? '580 14px "DM Sans",sans-serif' :
        city ? '600 12px "DM Sans",sans-serif' : '570 11px "DM Sans",sans-serif';
    ctx.letterSpacing = city ? '0px' : country ? '3px' : '1.5px';
    const w = ctx.measureText(title).width;
    const l = (city ? px + 6 : px - w / 2);
    const box = [city ? px - 5 : l - 5, py - 10, l + w + 5, py + 10];
    if (box[0] < 0 || box[2] > width ||
        boxes.some(b => b[2] > box[0] && b[0] < box[2] && b[1] < box[3] && b[3] > box[1])) continue;
    boxes.push(box);
    ctx.fillStyle = dark ? '#adc9c1' : sea ? '#40696f' : city ? '#354f45' : '#657765';
    ctx.strokeStyle = dark ? '#132729' : sea ? '#b9d5d6' : 'rgba(245,246,229,.92)';
    ctx.lineWidth = 3;
    ctx.lineJoin = 'round';
    ctx.textBaseline = 'middle';
    ctx.strokeText(title, l, py);
    ctx.fillText(title, l, py);
    if (city) {
      ctx.beginPath();
      ctx.arc(px, py, 2, 0, 2 * Math.PI);
      ctx.stroke();
      ctx.fill();
    }
  }
}

// Finer location references where the outline has no street-level detail.
function graticule(ctx, x, y, width, height, scale, zoom, dark) {
  if (zoom < 6) return;
  ctx.save();
  ctx.lineWidth = 1;
  ctx.strokeStyle = dark ? '#53777266' : 'rgba(54,92,77,.13)';
  ctx.fillStyle = dark ? '#a1b8b6' : '#455f57';
  ctx.font = '11px "DM Sans",sans-serif';
  ctx.beginPath();
  const spacing = 360 * 145 / scale;
  const decade = 10 ** Math.floor(Math.log10(spacing));
  const step = [1, 2, 5, 10].find(n => n * decade >= spacing) * decade;
  const digits = Math.max(0, -Math.floor(Math.log10(step)));
  const center = longitude(x), half = 180 * width / scale;
  for (let n = Math.ceil((center-half) / step); n*step < center+half; n++) {
    const lon = n * step;
    const px = width / 2 + (lon - center) * scale / 360;
    ctx.moveTo(px, 0);
    ctx.lineTo(px, height);
    const degrees = longitude(worldX(lon));
    if (zoom >= 9) ctx.fillText(Math.abs(degrees).toFixed(digits) + '°' + (degrees < 0 ? 'W' : 'E'), px+4, 16);
  }
  const south = latitude(y + height / (2*scale)), north = latitude(y - height / (2*scale));
  for (let n = Math.ceil(south / step); n * step < north; n++) {
    const lat = n * step;
    const py = height / 2 + (worldY(lat)-y) * scale;
    ctx.moveTo(0, py);
    ctx.lineTo(width, py);
    if (zoom >= 9 && py > 35) ctx.fillText(Math.abs(lat).toFixed(digits) + '°' + (lat < 0 ? 'S' : 'N'), 7, py-5);
  }
  ctx.stroke();
  ctx.restore();
}

export async function createOutline(host, initial, changed, interrupt) {
  const {regions, lakes, labels: places} = await getGeography();
  const labels = places.slice();
  const land = regions.map(shape), inland = lakes.map(shape);
  labels.unshift(...[
    ['Pacific Ocean', -133, 36], ['Atlantic Ocean', -61, 34], ['Gulf of Mexico', -90.5, 24.5]
  ].map(([name,lng,lat]) => ({name,lng,lat,kind:'water',minZoom:3})));
  // Regional town labels at closer zooms on the Olympic Peninsula.
  labels.push(...[
    ['Forks',-124.385,47.951], ['Port Angeles',-123.43,48.118],
    ['Tacoma',-122.44,47.25], ['Aberdeen',-123.816,46.976],
    ['Sequim',-123.10,48.08], ['Port Townsend',-122.76,48.116],
    ['Shelton',-123.102,47.212], ['Neah Bay',-124.62,48.368],
    ['Ocean Shores',-124.16,47.008], ['Bremerton',-122.63,47.566],
    ['Quinault',-123.85,47.467], ['Eatonville',-122.264,46.868],
    ['La Push',-124.636,47.908], ['Elma',-123.402,47.003],
    ['Port Orchard',-122.645,47.54], ['Everett',-122.205,47.98],
    ['Sooke',-123.727,48.377]
  ].map(([name,lng,lat],i) => ({name,lng,lat,kind:'city',minZoom:i<4 ? 7 : 8})));
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;cursor:grab;touch-action:none;';
  const ctx = canvas.getContext('2d', {alpha:false});
  host.append(canvas);
  let camera = {...initial}, width, height, ratio, frame = 0, stopped = false, dark = false;

  function draw() {
    frame = 0;
    if (stopped || !width || !height) return;
    const {zoom, lat, lng} = camera;
    const water = dark ? '#0a1c22' : '#aacecf';
    const scale = 256 * 2**zoom, x = worldX(lng), y = worldY(lat);
    ctx.setTransform(ratio,0,0,ratio,0,0);
    ctx.fillStyle = water;
    ctx.fillRect(0,0,width,height);
    const dx = width / (2*scale), dy = height / (2*scale);
    ctx.lineJoin = 'round';
    for (let wrap = Math.floor(x-dx); wrap <= Math.floor(x+dx)+1; wrap++) {
      const origin = x-wrap;
      ctx.save();
      ctx.translate(width/2-origin*scale, height/2-y*scale);
      ctx.scale(scale,scale);
      const visible = s => s.left <= origin+dx && s.right >= origin-dx &&
                            s.top <= y+dy && s.bottom >= y-dy;
      const shapes = land.filter(visible);
      ctx.fillStyle = dark ? '#223b39' : '#e7ebd5';
      for (const s of shapes) ctx.fill(s.path,'evenodd');
      ctx.lineWidth = 2.2 / scale;
      ctx.strokeStyle = 'rgba(92,116,87,.12)';
      for (const s of shapes) ctx.stroke(s.path);
      ctx.lineWidth = 1.15 / scale;
      ctx.strokeStyle = dark ? '#3e605e' : '#fffef1';
      for (const s of shapes) ctx.stroke(s.path);
      ctx.fillStyle = water;
      for (const s of inland) if (visible(s)) {
        ctx.fill(s.path,'evenodd');
        ctx.stroke(s.path);
      }
      ctx.restore();
    }
    graticule(ctx,x,y,width,height,scale,zoom,dark);
    placeLabels(ctx,labels,x,y,width,height,scale,zoom,dark);
    changed({...camera});
  }

  function resize() {
    const rect = host.getBoundingClientRect();
    width = rect.width;
    height = rect.height;
    ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width*ratio);
    canvas.height = Math.round(height*ratio);
    draw();
  }
  function move(next) {
    if (frame) cancelAnimationFrame(frame);
    camera = {...camera, ...next};
    camera.lat = clamp(camera.lat,-84,84);
    camera.lng = longitude(worldX(camera.lng));
    camera.zoom = clamp(camera.zoom,2,18);
    draw();
  }
  function update(x, y, zoom) {
    camera = {lat:clamp(latitude(y),-84,84),lng:longitude(x),zoom};
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function point(event) {
    const rect = canvas.getBoundingClientRect();
    return [event.clientX - rect.left - width/2, event.clientY - rect.top - height/2];
  }
  function anchor([a,b]) {
    const scale = 256 * 2**camera.zoom;
    return [worldX(camera.lng)+a/scale, worldY(camera.lat)+b/scale];
  }
  function dragTo([ax,ay], [px,py], zoom) {
    zoom = clamp(zoom,2,18);
    const scale = 256 * 2**zoom;
    update(ax-px/scale, ay-py/scale, zoom);
  }
  const pointers = new Map();
  let gesture;
  function measurement() {
    const [a,b] = pointers.values();
    if (!b) return {center:a,distance:1};
    return {center:[(a[0]+b[0])/2, (a[1]+b[1])/2],
            distance:Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]))};
  }
  function reanchor() {
    canvas.style.cursor = pointers.size ? 'grabbing' : 'grab';
    if (!pointers.size) { gesture = null; return; }
    const {center,distance} = measurement();
    gesture = {at:anchor(center),distance,zoom:camera.zoom};
  }
  const events = new AbortController();
  const listen = (type,fn) => canvas.addEventListener(type,fn,{signal:events.signal,passive:false});
  listen('pointerdown', e=>{
    if (e.button !== 0) return;
    interrupt();
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,point(e));
    reanchor();
  });
  listen('pointermove', e=>{
    if (!pointers.has(e.pointerId) || !gesture) return;
    pointers.set(e.pointerId,point(e));
    const {center,distance} = measurement();
    dragTo(gesture.at,center,gesture.zoom+Math.log2(distance/gesture.distance));
  });
  for (const type of ['pointerup','pointercancel','lostpointercapture']) {
    listen(type, e=>{ if (pointers.delete(e.pointerId)) reanchor(); });
  }
  listen('wheel', e=>{
    e.preventDefault();
    interrupt();
    const p = point(e);
    const unit = e.deltaMode===1 ? 16 : e.deltaMode===2 ? height : 1;
    dragTo(anchor(p),p,camera.zoom-clamp(e.deltaY*unit*(e.ctrlKey ? .024 : .0055),-1,1));
    if (pointers.size) reanchor();
  });
  listen('dblclick', e=>{
    e.preventDefault();
    interrupt();
    const p = point(e);
    dragTo(anchor(p),p,camera.zoom+(e.shiftKey?-1:1));
  });
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  resize();
  document.fonts.ready.then(()=>{ if (!stopped && !frame) draw(); });
  return {
    move,
    type(mode) {
      dark = mode === 'dark';
      draw();
    },
    destroy() {
      stopped = true;
      events.abort();
      observer.disconnect();
      if (frame) cancelAnimationFrame(frame);
      canvas.remove();
    }
  };
}
