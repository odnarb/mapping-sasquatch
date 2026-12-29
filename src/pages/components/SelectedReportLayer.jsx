import { useEffect } from 'react';
import { useMap } from '@vis.gl/react-google-maps';

export default function SelectedReportLayer({ report, visibleReports }) {
  const map = useMap();
  useEffect(() => {
    if (!map || !window.google) return;
    if (!report) {
      if (visibleReports.length === 1) {
        map.panTo(visibleReports[0].position);
        map.setZoom(10);
      } else if (visibleReports.length > 1) {
        const bounds = new window.google.maps.LatLngBounds();
        visibleReports.forEach(r => bounds.extend(r.position));
        map.fitBounds(bounds, 40);
      }
      return;
    }
    const polygons = (report.boundary_rings || []).map(path => new window.google.maps.Polygon({
      map, paths: path, strokeColor: '#b88b2e', fillColor: '#b88b2e', fillOpacity: 0.18,
      strokeWeight: 2, clickable: false,
    }));
    if (polygons.length) {
      const bounds = new window.google.maps.LatLngBounds();
      report.boundary_rings.flat().forEach(point => bounds.extend(point));
      if (report.position) bounds.extend(report.position);
      map.fitBounds(bounds, 40);
    } else if (report.position) {
      map.panTo(report.position);
      map.setZoom(10);
    }
    return () => polygons.forEach(polygon => polygon.setMap(null));
  }, [map, report, visibleReports]);
  return null;
}
