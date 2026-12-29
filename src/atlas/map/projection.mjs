export const clamp=(n,lo,hi)=>Math.max(lo,Math.min(n,hi));
const rad=Math.PI/180;
export const X=lng=>(lng+180)/360;
export const Y=lat=>(1-Math.asinh(Math.tan(clamp(lat,-85,85)*rad))/Math.PI)/2;
const lon=x=>((x%1+1)%1)*360-180;
const lat=y=>Math.atan(Math.sinh(Math.PI*(1-2*y)))/rad;
export function screen(view,cam) {
  const {width,height}=view;
  const k=256*2**cam.zoom,x=X(cam.lng),y=Y(cam.lat);
  const dx=(width/2+65)/k,dy=(height/2+65)/k;
  return {
    width,height,scale:k,
    bounds:[dx>=.5?-180:lon(x-dx),lat(y+dy),dx>=.5?180:lon(x+dx),lat(y-dy)],
    point(p){
      const d=X(p.lng)-x;
      return [width/2+(d-Math.round(d))*k,height/2+(Y(p.lat)-y)*k];
    }
  }
}
export function frame(points,view,maxZoom=12){
  const xs=points.map(p=>X(p.lng)),ys=points.map(p=>Y(p.lat));
  const left=Math.min(...xs),right=Math.max(...xs),top=Math.min(...ys),bottom=Math.max(...ys);
  const w=Math.max(180,view.width-(view.width<500?42:110));
  const h=Math.max(120,view.height-view.top-view.bottom);
  const z=Math.log2(Math.min(w/(right-left),h/(bottom-top))/256);
  return centerOn({lat:lat((top+bottom)/2),lng:lon((left+right)/2)},clamp(z,2,maxZoom),view);
}
export function centerOn(point,zoom,view){
  const dy=(view.top-view.bottom)/2;
  return {lat:lat(Y(point.lat)-dy/(256*2**zoom)),lng:point.lng,zoom};
}
export function home(view){
  const points=[{lat:50,lng:-127},{lat:24,lng:-65}];
  const target=frame(points,view,5.5);
  if(view.width<500)target.zoom=Math.max(target.zoom,3.01);
  if(view.width<360){target.zoom=3;target.lng=-97.15}
  return target;
}
// Interpolate in projected world space. When zooming in, finish most of the
// pan early, so the target stays in the viewport throughout the approach.
export function between(a,b,t){
  const z=b.zoom-a.zoom;
  const factor=Math.abs(z)<.01?t:(1-2**(-t*z))/(1-2**(-z));
  let dx=X(b.lng)-X(a.lng);
  dx-=Math.round(dx);
  return {lat:lat(Y(a.lat)+(Y(b.lat)-Y(a.lat))*factor),lng:lon(X(a.lng)+dx*factor),zoom:a.zoom+t*z};
}
