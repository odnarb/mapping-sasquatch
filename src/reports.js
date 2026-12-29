export function filterReports(reports, region, query) {
  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return reports.filter(report => {
    if (region && report.region !== region) return false;
    const text = [report.id, report.title, report.county, report.nearest_town].filter(Boolean).join(' ').toLowerCase();
    return terms.every(term => text.includes(term));
  });
}

export function dateLabel(report) {
  const date = report.reported_date;
  if (date?.precision === 'multiple_incidents') return 'Multiple incidents';
  if (date?.value) return date.value; // Date-only text: never convert via a timezone.
  return 'Date uncertain or unspecified';
}

export function locationLabel(report) {
  if (report.status === 'archived') return 'Archived · source unavailable';
  if (report.map_status === 'source_reported_site') return 'Reported site · accuracy unknown';
  if (report.map_status === 'approximate_location') return 'Approximate map location';
  if (report.map_status === 'area_only') return 'Approximate area only';
  return 'No usable map location';
}
