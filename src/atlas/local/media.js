import { exportReports, writeReport } from './reports.js'

const database = 'mapping-sasquatch.local-media.v1'
const originals = 'originals'

export function makeAttachment(file) {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
  return { id, name: file.name, type: file.type, size: file.size, lastModified: file.lastModified, caption: '' }
}

// Resolve only after the whole transaction commits, including browser quota checks.
async function transaction(mode, work) {
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open(database, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(originals)
    request.onerror = () => reject(request.error)
    request.onblocked = () => {
      request.onsuccess = () => request.result.close()
      reject(Error('Close other tabs using the report library and try again.'))
    }
    request.onsuccess = () => resolve(request.result)
  })
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(originals, mode)
      tx.onabort = () => reject(tx.error || Error('File storage was interrupted.'))
      try {
        const read = work(tx.objectStore(originals))
        tx.oncomplete = () => resolve(read?.result)
      } catch (error) {
        tx.abort()
        reject(error)
      }
    })
  } finally {
    db.close()
  }
}

export async function getMedia(id) {
  return (await transaction('readonly', store => store.get(id))) ?? null
}

async function removeFiles(ids) {
  if (!ids.length) return
  await transaction('readwrite', store => {
    for (const id of ids) store.delete(id)
  })
}

function checkFile(attachment, file) {
  if (!(file instanceof Blob) || attachment.size !== file.size) {
    throw Error(`Original unavailable for “${attachment.name}”. Reattach the file or download the report as JSON.`)
  }
  return file
}

// localStorage holds the report metadata. IndexedDB holds only the originals.
// Stage new IDs first, roll them back if the report write fails, and never
// remove previously saved originals until the replacement record is durable.
export async function saveWithMedia(storage, previous, replacement, files = new Map()) {
  const before = new Set((previous?.attachments ?? []).map(a => a.id))
  const after = new Set()
  const additions = new Map()
  for (const item of replacement?.attachments ?? []) {
    if (!/^[a-f0-9]{32}$/.test(item.id) || after.has(item.id)) throw Error('Invalid or duplicate attachment.')
    after.add(item.id)
    if (!before.has(item.id)) additions.set(item.id, checkFile(item, files.get(item.id)))
  }
  async function commit() {
    if (additions.size) {
      await transaction('readwrite', store => {
        for (const [id, file] of additions) store.add(file, id)
      })
    }
    try {
      writeReport(storage, previous, replacement)
    } catch (error) {
      try {
        await removeFiles([...additions.keys()])
      } catch {
        error.cleanupFailed = true
      }
      throw error
    }
    try {
      await removeFiles([...before].filter(id => !after.has(id)))
      return { cleanupFailed: false }
    } catch {
      // The report write succeeded. Retrying it would duplicate the report.
      return { cleanupFailed: true }
    }
  }
  // Serialize edits across tabs on browsers with Web Locks. writeReport checks
  // the original revision at commit time even when locks are unavailable.
  return globalThis.navigator?.locks ? navigator.locks.request(database, commit) : commit()
}

// A ZIP with stored entries leaves the original bytes intact. Read small slices
// for CRC-32, then pass Blob references straight through to the download.
const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let i = 0; i < 8; i++) n = (n >>> 1) ^ (n & 1 ? 0xedb88320 : 0)
  return n
})

async function crc32(file) {
  let crc = -1
  const chunk = 1024 * 1024
  for (let i = 0; i < file.size; i += chunk) {
    const bytes = new Uint8Array(await file.slice(i, i + chunk).arrayBuffer())
    for (let j = 0; j < bytes.length; j++) crc = (crc >>> 8) ^ crcTable[(crc ^ bytes[j]) & 255]
  }
  return ~crc
}

// Paths never use arbitrary filenames. Preserve the source name and MIME type
// in reports.json and keep unsupported or executable file types as .bin.
function mediaPath({ id, name }) {
  if (!/^[a-f0-9]{32}$/.test(id)) throw Error('Invalid attachment ID.')
  const extension = /\.(?:jpe?g|png|gif|webp|tiff?|heic|heif|avif|wav|mp3|aac|m4a|flac|ogg|opus|mp4|mov|m4v|webm|mkv|avi|pdf|txt)$/i.exec(name)
  return 'media/' + id + (extension?.[0].toLowerCase() || '.bin')
}

export async function exportMediaZip(reports, files = new Map()) {
  const attachments = new Map()
  const manifest = reports.map(report => ({
    ...report,
    attachments: (report.attachments ?? []).map(item => {
      const path = mediaPath(item)
      if (attachments.has(path)) throw Error('Duplicate media in backup.')
      attachments.set(path, item)
      return { ...item, path }
    }),
  }))
  const json = new Blob([exportReports(manifest)])
  const entries = [['reports.json', { size: json.size, lastModified: Date.now() }], ...attachments]
  // Classic ZIP headers use 32-bit offsets and 16-bit entry counts.
  const total = entries.reduce((sum, [path, item]) => sum + 30 + 46 + 2 * path.length + item.size, 22)
  if (entries.length >= 65535 || total >= 0xffffffff) {
    throw Error('This backup exceeds the 4 GB ZIP limit. Download individual reports or files instead.')
  }

  const chunks = [], directory = []
  let offset = 0, length = 0
  for (const [path, item] of entries) {
    const file = path === 'reports.json' ? json : checkFile(item, files.get(item.id) ?? await getMedia(item.id))
    const name = new TextEncoder().encode(path)
    const date = new Date(item.lastModified)
    const year = Math.max(1980, Math.min(2107, date.getFullYear()))
    const local = new DataView(new ArrayBuffer(30))
    local.setUint32(0, 0x04034b50, true)
    local.setUint16(4, 20, true)
    local.setUint16(10, (date.getHours() << 11) | (date.getMinutes() << 5) | (date.getSeconds() >> 1), true)
    local.setUint16(12, ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate(), true)
    local.setUint32(14, await crc32(file), true)
    local.setUint32(18, file.size, true)
    local.setUint32(22, file.size, true)
    local.setUint16(26, name.length, true)
    chunks.push(local.buffer, name, file)

    const central = new DataView(new ArrayBuffer(46))
    central.setUint32(0, 0x02014b50, true)
    central.setUint16(4, 20, true)
    new Uint8Array(central.buffer, 6, 26).set(new Uint8Array(local.buffer, 4))
    central.setUint32(42, offset, true)
    directory.push(central.buffer, name)
    length += central.byteLength + name.length
    offset += local.byteLength + name.length + file.size
  }
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true)
  end.setUint16(8, entries.length, true)
  end.setUint16(10, entries.length, true)
  end.setUint32(12, length, true)
  end.setUint32(16, offset, true)
  return new Blob([...chunks, ...directory, end.buffer], { type: 'application/zip' })
}
