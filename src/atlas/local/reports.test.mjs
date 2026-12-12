import { test } from 'node:test'
import assert from 'node:assert/strict'
import { parseReports, writeReport, prepareReport, exportReports, ReportChanged, storageKey } from './reports.js'
import { answersFor, entryFor, toggleChoice } from './questions.js'

const draft = { location: '  Foothills ', when: 'Early fall, near dawn', observations: ['Sound', 'Tracks'],
  account: 'Heard three knocks.\nNo other sounds.' }

function browser() {
  const data = new Map([['mapping-sasquatch.saved.v1', '[60]']])
  const storage = { getItem: k => data.get(k) ?? null, setItem: (k,v) => data.set(k,v) }
  return { data, storage, read: () => parseReports(storage.getItem(storageKey) ?? '[]') }
}

test('local encounters persist separately from saved archive bookmarks and export only the local dataset', () => {
  const { data, storage, read } = browser()
  const first = prepareReport(draft)
  writeReport(storage, null, first)
  const second = prepareReport({ account: '<b>In the trees.</b>', location: '', when: '', observations: [] })
  writeReport(storage, null, second)
  assert.notEqual(first.id, second.id)
  assert.equal(data.size, 2)
  assert.equal(storage.getItem('mapping-sasquatch.saved.v1'), '[60]')
  assert.deepEqual(read(), [second, first])
  assert.equal(read()[1].location, 'Foothills')
  assert.equal(read()[1].when, draft.when)
  assert.equal(read()[1].account, draft.account)
  const exported = JSON.parse(exportReports(read()))
  assert.equal(exported.dataset, 'mapping-sasquatch.local-reports')
  assert.equal(exported.version, 1)
  assert.deepEqual(exported.reports, [second, first])
})

test('edits keep identity and creation time, stale tabs cannot overwrite newer versions', () => {
  const { storage, read } = browser()
  const first = prepareReport(draft)
  writeReport(storage, null, first)
  const second = prepareReport(draft)
  writeReport(storage, null, second)
  const edit = prepareReport({ ...draft, when: 'Autumn 2017' }, first)
  writeReport(storage, first, edit)
  assert.equal(edit.id, first.id)
  assert.equal(edit.createdAt, first.createdAt)
  assert.throws(() => writeReport(storage, first, null), ReportChanged)
  assert.deepEqual(read(), [edit, second])
  writeReport(storage, edit, null)
  assert.throws(() => writeReport(storage, edit, edit), ReportChanged)
  assert.deepEqual(read(), [second])
})

test('reject blank accounts, leave damaged data untouched and propagate quota errors', () => {
  assert.throws(() => prepareReport({ ...draft, account: '\n  ' }))
  const { storage } = browser()
  const valid = prepareReport(draft)
  for (const raw of ['{}', 'not json', 'null', '[null]', '[{"id":"partial"}]', JSON.stringify([valid, valid])]) {
    storage.setItem(storageKey, raw)
    assert.throws(() => writeReport(storage, null, valid))
    assert.equal(storage.getItem(storageKey), raw)
  }
  storage.setItem(storageKey, '[]')
  storage.setItem = () => { throw Error('Storage full') }
  assert.throws(() => writeReport(storage, null, valid), /Storage full/)
  assert.equal(storage.getItem(storageKey), '[]')
})

const legacy = {
  id: '97cb2ab0b61c8521e9389fb0487b48c2',
  createdAt: '2026-09-10T00:00:00.000Z', updatedAt: '2026-09-11T00:00:00.000Z',
  location: 'Foothills', when: 'Late summer', observations: ['Sight', 'Sound', 'Tracks', 'Odor', 'Other'],
  account: 'I heard three knocks.\nI could not place them.',
}

const attachment = {
  id: '7f40539efdf94364a6df32ed00531087', name: 'Recording 1.wav', type: 'audio/wav',
  size: 4826047, lastModified: 1700000000000, caption: 'First knock at 0:09',
  source: 'Another witness', timing: 'During',
}

const detailed = {
  ...draft, perspective: 'Told to me', reference: 'Field notebook, p. 3',
  lighting: 'Dusk', surroundings: ['Woods', 'Trail'], conditions: 'Cloudy',
  witnesses: 'Two', witnessNotes: 'They heard different sounds.', aftermath: 'No recurrence.',
  distance: 'Unknown', duration: 'A minute', activity: 'Hiking', alternatives: 'Possibly a tree moving',
  observations: ['Sound', 'Feelings', 'Lights'], attachments: [attachment],
  details: {
    Sound: { tags: ['Infrasound feeling', 'Knocks'], timing: ['During'], perception: 'Heard and felt it',
      sensation: 'Brief pressure', notes: 'Three knocks.' },
    Feelings: { tags: ['Feeling watched', 'Scared', 'Terror', 'Dread', 'Mind-speak'], timing: ['During', 'After'],
      sequence: 'After it', message: 'I thought “leave”.', notes: 'I was unsure what I experienced.' },
    Lights: { tags: ['Orbs', 'UFO / UAP'], timing: ['Before'], notes: 'One light on the horizon.' },
  },
}

