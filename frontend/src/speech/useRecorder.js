import { useCallback, useEffect, useRef, useState } from 'react'

// Microphone recording with MediaRecorder: timer, live input level, auto-stop at `maxSeconds`.
// Produces one Blob per take (webm/opus in Chrome/Edge/Firefox, mp4/aac in Safari).

const MIME_TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']

export const recorderSupported =
  typeof window !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof window.MediaRecorder !== 'undefined'

const pickMime = () => MIME_TYPES.find((t) => window.MediaRecorder.isTypeSupported?.(t)) || ''

export const extensionFor = (mime) => (mime.includes('mp4') ? 'm4a' : mime.includes('ogg') ? 'ogg' : 'webm')

function micError(e) {
  switch (e?.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return 'Microphone access is blocked. Allow it from the icon in the address bar, or type your answer.'
    case 'NotFoundError':
    case 'OverconstrainedError':
      return 'No microphone was found. Connect one, or type your answer.'
    case 'NotReadableError':
      return 'Your microphone is being used by another app. Close it and try again.'
    default:
      return 'The microphone could not be started. Please try again or type your answer.'
  }
}

/** `onStop(blob, seconds)` is called once per finished recording (not after reset()). */
export function useRecorder(maxSeconds = 180, onStop) {
  const [state, setState] = useState('idle') // idle | starting | recording | stopped
  const [elapsed, setElapsed] = useState(0)
  const [level, setLevel] = useState(0) // 0..1
  const [blob, setBlob] = useState(null)
  const [error, setError] = useState(null)
  const [errorName, setErrorName] = useState(null)
  const r = useRef({})
  const onStopRef = useRef(onStop)
  useEffect(() => {
    onStopRef.current = onStop
  })

  const release = useCallback(() => {
    const cur = r.current
    clearInterval(cur.timer)
    cancelAnimationFrame(cur.raf)
    cur.stream?.getTracks().forEach((t) => t.stop())
    cur.audioCtx?.close().catch(() => {})
    r.current = { recorder: cur.recorder }
  }, [])

  const stop = useCallback(() => {
    const rec = r.current.recorder
    if (rec && rec.state !== 'inactive') rec.stop()
  }, [])

  const start = useCallback(async () => {
    setError(null)
    setErrorName(null)
    setBlob(null)
    setElapsed(0)
    setState('starting')
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch (e) {
      setError(micError(e))
      setErrorName(e?.name || 'Error')
      setState('idle')
      return false
    }
    const mimeType = pickMime()
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    const chunks = []
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data)

    // Live input level, so the candidate can see the microphone is picking them up.
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)()
    const analyser = audioCtx.createAnalyser()
    analyser.fftSize = 512
    audioCtx.createMediaStreamSource(stream).connect(analyser)
    const buf = new Uint8Array(analyser.fftSize)
    const tick = () => {
      analyser.getByteTimeDomainData(buf)
      let sum = 0
      for (const v of buf) sum += ((v - 128) / 128) ** 2
      setLevel(Math.min(1, Math.sqrt(sum / buf.length) * 4))
      r.current.raf = requestAnimationFrame(tick)
    }

    const startedAt = Date.now()
    recorder.onstop = () => {
      const b = new Blob(chunks, { type: recorder.mimeType || mimeType || 'audio/webm' })
      setBlob(b)
      setLevel(0)
      setState('stopped')
      release()
      onStopRef.current?.(b, (Date.now() - startedAt) / 1000)
    }
    r.current = { recorder, stream, audioCtx }
    r.current.raf = requestAnimationFrame(tick)
    r.current.timer = setInterval(() => {
      const s = (Date.now() - startedAt) / 1000
      setElapsed(s)
      if (s >= maxSeconds) stop()
    }, 250)
    recorder.start(1000)
    setState('recording')
    return true
  }, [maxSeconds, release, stop])

  const reset = useCallback(() => {
    if (r.current.recorder?.state === 'recording') {
      r.current.recorder.onstop = null
      r.current.recorder.stop()
    }
    release()
    setBlob(null)
    setElapsed(0)
    setLevel(0)
    setError(null)
    setState('idle')
  }, [release])

  // Never leave the microphone on after leaving the page.
  useEffect(
    () => () => {
      const rec = r.current.recorder
      if (rec && rec.state !== 'inactive') {
        rec.onstop = null
        rec.stop()
      }
      release()
    },
    [release],
  )

  return { state, elapsed, level, blob, error, errorName, start, stop, reset, supported: recorderSupported }
}

export const formatTime = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
