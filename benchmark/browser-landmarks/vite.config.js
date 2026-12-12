import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'

// The installed MediaPipe version is recorded in every benchmark result.
const mediapipe = JSON.parse(
  readFileSync(new URL('./node_modules/@mediapipe/tasks-vision/package.json', import.meta.url), 'utf8'),
)

export default defineConfig({
  define: {
    __MEDIAPIPE_VERSION__: JSON.stringify(mediapipe.version),
  },
})
