import { useEffect, useRef } from 'react'

// Webcam UI (Module 5): the candidate's self-view, the gentle nudges, and the facial metrics after the interview.

const EMOTION_LABEL = {
  neutral: 'Neutral', happy: 'Happy', surprise: 'Surprised', sad: 'Sad', fear: 'Anxious', angry: 'Angry', disgust: 'Disgusted',
}
const EMOTION_COLOR = {
  neutral: 'bg-slate-400', happy: 'bg-emerald-500', surprise: 'bg-sky-400', sad: 'bg-indigo-400',
  fear: 'bg-amber-500', angry: 'bg-red-500', disgust: 'bg-fuchsia-500',
}
const ORDER = ['neutral', 'happy', 'surprise', 'sad', 'fear', 'angry', 'disgust']
const STRESS_COLOR = { low: 'text-emerald-700', moderate: 'text-amber-700', high: 'text-red-700' }

const percent = (v) => (v == null ? '–' : `${Math.round(v * 100)}%`)

function Stat({ label, value, hint, className = '' }) {
  return (
    <div className="rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200" title={hint}>
      <p className="text-[11px] tracking-wide text-slate-500 uppercase">{label}</p>
      <p className={`text-sm font-semibold text-slate-800 ${className}`}>{value}</p>
    </div>
  )
}

/** Mirrored self-view of a MediaStream. */
export function CameraView({ stream, className = '' }) {
  const ref = useRef(null)
  useEffect(() => {
    if (ref.current) ref.current.srcObject = stream || null
  }, [stream])
  return <video ref={ref} autoPlay muted playsInline className={`-scale-x-100 rounded-lg bg-slate-900 object-cover ${className}`} />
}

/** Small preview shown during the interview, with tracking status and the nudge. */
export function CameraPreview({ tracker, onTurnOff }) {
  const { state, stream, live, nudge, error } = tracker
  if (state === 'error') return <p className="text-xs text-slate-500">{error}</p>
  return (
    <div className="flex items-start gap-3">
      <div className="relative">
        <CameraView stream={stream} className="h-24 w-32" />
        <span
          className={`absolute top-1 left-1 h-2.5 w-2.5 rounded-full ring-2 ring-white ${
            state !== 'running' ? 'bg-slate-400' : live.face ? 'bg-emerald-500' : 'bg-amber-500'
          }`}
          title={state !== 'running' ? 'Starting…' : live.face ? 'Face detected' : 'Face not visible'}
        />
      </div>
      <div className="space-y-1 text-xs text-slate-500">
        <p>{state === 'running' ? 'Facial analysis is on. No video is recorded.' : 'Starting the camera…'}</p>
        {nudge && (
          <p className="rounded-md bg-amber-50 px-2 py-1 font-medium text-amber-800" role="status">
            {nudge === 'face' ? "We can't see your face. Please sit in front of the camera." : 'Try to look at the camera while you answer.'}
          </p>
        )}
        {onTurnOff && (
          <button type="button" onClick={onTurnOff} className="font-medium text-slate-600 underline hover:text-slate-800">
            Turn camera off
          </button>
        )}
      </div>
    </div>
  )
}

function EmotionBar({ emotions }) {
  if (!emotions) return null
  const items = ORDER.map((e) => [e, emotions[e] || 0]).filter(([, v]) => v >= 0.01)
  return (
    <div className="space-y-1">
      <div className="flex h-3 overflow-hidden rounded-full bg-slate-100">
        {items.map(([e, v]) => (
          <div key={e} className={EMOTION_COLOR[e]} style={{ width: `${v * 100}%` }} title={`${EMOTION_LABEL[e]} ${Math.round(v * 100)}%`} />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-600">
        {items.map(([e, v]) => (
          <span key={e} className="inline-flex items-center gap-1">
            <span className={`h-2 w-2 rounded-full ${EMOTION_COLOR[e]}`} />
            {EMOTION_LABEL[e]} {Math.round(v * 100)}%
          </span>
        ))}
      </div>
    </div>
  )
}

/** Facial metrics of one answer (shown after the interview). */
export function VisionMetrics({ m }) {
  if (!m) return null
  return (
    <div className="mt-3 space-y-2 rounded-lg bg-slate-50 p-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Eye contact" value={percent(m.eye_contact_ratio)} hint="Share of the time you were looking at the camera" />
        <Stat
          label="Stress (est.)"
          value={m.stress ? `${m.stress.score}/100 · ${m.stress.level}` : '–'}
          className={m.stress ? STRESS_COLOR[m.stress.level] : ''}
          hint="Estimate from visible cues (expressions, blink rate, facial tension, head movement); not a medical measure"
        />
        <Stat label="Main expression" value={m.dominant_emotion ? EMOTION_LABEL[m.dominant_emotion] : '–'} />
        <Stat label="Blinks" value={m.blinks_per_min == null ? '–' : `${Math.round(m.blinks_per_min)}/min`} hint="About 15–20 per minute is typical at rest" />
      </div>
      <EmotionBar emotions={m.emotions} />
      {m.face_present_ratio != null && m.face_present_ratio < 0.8 && (
        <p className="text-xs text-slate-500">Your face was visible {percent(m.face_present_ratio)} of the time for this answer.</p>
      )}
    </div>
  )
}

/** Session-level facial summary. */
export function VisionSummary({ s }) {
  if (!s) return null
  return (
    <div className="mt-4 space-y-3 rounded-xl border border-slate-200 p-4">
      <p className="text-sm font-semibold text-slate-800">
        Your body language, across {s.questions_analysed} answer{s.questions_analysed === 1 ? '' : 's'} on camera
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Eye contact" value={percent(s.eye_contact_ratio)} />
        <Stat
          label="Avg stress (est.)"
          value={s.avg_stress == null ? '–' : `${s.avg_stress}/100 · ${s.stress_level}`}
          className={s.stress_level ? STRESS_COLOR[s.stress_level] : ''}
          hint="Estimate from visible cues; not a medical measure"
        />
        <Stat label="Main expression" value={s.dominant_emotion ? EMOTION_LABEL[s.dominant_emotion] : '–'} />
        <Stat label="Tracking" value={s.avg_fps == null ? '–' : `${Math.round(s.avg_fps)} fps`} hint="Frames analysed per second in your browser" />
      </div>
      <EmotionBar emotions={s.emotions} />
      {s.timeline?.length > 1 && (
        <div>
          <p className="mb-1 text-[11px] tracking-wide text-slate-500 uppercase">Eye contact and stress by question</p>
          <div className="flex items-end gap-1.5">
            {s.timeline.map((t) => (
              <div key={t.idx} className="flex flex-col items-center gap-0.5" title={`Q${t.idx + 1}: eye contact ${percent(t.eye_contact_ratio)}, stress ${t.stress ?? '–'}`}>
                <div className="flex h-16 items-end gap-0.5">
                  <div className="w-2.5 rounded-t bg-brand-500" style={{ height: `${(t.eye_contact_ratio ?? 0) * 100}%` }} />
                  <div className="w-2.5 rounded-t bg-amber-400" style={{ height: `${t.stress ?? 0}%` }} />
                </div>
                <span className="text-[10px] text-slate-500">Q{t.idx + 1}</span>
              </div>
            ))}
          </div>
          <p className="mt-1 flex gap-3 text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-brand-500" />Eye contact</span>
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-amber-400" />Stress</span>
          </p>
        </div>
      )}
    </div>
  )
}
