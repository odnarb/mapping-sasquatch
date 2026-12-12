import panorama from './art/olympic.png'
import ridge from './art/ridge.png'
import beach from './art/beach.png'
import forest from './art/hoh.png'

// These are decorative series covers. Only the three featured essays
// pair an illustration directly with the location described by a report.
const pacific = new Set(['OR', 'CA', 'AK', 'HI', 'CA-BC'])
const uplands = new Set([
  'AZ', 'CO', 'ID', 'MT', 'NM', 'NV', 'UT', 'WY', 'CA-AB', 'CA-YT',
  'ND', 'SD', 'NE', 'KS', 'OK', 'TX', 'CA-SK',
])

export function artwork(regionCode) {
  if (!regionCode || ['WA', 'ARCHIVE', 'OTHER'].includes(regionCode)) return panorama
  if (pacific.has(regionCode)) return beach
  if (uplands.has(regionCode)) return ridge
  return forest
}
