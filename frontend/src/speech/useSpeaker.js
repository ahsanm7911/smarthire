import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

// Reads questions aloud. First choice is the browser's Web Speech API (free, instant). Many browsers have no
// Urdu voice (e.g. Chrome on Linux/Windows); then, if the server has a voice configured (`serverTts`, ElevenLabs),
// audio is fetched from the backend and played instead. With neither, `available` is false and the page shows
// the text only.

const synth = typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null

const PREFERRED = { en: ['en-gb', 'en-us', 'en-in', 'en-au'], ur: ['ur-pk', 'ur-in'] }

function pickVoice(voices, lang) {
  const prefix = lang === 'ur' ? 'ur' : 'en'
  const matches = voices.filter((v) => v.lang?.toLowerCase().replace('_', '-').startsWith(prefix))
  if (!matches.length) return null
  const score = (v) => {
    const name = v.name.toLowerCase()
    const region = PREFERRED[lang]?.indexOf(v.lang.toLowerCase().replace('_', '-')) ?? -1
    return (
      (/natural|neural|online/.test(name) ? 40 : 0) + // the most human-sounding voices
      (name.includes('google') ? 20 : 0) +
      (region >= 0 ? 10 - region : 0) +
      (v.localService ? 0 : 2)
    )
  }
  return [...matches].sort((a, b) => score(b) - score(a))[0]
}

// Error responses requested as blobs carry their JSON detail inside the blob.
async function blobErrorMessage(err) {
  const data = err?.response?.data
  if (data instanceof Blob) {
    try {
      const detail = JSON.parse(await data.text())?.detail
      if (typeof detail === 'string') return detail
    } catch {
      /* not JSON */
    }
  }
  return "The interviewer's voice could not be loaded. The question is shown as text."
}

/**
 * @param {string} lang  interview language ('en' | 'ur')
 * @param {{ serverTts?: boolean }} opts  serverTts: the backend can synthesise speech (fallback)
 *
 * speak(text, audio?) — `audio` = { key, fetch: () => Promise<Blob> } is used only when the browser has no voice.
 */
export function useSpeaker(lang, { serverTts = false } = {}) {
  const [voices, setVoices] = useState(() => synth?.getVoices() ?? [])
  const [speaking, setSpeaking] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  // Browsers refuse to play audio before the user has interacted with the page (e.g. after a reload).
  const [blocked, setBlocked] = useState(false)
  // Some browsers never report any voices (no `voiceschanged`); after a short wait we stop waiting for them.
  const [settled, setSettled] = useState(() => !synth || synth.getVoices().length > 0)

  const audioRef = useRef(null) // one shared <audio> element for server speech
  const urls = useRef(new Map()) // key -> object URL (replays don't re-download)
  const token = useRef(0) // drops results of a request that was superseded or cancelled

  useEffect(() => {
    if (!synth) return
    const update = () => {
      const v = synth.getVoices()
      setVoices(v)
      if (v.length) setSettled(true)
    }
    update()
    synth.addEventListener('voiceschanged', update)
    const timer = setTimeout(() => setSettled(true), 1500)
    return () => {
      clearTimeout(timer)
      synth.removeEventListener('voiceschanged', update)
      synth.cancel()
    }
  }, [])

  useEffect(() => {
    const cache = urls.current
    return () => {
      audioRef.current?.pause()
      cache.forEach((u) => URL.revokeObjectURL(u))
      cache.clear()
    }
  }, [])

  const voice = useMemo(() => pickVoice(voices, lang), [voices, lang])
  // Voice lists load asynchronously; until they do we can't tell whether a browser voice exists, so the paid
  // server voice is only used once they have loaded (or we gave up waiting).
  const voicesLoaded = settled
  const source = voice ? 'browser' : serverTts && settled ? 'server' : null

  const stopAudio = () => {
    const a = audioRef.current
    if (a) {
      a.pause()
      a.currentTime = 0
    }
  }

  const cancel = useCallback(() => {
    token.current++
    synth?.cancel()
    stopAudio()
    setSpeaking(false)
    setLoading(false)
  }, [])

  const speakBrowser = useCallback(
    (text) => {
      synth.cancel()
      const u = new SpeechSynthesisUtterance(text)
      u.voice = voice
      u.lang = voice.lang
      u.rate = 0.95
      u.onstart = () => {
        setSpeaking(true)
        setBlocked(false)
      }
      u.onend = () => setSpeaking(false)
      u.onerror = (e) => {
        setSpeaking(false)
        if (e.error === 'not-allowed') setBlocked(true)
      }
      synth.speak(u)
    },
    [voice],
  )

  const speakServer = useCallback(async (audio) => {
    const my = ++token.current
    stopAudio()
    setError(null)
    let url = urls.current.get(audio.key)
    if (!url) {
      setLoading(true)
      try {
        const blob = await audio.fetch()
        url = URL.createObjectURL(blob)
        urls.current.set(audio.key, url)
      } catch (e) {
        if (my === token.current) {
          setError(await blobErrorMessage(e))
          setLoading(false)
        }
        return
      }
      if (my !== token.current) return // cancelled or another question started meanwhile
      setLoading(false)
    }
    if (!audioRef.current) {
      const a = new Audio()
      a.onplaying = () => {
        setSpeaking(true)
        setBlocked(false)
      }
      a.onended = () => setSpeaking(false)
      a.onpause = () => setSpeaking(false)
      audioRef.current = a
    }
    const a = audioRef.current
    a.src = url
    try {
      await a.play()
    } catch (e) {
      setSpeaking(false)
      if (e.name === 'NotAllowedError') setBlocked(true)
    }
  }, [])

  const speak = useCallback(
    (text, audio) => {
      if (!text) return false
      if (voice) {
        speakBrowser(text)
        return true
      }
      if (serverTts && settled && audio) {
        speakServer(audio)
        return true
      }
      return false
    },
    [voice, serverTts, settled, speakBrowser, speakServer],
  )

  return {
    supported: !!synth || serverTts,
    voicesLoaded,
    available: !!source,
    source, // 'browser' | 'server' | null
    voiceName: voice?.name ?? (serverTts ? 'ElevenLabs' : undefined),
    speaking,
    loading,
    error,
    blocked,
    speak,
    cancel,
  }
}
