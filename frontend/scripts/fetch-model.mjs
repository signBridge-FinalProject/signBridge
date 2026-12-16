// Downloads the MediaPipe Holistic Landmarker bundle (float16) into public/models.
// The file is not committed. Same source as the SB-57 benchmark (benchmark/browser-landmarks),
// so the SB-85 capture panel uses the identical model.
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const URL_SOURCE =
  'https://huggingface.co/litert-community/MediaPipe-HolisticLandmarker/resolve/main/holistic_landmarker.task'
const dir = new URL('../public/models/', import.meta.url)
const file = new URL('holistic_landmarker.task', dir)

if (existsSync(file) && !process.argv.includes('--force')) {
  console.log('Model already present: public/models/holistic_landmarker.task (use --force to download again)')
  process.exit(0)
}

console.log('Downloading holistic_landmarker.task ...')
const response = await fetch(URL_SOURCE)
if (!response.ok) {
  console.error(`Download failed: HTTP ${response.status}. Download the file manually from the model card and place it in public/models/.`)
  process.exit(1)
}
const bytes = Buffer.from(await response.arrayBuffer())
mkdirSync(fileURLToPath(dir), { recursive: true })
writeFileSync(file, bytes)
console.log(`Saved ${bytes.length} bytes, sha256 ${createHash('sha256').update(bytes).digest('hex')}`)
