// The raster roadmap accepts local styles without provisioning a cloud map ID.
function styles(dark) {
  const fill = dark ? '#213633' : '#e9ecdc';
  const rule = (featureType, elementType, color) =>
    ({ featureType, elementType, stylers: [{ color }] });
  const hide = featureType => ({ featureType, stylers: [{ visibility: 'off' }] });
  return [
    rule('all', 'geometry', fill),
    rule('all', 'labels.text.fill', dark ? '#a2bdb8' : '#496054'),
    rule('all', 'labels.text.stroke', fill),
    hide('poi'), hide('transit'),
    { elementType: 'labels.icon', stylers: [{ visibility: 'off' }] },
    rule('landscape.natural', 'geometry', dark ? '#203634' : '#e4ebd6'),
    rule('landscape.natural.landcover', 'geometry', dark ? '#28433c' : '#cedebf'),
    rule('poi.park', 'geometry', dark ? '#25483e' : '#bed6af'),
    { featureType: 'poi.park', elementType: 'geometry', stylers: [{ visibility: 'on' }] },
    rule('water', 'geometry', dark ? '#0b1d24' : '#a7cbd0'),
    rule('water', 'labels.text.fill', dark ? '#729797' : '#37666f'),
    rule('water', 'labels.text.stroke', dark ? '#0b1d24' : '#b5d4d8'),
    rule('road', 'geometry', dark ? '#385050' : '#fdfbf2'),
    rule('road.highway', 'geometry.fill', dark ? '#445951' : '#fff8de'),
    rule('road.highway', 'geometry.stroke', dark ? '#273e40' : '#d4c7af'),
    rule('administrative', 'geometry.stroke', dark ? '#65817d' : '#93a48c'),
  ];
}

const lightStyle = styles(false), darkStyle = styles(true);

export function createGoogle(host, initial, changed, interrupt) {
  const maps = window.google.maps;
  const map = new maps.Map(host, {
    center: { lat: initial.lat, lng: initial.lng }, zoom: initial.zoom,
    mapTypeId: 'roadmap', renderingType: maps.RenderingType.RASTER, styles: lightStyle,
    isFractionalZoomEnabled: true, minZoom: 2, maxZoom: 18, tilt: 0, heading: 0,
    disableDefaultUI: true, clickableIcons: false, gestureHandling: 'greedy',
    keyboardShortcuts: true, backgroundColor: '#bad2cd',
  });
  const sync = () => {
    const origin = map.getCenter(), zoom = map.getZoom();
    if (origin && Number.isFinite(zoom)) {
      changed({ lat: origin.lat(), lng: origin.lng(), zoom });
    }
  };
  const events = [
    map.addListener('bounds_changed', sync),
    map.addListener('idle', sync),
    map.addListener('dragstart', interrupt),
  ];
  host.addEventListener('wheel', interrupt, { passive: true });
  host.addEventListener('pointerdown', interrupt);
  sync();
  let shapes = [];
  return {
    move({ lat, lng, zoom }) {
      map.moveCamera({ center: { lat, lng }, zoom });
    },
    type(mode) {
      map.setOptions({
        mapTypeId: mode === 'satellite' ? 'hybrid' : mode === 'terrain' ? 'terrain' : 'roadmap',
        styles: mode === 'dark' ? darkStyle : mode === 'roadmap' ? lightStyle : [],
      });
    },
    boundaries(rings = []) {
      shapes.forEach(poly => poly.setMap(null));
      shapes = (rings || []).filter(r => r.length > 2).map(paths => new maps.Polygon({
        paths, map, strokeWeight: 2, strokeColor: '#bb551e',
        fillColor: '#ec792d', fillOpacity: 0.18, clickable: false,
      }));
    },
    destroy() {
      shapes.forEach(poly => poly.setMap(null));
      events.forEach(event => event.remove());
      host.removeEventListener('wheel', interrupt);
      host.removeEventListener('pointerdown', interrupt);
      host.replaceChildren();
    },
  };
}
