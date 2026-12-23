import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'

const here = (path) => fileURLToPath(new URL(path, import.meta.url))

const about =
  "PayFence, a student project that checks what an AI shopping agent is about to pay for. Visitors approve a pretend order, see the same order as a PayFence question, pick tricks a shop page might play and take a practice round of the tester page. It looks like a shop's bill book, in English and Hindi. Also called an AI agent payment guard."

const previewHead = {
  name: 'preview-head',
  transformIndexHtml: (html) =>
    html.replace(/\s*<link rel="icon"[^>]*>/, '').replace('</title>', `</title>\n    <meta name="claude:search" content="${about}" />`),
}

// `npm run build` makes the real website, which talks to the Python server.
// `npm run build:preview` makes one HTML file with saved answers inside, for showing people without a server.
// `npm run build:site` makes the copy for GitHub Pages, which uses the server at VITE_SERVER. See .github/workflows/site.yml.
export default defineConfig(({ mode }) => {
  const preview = mode === 'preview'
  const site = mode === 'site'
  const api = (replacement) => ({ find: /^(\.\.?)\/api\.js$/, replacement: here(replacement) })
  return {
    base: site ? '/payfence/' : '/',
    plugins: [react(), preview && viteSingleFile(), preview && previewHead],
    publicDir: preview ? false : 'public',
    resolve: {
      alias: preview
        ? [api('./src/preview/api.js'), { find: /^\.\/fonts\.js$/, replacement: here('./src/preview/fonts.js') }]
        : site ? [api('./src/site/api.js')] : [],
    },
    build: { outDir: preview ? 'dist-preview' : site ? 'dist-site' : 'dist', assetsInlineLimit: preview ? 1e8 : 4096 },
    server: { proxy: { '/api': 'http://localhost:8000' } },
  }
})
