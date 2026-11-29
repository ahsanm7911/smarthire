import { useCallback, useEffect, useRef, useState } from 'react'

// Real-time face tracking in the browser with MediaPipe Face Landmarker (Module 5).
// Per frame (target ≤30 fps, ≥15 fps on a normal laptop): face present, head pose, iris position → eye contact,
// blinks, facial tension, head motion. Every WINDOW_MS the aggregated numbers + a few small face crops are handed
// to `onWindow` (the page posts them to the server, which classifies the crops into 7 emotions with DeepFace).
// Video never leaves the browser except those 96×96 crops, and nothing is stored as an image.

const WINDOW_MS = 2000
const CROPS_PER_WINDOW = 4
const CROP_SIZE = 96
const MIN_FRAME_GAP_MS = 30 // cap at ~33 fps to leave CPU for the rest of the page
const BASELINE_KEY = 'smarthire.gazeBaseline'
// Eye contact = head and eyes within these limits of the calibrated "looking at the camera" pose.
const LIMITS = { yaw: 15, pitch: 15, gx: 0.14, gy: 0.2 }
const DEFAULT_BASELINE = { yaw: 0, pitch: 0, gx: 0, gy: 0 }

export const cameraSupported = typeof window !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

let landmarkerPromise = null
async function getLandmarker() {
  if (!landmarkerPromise) {
    landmarkerPromise = (async () => {
      const { FaceLandmarker, FilesetResolver } = await import('@mediapipe/tasks-vision')
      const fileset = await FilesetResolver.forVisionTasks('/vision/wasm')
      const options = (delegate) => ({
        baseOptions: { modelAssetPath: '/vision/face_landmarker.task', delegate },
        runningMode: 'VIDEO',
        numFaces: 1,
        outputFaceBlendshapes: true,
        outputFacialTransformationMatrixes: true,
      })
      try {
        return await FaceLandmarker.createFromOptions(fileset, options('GPU'))
      } catch {
        return await FaceLandmarker.createFromOptions(fileset, options('CPU'))
      }
    })().catch((e) => {
      landmarkerPromise = null
      throw e
    })
  }
  return landmarkerPromise
}

function cameraError(e) {
  switch (e?.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return 'Camera access is blocked. Allow it from the icon in the address bar, or turn facial analysis off.'
    case 'NotFoundError':
    case 'OverconstrainedError':
      return 'No camera was found.'
    case 'NotReadableError':
      return 'Your camera is being used by another app. Close it and try again.'
    default:
      return 'Facial analysis could not start. The interview works without it.'
  }
}

export function loadBaseline() {
  try {
    return { ...DEFAULT_BASELINE, ...JSON.parse(localStorage.getItem(BASELINE_KEY) || 'null') }
  } catch {
    return { ...DEFAULT_BASELINE }
  }
}
export const isCalibrated = () => !!localStorage.getItem(BASELINE_KEY)

// ----------------------------------------------------------------------------- per-frame features

const blend = (cats, name) => cats.find((c) => c.categoryName === name)?.score ?? 0

function headPose(matrix) {
  // 4×4 column-major transform; m(r, c) = data[c * 4 + r]
  const d = matrix.data
  const m = (r, c) => d[c * 4 + r]
  const deg = 180 / Math.PI
  return {
    pitch: Math.atan2(m(2, 1), m(2, 2)) * deg,
    yaw: Math.atan2(-m(2, 0), Math.hypot(m(2, 1), m(2, 2))) * deg,
    roll: Math.atan2(m(1, 0), m(0, 0)) * deg,
  }
}

function irisOffset(lm) {
  // Iris centre relative to the eye corners / lids, averaged over both eyes; 0 = centred.
  const eye = (iris, a, b, top, bottom) => ({
    x: (lm[iris].x - lm[a].x) / (lm[b].x - lm[a].x || 1e-6) - 0.5,
    y: (lm[iris].y - lm[top].y) / (lm[bottom].y - lm[top].y || 1e-6) - 0.5,
  })
  const l = eye(468, 33, 133, 159, 145)
  const r = eye(473, 362, 263, 386, 374)
  return { gx: (l.x + r.x) / 2, gy: (l.y + r.y) / 2 }
}

function faceBox(lm, w, h) {
  let x0 = 1, y0 = 1, x1 = 0, y1 = 0
  for (const p of lm) {
    if (p.x < x0) x0 = p.x
    if (p.x > x1) x1 = p.x
    if (p.y < y0) y0 = p.y
    if (p.y > y1) y1 = p.y
  }
  const size = Math.max((x1 - x0) * w, (y1 - y0) * h) * 1.15
  const cx = ((x0 + x1) / 2) * w
  const cy = ((y0 + y1) / 2) * h
  return { x: cx - size / 2, y: cy - size / 2, size }
}

