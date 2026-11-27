import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { interviewApi } from '../api/endpoints'

export function LevelMeter({ level }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded bg-slate-200" aria-label="Microphone level">
      <div className="h-full bg-green-500 transition-[width] duration-75" style={{ width: `${Math.round(level * 100)}%` }} />
    </div>
  )
}

/** Local playback of a Blob (e.g. the take being reviewed). */
export function BlobAudio({ blob, className = '' }) {
  const [url, setUrl] = useState(null)
  useEffect(() => {
    if (!blob) return undefined
    const u = URL.createObjectURL(blob) // an external resource: created and revoked with the blob
    setUrl(u) // oxlint-disable-line react/set-state-in-effect
    return () => URL.revokeObjectURL(u)
  }, [blob])
  return url ? <audio controls src={url} className={`h-10 w-full ${className}`} /> : null
}

/** A submitted answer's recording; fetched with the auth header only when the candidate asks for it. */
export function AnswerAudio({ interviewId, questionIdx }) {
  const [blob, setBlob] = useState(null)
  const [state, setState] = useState('idle')
  const load = async () => {
    setState('loading')
    try {
      setBlob(await interviewApi.answerAudio(interviewId, questionIdx))
      setState('ready')
    } catch (e) {
      setState(errorMessage(e, 'The recording could not be loaded.'))
    }
  }
  if (state === 'ready') return <BlobAudio blob={blob} className="mt-2" />
  return (
    <button type="button" onClick={load} disabled={state === 'loading'} className="mt-2 text-xs font-medium text-brand-600 hover:underline disabled:text-slate-400">
      {state === 'loading' ? 'Loading recording…' : state === 'idle' ? '▶ Play your recording' : state}
    </button>
  )
}

const pct = (v) => (v == null ? '–' : `${v}`)

function Stat({ label, value, hint }) {
  return (
    <div className="rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200" title={hint}>
      <p className="text-[11px] tracking-wide text-slate-500 uppercase">{label}</p>
      <p className="text-sm font-semibold text-slate-800">{value}</p>
    </div>
  )
}

/** Speech metrics of one spoken answer (shown after the interview). */
export function SpeechMetrics({ m }) {
  if (!m) return null
  const fillers = m.top_fillers?.length ? ` (${m.top_fillers.map((f) => `“${f.filler}” ×${f.count}`).join(', ')})` : ''
  return (
    <div className="mt-3 space-y-2 rounded-lg bg-slate-50 p-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Fluency" value={m.fluency_score == null ? 'n/a' : `${m.fluency_score}/100`} hint="Combines pace, fillers, long pauses, repetitions and clarity" />
        <Stat label="Pace" value={m.wpm == null ? '–' : `${Math.round(m.wpm)} wpm`} hint="Words per minute; about 110–160 is comfortable" />
        <Stat label="Fillers" value={`${m.filler_count}`} hint="um, uh, you know, basically…" />
        <Stat label="Long pauses" value={`${m.long_pause_count}`} hint="Silences of 2 seconds or more" />
        <Stat label="Vocabulary" value={m.vocabulary_richness == null ? '–' : `${Math.round(m.vocabulary_richness * 100)}%`} hint="Word variety (moving-average type-token ratio)" />
        <Stat label="Clarity" value={pct(m.clarity)} hint="How confidently speech recognition understood you; a rough proxy for pronunciation" />
        <Stat label="Repetitions" value={`${m.repetitions}`} hint="Repeated words or phrases, e.g. “I I think”" />
        <Stat label="Spoke for" value={`${Math.round(m.speaking_s)} s`} />
      </div>
      {fillers && <p className="text-xs text-slate-500">Fillers{fillers}</p>}
    </div>
  )
}

/** Session-level summary of the spoken answers. */
export function SpeechSummary({ s }) {
  if (!s) return null
  return (
    <div className="mt-4 rounded-xl border border-slate-200 p-4">
      <p className="text-sm font-semibold text-slate-800">Your speaking, across {s.voice_answers} spoken answer{s.voice_answers === 1 ? '' : 's'}</p>
      <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Avg fluency" value={s.avg_fluency_score == null ? 'n/a' : `${Math.round(s.avg_fluency_score)}/100`} />
        <Stat label="Avg pace" value={s.avg_wpm == null ? '–' : `${Math.round(s.avg_wpm)} wpm`} />
        <Stat label="Fillers / 100 words" value={pct(s.fillers_per_100_words)} />
        <Stat label="Long pauses" value={`${s.long_pause_count}`} />
      </div>
    </div>
  )
}
