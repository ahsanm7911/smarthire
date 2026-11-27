import { useCallback, useEffect, useMemo, useState } from 'react'

// Reads questions aloud with the browser's Web Speech API (no server cost). Urdu voices are missing in many
// browsers (e.g. Chrome on Linux/Windows); then `available` is false and the page shows the text only.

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

export function useSpeaker(lang) {
  const [voices, setVoices] = useState(() => synth?.getVoices() ?? [])
  const [speaking, setSpeaking] = useState(false)
  // Browsers refuse to speak before the user has interacted with the page (e.g. after a reload).
  const [blocked, setBlocked] = useState(false)

  useEffect(() => {
    if (!synth) return
    const update = () => setVoices(synth.getVoices())
    update()
    synth.addEventListener('voiceschanged', update)
    return () => {
      synth.removeEventListener('voiceschanged', update)
      synth.cancel()
    }
  }, [])

  const voice = useMemo(() => pickVoice(voices, lang), [voices, lang])

  const cancel = useCallback(() => {
    synth?.cancel()
    setSpeaking(false)
  }, [])

  const speak = useCallback(
    (text) => {
      if (!synth || !voice || !text) return false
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
      return true
    },
    [voice],
  )

  return {
    supported: !!synth,
    voicesLoaded: voices.length > 0,
    available: !!voice,
    voiceName: voice?.name,
    speaking,
    blocked,
    speak,
    cancel,
  }
}
