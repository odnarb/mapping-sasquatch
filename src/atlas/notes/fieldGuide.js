import forest from '../art/hoh.png'
import beach from '../art/beach.png'
import ridge from '../art/ridge.png'

// Only these three reports have an editorial introduction and original artwork.
// The transcript is always taken from the selected record, never this copy.
export const features = [
  {
    id: 57781,
    image: forest,
    place: 'Hoh Rain Forest',
    title: 'A crossing on Upper Hoh Road',
    deck: 'On the drive back from the Hoh Rain Forest, two visitors described a figure crossing the road in three strides.',
    quote: 'There was very little traffic in either direction and we pretty much had the road to ourselves.',
  },
  {
    id: 28087,
    image: beach,
    place: 'Shi Shi Beach',
    title: 'Moonlight on Shi Shi Beach',
    deck: 'Three backpackers woke to the sound of a dog giving chase. In the moonlight, one of them saw a figure near the ridge between two beaches.',
    quote: 'At 3:45 in the morning on Shi Shi Beach N., myself and two other backpackers woke up to the sounds of my dog running after something.',
  },
  {
    id: 1106,
    image: ridge,
    place: 'Elk Mountain',
    title: 'Two figures on the ridge',
    deck: 'After a day alone in the Olympic Mountains, a hiker stopped near Obstruction Peak and spotted what looked like two other hikers on a distant trail.',
    quote: "I looked at them with my binoculars because I didn't see anyone for the whole day and I was curious.",
  },
]

export const featureFor = report => features.find(s => s.id === Number(report.id))
export const titleFor = report => featureFor(report)?.title ||
  report.title?.replace(/^(BFRO )?Report \d+:\s*/i, '') || `BFRO report #${report.id}`

export function byEdition(reports) {
  const chosen = features.map(story => reports.find(r => Number(r.id) === story.id)).filter(Boolean)
  return [...chosen, ...reports.filter(r => !featureFor(r))]
}

export function locationFor(report) {
  if (report.status === 'archived') return 'Archived report'
  const region = /^[A-Z]{2}$/.test(report.region) ? report.region : report.state || report.region_label
  return [report.county, region].filter(Boolean).join(', ') || 'Location unspecified'
}

export function dateFor(report) {
  const value = report.reported_date?.value
  if (!value) return report.date || 'Year unclear'
  const [year, month, day] = value.split('-')
  if (!month) return year
  const fullMonth = 'January February March April May June July August September October November December'.split(' ')[Number(month) - 1]
  return day ? `${fullMonth} ${Number(day)}, ${year}` : `${fullMonth} ${year}`
}

// Keep the introductory pages short. Omit first lines containing likely
// personal introductions or contact details. The full source is untouched.
export function openingExcerpt(report) {
  if (report.excerpt) return report.excerpt
  const text = report.observed?.trim().replace(/\s+/g, ' ')
  if (!text || /@|https?:|www\.|\d{3}[-. ]\d{4}|\b\d{5,}\b|\b(?:names?|named|contact me|live at|phone|email)\b/i.test(text.slice(0, 350))) return ''
  if (text.length <= 260) return text
  const firstSentence = text.slice(0,260).match(/^.{90,}?[.!?](?=\s)/)?.[0]
  if (firstSentence) return firstSentence
  const cut = text.lastIndexOf(' ',260)
  return cut > 0 ? text.slice(0,cut).replace(/[,;:]$/, '') + '…' : ''
}

function milesBetween(a, b) {
  const rad = Math.PI / 180
  const h = Math.sin((a.lat - b.lat) * rad / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin((a.lng - b.lng) * rad / 2) ** 2
  return 2 * 3958.8 * Math.asin(Math.min(1, Math.sqrt(h)))
}

// Distances are between approximate map points. A county match is never
// presented as a measured distance for reports with no coordinates.
export function nearbyAccounts(report, reports) {
  const others = reports.filter(r => Number(r.id) !== Number(report.id))
  if (!report.position) {
    if (!report.county) return []
    return others.filter(r => r.region === report.region && r.state === report.state && r.county === report.county)
      .slice(0, 3).map(item => ({item}))
  }
  return others.filter(r => r.position)
    .map(item => ({item, miles: milesBetween(report.position, item.position)}))
    .filter(r => r.miles <= 100)
    .sort((a, b) => a.miles - b.miles)
    .slice(0, 3)
}
