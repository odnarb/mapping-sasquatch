import assert from 'node:assert/strict'
import { test } from 'node:test'
import { exportMediaZip, makeAttachment, saveWithMedia } from './media.js'
import { prepareReport, storageKey } from './reports.js'

const report = () => prepareReport({ account: 'Test account', when: '', location: '', observations: [] })
const file = (name, text = '123456789') => new File([text], name, { type: 'audio/wav', lastModified: 1700000000000 })

test('metadata uses unique safe ids and never contains the bytes', () => {
  const original = file('Hillside – morning.wav')
  const a = makeAttachment(original)
  assert.match(a.id, /^[a-f0-9]{32}$/)
  assert.notEqual(a.id, makeAttachment(original).id)
  assert.deepEqual(a, {
    id: a.id, name: original.name, type: original.type, size: 9, lastModified: 1700000000000, caption: '',
  })
})

test('text-only reports need no media store, invalid media cannot publish a dangling reference', async () => {
  const data = new Map()
  const storage = { getItem: k => data.get(k) ?? null, setItem: (k,v) => data.set(k,v) }
  const original = report()
  await saveWithMedia(storage, null, original)
  const a = makeAttachment(file('missing.wav'))
  const next = { ...original, attachments: [a] }
  await assert.rejects(saveWithMedia(storage, original, next), /Original unavailable/)
  await assert.rejects(saveWithMedia(storage, original, next, new Map([[a.id, file('empty.wav', '')]])), /Original unavailable/)
  assert.deepEqual(JSON.parse(data.get(storageKey)), [original])
  await saveWithMedia(storage, original, null)
  assert.deepEqual(JSON.parse(data.get(storageKey)), [])
})

// Walk the central directory independently from the ZIP writer. These tests
// check offsets, lengths and a known CRC-32 vector without another dependency.
async function readBackup(blob) {
  assert.equal(blob.type, 'application/zip')
  const bytes = Buffer.from(await blob.arrayBuffer())
  const end = bytes.length - 22
  assert.equal(bytes.readUInt32LE(end), 0x06054b50)
  const count = bytes.readUInt16LE(end + 10)
  let cursor = bytes.readUInt32LE(end + 16)
  assert.equal(cursor + bytes.readUInt32LE(end + 12), end)
  const entries = new Map()
  for (let i = 0; i < count; i++) {
    assert.equal(bytes.readUInt32LE(cursor), 0x02014b50)
    const start = bytes.readUInt32LE(cursor + 42)
    assert.equal(bytes.readUInt32LE(start), 0x04034b50)
    const length = bytes.readUInt16LE(cursor + 28)
    const path = bytes.toString('utf8', cursor + 46, cursor + 46 + length)
    assert.equal(bytes.toString('utf8', start + 30, start + 30 + length), path)
    const data = start + 30 + length
    const size = bytes.readUInt32LE(cursor + 24)
    entries.set(path, { crc: bytes.readUInt32LE(cursor + 16), content: bytes.subarray(data, data + size) })
    cursor += 46 + length
  }
  assert.equal(cursor, end)
  return entries
}

test('a backup associates original bytes with the correct entry despite duplicate names or path characters', async () => {
  const items = [file('../../hillside.WAV'), file('../../hillside.WAV', 'new recording'), file('run.cmd', 'text')]
  const attachments = items.map(makeAttachment)
  attachments[0].caption = 'Écho'
  const files = new Map(attachments.map((a, i) => [a.id, items[i]]))
  const a = { ...report(), attachments: attachments.slice(0, 2) }
  const b = { ...report(), attachments: attachments.slice(2) }
  const entries = await readBackup(await exportMediaZip([a, b], files))
  assert.equal(entries.size, 4)
  const manifest = JSON.parse(entries.get('reports.json').content)
  assert.deepEqual(manifest.reports.map(row => row.id), [a.id, b.id])
  const exported = manifest.reports.flatMap(row => row.attachments)
  assert.equal(exported[0].caption, 'Écho')
  assert.equal(exported[0].name, '../../hillside.WAV')
  assert.equal(entries.get(exported[0].path).crc, 0xcbf43926)
  assert.match(exported[2].path, /\.bin$/)
  for (const [i, item] of exported.entries()) {
    assert.match(item.path, /^media\/[a-f0-9]{32}\.(wav|bin)$/)
    assert.equal(entries.get(item.path).content.toString(), await items[i].text())
  }
  assert.ok(!('path' in attachments[0]))
})

test('reject duplicate and unsafe ZIP paths, missing bytes and oversized archives', async () => {
  const file1 = file('test.mov')
  const a = makeAttachment(file1)
  const zip = (...attachments) => exportMediaZip([{ ...report(), attachments }], new Map([[a.id, file1]]))
  await assert.rejects(zip(a, a), /Duplicate/)
  await assert.rejects(zip({ ...a, id: '../path' }), /Invalid/)
  await assert.rejects(zip({ ...a, size: 13 }), /Original unavailable/)
  await assert.rejects(zip({ ...a, size: 2 ** 32 }), /limit/)
})
