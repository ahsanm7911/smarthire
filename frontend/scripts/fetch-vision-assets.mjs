// Self-hosts the MediaPipe Face Landmarker runtime so the app never depends on a CDN at interview time:
// copies the wasm files from node_modules and downloads the model once into public/vision/ (gitignored).
import { copyFileSync, existsSync, mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const out = join(root, 'public', 'vision')
const wasmSrc = join(root, 'node_modules', '@mediapipe', 'tasks-vision', 'wasm')
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'

mkdirSync(join(out, 'wasm'), { recursive: true })
for (const f of readdirSync(wasmSrc)) copyFileSync(join(wasmSrc, f), join(out, 'wasm', f))

const model = join(out, 'face_landmarker.task')
if (!existsSync(model)) {
  console.log('Downloading MediaPipe face landmarker model…')
  const res = await fetch(MODEL_URL)
  if (!res.ok) {
    console.warn(`Could not download the face model (HTTP ${res.status}); facial analysis will be unavailable.`)
  } else {
    writeFileSync(model, Buffer.from(await res.arrayBuffer()))
    console.log('Saved', model)
  }
}
