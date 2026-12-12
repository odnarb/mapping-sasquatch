// Only literal, whole-word mentions in the indicated BFRO field count.
// A match can describe the surroundings or a different time in the same account.
export const mentionFields = {
  Time: {
    source: 'time_and_conditions',
    terms: {
      Dawn: ['dawn', 'daybreak', 'sunrise', 'first light'],
      Morning: ['morning', 'mornings'],
      Noon: ['noon', 'midday', 'mid-day'],
      Afternoon: ['afternoon', 'afternoons'],
      Evening: ['evening', 'evenings', 'dusk', 'sunset', 'sundown'],
      Night: ['night', 'nights', 'nighttime', 'midnight', 'overnight'],
    },
  },
  Environment: {
    source: 'environment',
    terms: {
      Woods: ['forest', 'forests', 'forested', 'woods', 'woodland', 'woodlands', 'wooded', 'timber', 'trees'],
      Water: ['creek', 'river', 'lake', 'pond', 'stream', 'swamp', 'marsh', 'ocean', 'bay', 'wetland', 'water'],
      Hills: ['hill', 'hillside', 'hilly', 'mountain', 'mountainous', 'ridge', 'slope'],
      Fields: ['field', 'pasture', 'meadow', 'farmland', 'grassland', 'prairie'],
      Roads: ['road', 'highway', 'street', 'freeway', 'interstate'],
    },
  },
}

const patterns = Object.fromEntries(Object.entries(mentionFields).map(([axis, field]) => [
  axis, Object.entries(field.terms).map(([label, words]) => {
    const alternatives = words.join('|')
    const plural = axis === 'Environment' && label !== 'Woods' ? 's?' : ''
    return [label, new RegExp('\\b(?:' + alternatives + ')' + plural + '\\b', 'i')]
  }),
]))

export function findMentions(fields, axis) {
  // Some older pages append a biography to the last field without a heading for the follow-up.
  const text = (fields?.[mentionFields[axis].source] || '').split('About BFRO Investigator', 1)[0]
  return patterns[axis].filter(([, test]) => test.test(text)).map(([label]) => label)
}
