import { existsSync, readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Keep locally restored source narratives out of a normal production bundle.
const catalogOnly = {
  name: 'publish-catalogs',
  apply: 'build',
  buildStart() {
    for (const fileName of ['bfro-reviewed/index.json', 'bobbie-short/index.json']) {
      const source = readFileSync(new URL('./public/' + fileName, import.meta.url))
      this.emitFile({ type: 'asset', fileName, source })
    }
  },
}

export default defineConfig(({ command, mode }) => {
  const publish = command === 'build' && mode !== 'private'
  const details = existsSync(new URL('./public/bfro-reviewed/reports/', import.meta.url))
  return {
    plugins: [react(), publish && catalogOnly],
    // Source refreshes can touch thousands of HTML pages in the local cache.
    server: { watch: { ignored: ['**/data/**', '**/docs/**', '**/tmp/**', '**/dist-private/**'] } },
    build: { copyPublicDir: !publish },
    define: { 'import.meta.env.BFRO_INDEX_ONLY': JSON.stringify(publish || !details) },
  }
})
