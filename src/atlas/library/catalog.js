// Retain the source wording even when a year was extracted for research.
export const label = text => text.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
export const count = n => n.toLocaleString('en-US')
export const pageRef = ({ pages, part }) => 'Part ' + part + ' · ' +
  (pages.length === 1 ? 'p. ' + pages[0] : 'pp. ' + pages[0] + '–' + pages.at(-1))

function compareCatalog(index, source) {
  if (source.dataset_id !== 'bobbie-short-reviewed-accounts' ||
      source.built_at !== index.metadata.built_at || source.accounts?.length !== index.accounts.length ||
      source.accounts.some((a, i) => index.accounts[i].id !== a.id || !a.narrative)) {
    throw new Error('Catalog does not match this edition')
  }
  return new Map(source.accounts.map(a => [a.id, a]))
}

export async function readLocalBook(index, file) {
  // Both the file picker and local development server use the same reviewed JSON.
  const buffer = await file.arrayBuffer()
  const digest = await crypto.subtle.digest('SHA-256', buffer)
  const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
  if (hex !== index.metadata.catalog_sha256) throw new Error('Different catalog revision')
  return compareCatalog(index, JSON.parse(new TextDecoder().decode(buffer)))
}

function fold(text) {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
}

export function prepareCatalog(index, book) {
  return index.accounts.map(a => ({
    ...a, terms: fold([a.id, a.title, a.date.text, a.place, ...a.regions, label(a.type),
      pageRef(a), book?.get(a.id)?.narrative].filter(Boolean).join(' ')),
  }))
}

export function searchCatalog(rows, { query = '', part, type, facet }) {
  const terms = fold(query.trim()).split(/\s+/)
  return rows.filter(row =>
    (!part || row.part === Number(part)) &&
    (!type || row.type === type) &&
    (facet !== 'linked' || row.retellings.length) &&
    (facet !== 'year' || row.date.year != null) &&
    (facet !== 'place' || row.place) &&
    terms.every(word => row.terms.includes(word)))
}
