// Run after regenerating public/bfro-reviewed with node src/atlas/analysis/build-mentions.mjs.
import { readFileSync, writeFileSync } from 'node:fs'
import { findMentions, mentionFields } from './terms.js'

const base = new URL('../../../public/bfro-reviewed/', import.meta.url)
const json = path => JSON.parse(readFileSync(new URL(path, base), 'utf8'))
const { reports, metadata } = json('index.json')
const output = Object.fromEntries(Object.entries(mentionFields).map(([axis, field]) => [
  axis, Object.fromEntries(Object.keys(field.terms).map(label => [label, []])),
]))

for (const { id } of reports) {
  const fields = json(`reports/${id}.json`).source_fields
  for (const axis of Object.keys(output)) {
    for (const tag of findMentions(fields, axis)) output[axis][tag].push(id)
  }
}

// Store only matching IDs. The source narratives stay in their original files.
const lines = [`// Generated from BFRO ${metadata.source_snapshot} by build-mentions.mjs.`, 'export default {']
for (const [axis, groups] of Object.entries(output)) {
  lines.push(`  ${axis}: {`)
  for (const [name, ids] of Object.entries(groups)) {
    lines.push(`    ${name}: [${ids.join(',')}],`)
    console.log(axis, name, ids.length)
  }
  lines.push('  },')
}
lines.push('}', '')
writeFileSync(new URL('mentions.js', import.meta.url), lines.join('\n'))
