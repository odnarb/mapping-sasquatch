// Uses the existing browser key when served by the project's Vite server.
// Direct file/static previews do not embed or persist any credentials.
const key=import.meta.env?.VITE_GOOGLE_MAPS_API_KEY;
export async function useGoogle(host,initial,changed,interrupt,failed){
  if(!key)throw Error('No Maps key on this preview server');
  const maps=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('Maps request timed out')),12500);
    const script=document.createElement('script');
    script.async=true;
    window.gm_authFailure=()=>{
      clearTimeout(timer);
      reject(Error('Maps authorization failed'));
      failed('Maps authorization failed');
    };
    window.atlasReady=()=>{clearTimeout(timer); resolve(window.google.maps)};
    script.onerror=()=>{clearTimeout(timer); reject(Error('Maps network error'))};
    script.src='https://maps.googleapis.com/maps/api/js?loading=async&v=weekly&callback=atlasReady&key='+encodeURIComponent(key);
    document.head.append(script);
  });
  const {Map:GoogleMap}=await maps.importLibrary('maps');
  const map=new GoogleMap(host,{
    center:{lat:initial.lat,lng:initial.lng},zoom:initial.zoom,minZoom:2,maxZoom:18,
    mapTypeId:'terrain',renderingType:maps.RenderingType.VECTOR,
    isFractionalZoomEnabled:true,tilt:0,heading:0,tiltInteractionEnabled:false,
    headingInteractionEnabled:false,disableDefaultUI:true,clickableIcons:false,
    gestureHandling:'greedy',keyboardShortcuts:true,backgroundColor:'#bdcfbc'
  });
  function sync(){
    const origin=map.getCenter();
    if(!origin||!Number.isFinite(map.getZoom()))return;
    changed({lat:origin.lat(),lng:origin.lng(),zoom:map.getZoom()});
  }
  // Only a flat, north-up view is used. Native controls, gestures and programmed
  // moves all publish the exact same Web Mercator camera to the marker layer.
  const events=[map.addListener('bounds_changed',sync),map.addListener('dragstart',interrupt),map.addListener('idle',sync)];
  host.addEventListener('wheel',interrupt,{passive:true});
  host.addEventListener('pointerdown',interrupt);
  sync();
  return {
    move({lat,lng,zoom}){map.moveCamera({center:{lat,lng},zoom});sync()},
    type(mode){map.setMapTypeId(mode==='satellite'?'hybrid':'terrain')},
    destroy(){
      for(const evt of events)evt.remove();
      host.removeEventListener('wheel',interrupt);
      host.removeEventListener('pointerdown',interrupt);
      host.replaceChildren();
    }
  };
}
