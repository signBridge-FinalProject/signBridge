// Copies the MediaPipe WASM runtime from node_modules into public/wasm so the
// capture panel loads it from this app's own server (no CDN at run time), the
// same approach as the SB-57 benchmark.
import { cpSync, existsSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const root = new URL('../', import.meta.url)
const from = new URL('node_modules/@mediapipe/tasks-vision/wasm/', root)
const to = new URL('public/wasm/', root)

if (!existsSync(from)) {
  console.error('MediaPipe is not installed. Run "npm ci" in frontend/ first.')
  process.exit(1)
}
mkdirSync(fileURLToPath(to), { recursive: true })
cpSync(fileURLToPath(from), fileURLToPath(to), { recursive: true })
console.log('WASM runtime copied to public/wasm')