function emptyWindow(now) {
  return { start: now, frames: 0, face: 0, eye: 0, blinks: 0, motionSum: 0, tensionSum: 0, crops: [], nextCrop: now }
}

/**
 * @param {{ enabled: boolean, onWindow?: (w) => Promise|void, nudges?: boolean }} opts
 */
export function useFaceTracker({ enabled, onWindow, nudges = false }) {
  const [state, setState] = useState('off') // off | starting | running | error
  const [error, setError] = useState(null)
  const [stream, setStream] = useState(null)
  const [live, setLive] = useState({ face: false, eye: false, fps: 0 })
  const [nudge, setNudge] = useState(null) // 'eye' | 'face' | null
  const [calibrating, setCalibrating] = useState(false)
  const [calibrated, setCalibrated] = useState(isCalibrated)

  const onWindowRef = useRef(onWindow)
  useEffect(() => {
    onWindowRef.current = onWindow
  })
  const r = useRef({})

  const emit = useCallback(() => {
    const cur = r.current
    const w = cur.win
    const now = performance.now()
    if (!w) return Promise.resolve()
    cur.win = emptyWindow(now)
    const duration = (now - w.start) / 1000
    if (!w.frames || duration < 0.3) return Promise.resolve()
    const payload = {
      duration_s: Math.min(10, Math.round(duration * 100) / 100),
      frames: w.frames,
      face_frames: w.face,
      eye_contact_frames: w.eye,
      blinks: w.blinks,
      head_motion: w.face ? Math.min(1000, Math.round((w.motionSum / w.face) * 10) / 10) : null,
      tension: w.face ? Math.min(1, Math.round((w.tensionSum / w.face) * 1000) / 1000) : null,
      crops: w.crops,
    }
    return Promise.resolve(onWindowRef.current?.(payload)).catch(() => {})
  }, [])

  // Starts/stops the camera and the detection loop with `enabled`.
  useEffect(() => {
    if (!enabled || !cameraSupported) return undefined
    let cancelled = false
    const cur = (r.current = { baseline: loadBaseline(), history: [], lastNudge: 0, blinkOpen: true })
    setState('starting')
    setError(null)

    ;(async () => {
      let media
      try {
        media = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
          audio: false,
        })
      } catch (e) {
        if (!cancelled) {
          setError(cameraError(e))
          setState('error')
        }
        return
      }
      if (cancelled) return media.getTracks().forEach((t) => t.stop())
      cur.stream = media
      setStream(media)

      let landmarker
      try {
        landmarker = await getLandmarker()
      } catch {
        if (!cancelled) {
          setError('The face tracking model could not be loaded. The interview works without it.')
          setState('error')
        }
        return
      }
      if (cancelled) return

      const video = document.createElement('video')
      video.muted = true
      video.playsInline = true
      video.srcObject = media
      await video.play().catch(() => {})
      cur.video = video
      cur.canvas = Object.assign(document.createElement('canvas'), { width: CROP_SIZE, height: CROP_SIZE })
      cur.win = emptyWindow(performance.now())
      cur.lastT = 0
      setState('running')

      const tick = () => {
        if (cancelled) return
        cur.raf = requestAnimationFrame(tick)
        const now = performance.now()
        if (video.readyState < 2 || now - cur.lastT < MIN_FRAME_GAP_MS) return
        const dt = cur.lastT ? (now - cur.lastT) / 1000 : 0
        cur.lastT = now
        let res
        try {
          res = landmarker.detectForVideo(video, now)
        } catch {
          return
        }
        const w = cur.win
        w.frames++
        const lm = res.faceLandmarks?.[0]
        let eye = false
        if (lm) {
          w.face++
          const cats = res.faceBlendshapes?.[0]?.categories ?? []
          const pose = res.facialTransformationMatrixes?.[0] ? headPose(res.facialTransformationMatrixes[0]) : null
          const g = irisOffset(lm)
          const b = cur.baseline
          if (pose) {
            eye =
              Math.abs(pose.yaw - b.yaw) < LIMITS.yaw &&
              Math.abs(pose.pitch - b.pitch) < LIMITS.pitch &&
              Math.abs(g.gx - b.gx) < LIMITS.gx &&
              Math.abs(g.gy - b.gy) < LIMITS.gy
            // Head motion from a smoothed pose, so landmark jitter doesn't count as movement.
            const sm = cur.smooth
            cur.smooth = sm
              ? { yaw: sm.yaw * 0.6 + pose.yaw * 0.4, pitch: sm.pitch * 0.6 + pose.pitch * 0.4, roll: sm.roll * 0.6 + pose.roll * 0.4 }
              : pose
            if (sm && dt > 0 && dt < 0.5) {
              const delta = Math.abs(cur.smooth.yaw - sm.yaw) + Math.abs(cur.smooth.pitch - sm.pitch) + Math.abs(cur.smooth.roll - sm.roll)
              w.motionSum += delta / dt
            }
            if (cur.calib) cur.calib.push({ ...pose, ...g })
          }
          if (eye) w.eye++
          // Blink with hysteresis on the blendshape scores.
          const blink = (blend(cats, 'eyeBlinkLeft') + blend(cats, 'eyeBlinkRight')) / 2
          if (cur.blinkOpen && blink > 0.5) {
            w.blinks++
            cur.blinkOpen = false
          } else if (!cur.blinkOpen && blink < 0.3) cur.blinkOpen = true
          const brow = (blend(cats, 'browDownLeft') + blend(cats, 'browDownRight')) / 2
          const press = (blend(cats, 'mouthPressLeft') + blend(cats, 'mouthPressRight')) / 2
          w.tensionSum += Math.min(1, (brow + press) / 2 * 1.5)
          // A few evenly spaced face crops per window for the server's emotion model.
          if (now >= w.nextCrop && w.crops.length < CROPS_PER_WINDOW) {
            w.nextCrop = now + WINDOW_MS / CROPS_PER_WINDOW
            const box = faceBox(lm, video.videoWidth, video.videoHeight)
            const ctx = cur.canvas.getContext('2d')
            ctx.drawImage(video, box.x, box.y, box.size, box.size, 0, 0, CROP_SIZE, CROP_SIZE)
            w.crops.push(cur.canvas.toDataURL('image/jpeg', 0.8).split(',')[1])
          }
        }
        cur.history.push({ t: now, face: !!lm, eye })
        while (cur.history.length && cur.history[0].t < now - 10_000) cur.history.shift()
        cur.lastLive = cur.lastLive || 0
        if (now - cur.lastLive > 500) {
          cur.lastLive = now
          const recent = cur.history.filter((h) => h.t > now - 1000)
          setLive({ face: !!lm, eye, fps: recent.length })
        }
        if (now - w.start >= WINDOW_MS) emit()
      }
      cur.raf = requestAnimationFrame(tick)

      // Gentle nudges, checked once a second.
      cur.nudgeTimer = setInterval(() => {
        const h = cur.history
        const now = performance.now()
        if (!h.length || now - h[0].t < 9000 || now - cur.lastNudge < 20_000) return
        const last5 = h.filter((x) => x.t > now - 5000)
        const face = h.filter((x) => x.face)
        let n = null
        if (last5.length && !last5.some((x) => x.face)) n = 'face'
        else if (face.length > h.length / 2 && face.filter((x) => x.eye).length / face.length < 0.4) n = 'eye'
        if (n && cur.nudgesOn) {
          cur.lastNudge = now
          setNudge(n)
          clearTimeout(cur.nudgeClear)
          cur.nudgeClear = setTimeout(() => setNudge(null), 6000)
        }
      }, 1000)
    })()

    return () => {
      cancelled = true
      cancelAnimationFrame(cur.raf)
      clearInterval(cur.nudgeTimer)
      clearTimeout(cur.nudgeClear)
      cur.stream?.getTracks().forEach((t) => t.stop())
      if (cur.video) cur.video.srcObject = null
      setStream(null)
      setState('off')
      setNudge(null)
    }
  }, [enabled, emit])

  useEffect(() => {
    r.current.nudgesOn = nudges
  })

  /** Send the partial window now (before an answer is submitted). Resolves once it was posted. */
  const flush = useCallback(() => (r.current.win ? emit() : Promise.resolve()), [emit])

  /** Discard the current partial window (e.g. when the question changes without an answer). */
  const discard = useCallback(() => {
    if (r.current.win) r.current.win = emptyWindow(performance.now())
  }, [])

  /** 3 s "look at the camera" calibration of the eye-contact baseline. */
  const calibrate = useCallback(() => {
    const cur = r.current
    if (!cur.video) return
    cur.calib = []
    setCalibrating(true)
    setTimeout(() => {
      const c = cur.calib || []
      cur.calib = null
      setCalibrating(false)
      if (c.length < 10) return
      const avg = (k) => c.reduce((s, x) => s + x[k], 0) / c.length
      const base = { yaw: avg('yaw'), pitch: avg('pitch'), gx: avg('gx'), gy: avg('gy') }
      cur.baseline = base
      localStorage.setItem(BASELINE_KEY, JSON.stringify(base))
      setCalibrated(true)
    }, 3000)
  }, [])

  return { state, error, stream, live, nudge, calibrate, calibrating, calibrated, flush, discard }
}