test('v1 entries remain readable and unchanged until explicitly edited', () => {
  const { storage, read } = browser()
  assert.equal(storageKey, 'mapping-sasquatch.local-reports.v1')
  storage.setItem(storageKey, JSON.stringify([legacy]))
  const entry = entryFor(read()[0])
  assert.deepEqual(entry.attachments, [])
  assert.deepEqual(answersFor(entry, 'Sound'), { tags: [], timing: [], notes: '' })
  const modern = prepareReport(detailed)
  writeReport(storage, null, modern)
  assert.deepEqual(read(), [modern, legacy])
  const backup = JSON.parse(exportReports(read()))
  assert.equal(backup.version, 1) // The envelope can contain both generations.
  assert.ok(Number.isFinite(Date.parse(backup.exportedAt)))
  assert.deepEqual(backup.reports, [modern, legacy])
  const edited = prepareReport({ ...entry, duration: 'Ten seconds' }, legacy)
  writeReport(storage, legacy, edited)
  const [upgraded] = read()
  assert.equal(upgraded.schemaVersion, 2)
  for (const field of ['id', 'createdAt', 'location', 'when', 'account']) assert.equal(upgraded[field], legacy[field])
  assert.deepEqual(new Set(upgraded.observations), new Set(legacy.observations))
  assert.equal(upgraded.duration, 'Ten seconds')
  assert.deepEqual(upgraded.details.Sound, { tags: [], timing: [], notes: '' })
  assert.throws(() => writeReport(storage, legacy, null), ReportChanged)
})

test('editing and exporting preserve detailed descriptions, setting, witness context and file metadata', () => {
  const { storage, read } = browser()
  const original = prepareReport(detailed)
  writeReport(storage, null, original)
  const [saved] = read()
  const edit = prepareReport({ ...entryFor(saved), when: 'Around 7 pm' }, saved)
  writeReport(storage, saved, edit)
  const [record] = JSON.parse(exportReports(read())).reports
  assert.equal(record.schemaVersion, 2)
  assert.equal(record.id, original.id)
  assert.equal(record.createdAt, original.createdAt)
  assert.equal(record.when, 'Around 7 pm')
  for (const field of Object.keys(detailed).filter(field => !['when', 'location'].includes(field))) {
    assert.deepEqual(record[field], detailed[field], field)
  }
  assert.equal(record.location, 'Foothills')
  assert.deepEqual(record.attachments, [attachment])
})

test('observations remain independent and category removal drops only the removed answers', () => {
  const record = prepareReport({ ...detailed, observations: ['Sound'] })
  assert.deepEqual(record.observations, ['Sound'])
  assert.deepEqual(record.details, { Sound: detailed.details.Sound })
  const feeling = prepareReport({ ...draft, observations: ['Feelings'] })
  assert.deepEqual(feeling.details, { Feelings: { tags: [], timing: [], notes: '' } })
  assert.deepEqual(toggleChoice(['During', 'After'], 'Unsure'), ['Unsure'])
  assert.deepEqual(toggleChoice(['Unsure'], 'Before'), ['Before'])
})

test('an invalid edit cannot overwrite a readable personal library', () => {
  const { storage, read } = browser()
  const valid = prepareReport(detailed)
  writeReport(storage, null, valid)
  const sound = patch => ({ details: { ...valid.details, Sound: { ...valid.details.Sound, ...patch } } })
  const file = patch => ({ attachments: [{ ...attachment, ...patch }] })
  for (const invalid of [
    { schemaVersion: 3 }, { perspective: 'Unexpected' }, { lighting: 'Unexpected' },
    { surroundings: ['Trail', 'Trail'] }, { observations: ['Sound', 'Sound'] }, { observations: ['Other'] },
    { details: null }, { details: {} }, { details: undefined }, { attachments: undefined },
    sound({ tags: ['Orbs'] }), sound({ timing: ['During', 'Unsure'] }), sound({ message: {} }),
    sound({ perception: 'Invented' }), sound({ sequence: ['After it'] }),
    file({ size: -1 }), file({ id: [attachment.id] }), file({ caption: [] }), file({ source: 'Invented' }),
    file({ timing: 'Now' }), { attachments: [attachment, attachment] },
  ]) {
    assert.throws(() => writeReport(storage, valid, { ...valid, ...invalid }), /Invalid local reports/)
    assert.deepEqual(read(), [valid])
  }
  assert.throws(() => writeReport(storage, null, prepareReport(detailed)), /Invalid local reports/)
  assert.deepEqual(read(), [valid]) // Two records must never share one removable original.
})
