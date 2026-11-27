import { useEffect, useRef, useState } from 'react'
import { errorMessage } from '../api/client'
import { interviewApi } from '../api/endpoints'
import { Alert, Button } from '../components/ui'
import { BlobAudio, LevelMeter } from './SpeechUI'
import { extensionFor, formatTime, useRecorder } from './useRecorder'

const MAX_TEXT = 4000

/**
 * Spoken answer to the current question: record → upload & transcribe (Whisper, on the server) → review / correct
 * the transcript → submit. Mount it with key={question.idx} so each question starts fresh.
 */
export default function VoiceAnswer({ interviewId, questionIdx, language, config, busy, onSubmit, onSkip, onBeforeRecord, onDirtyChange, onUnavailable }) {
  const [take, setTake] = useState(null)
  const [draft, setDraft] = useState('')
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)
  const [takesLeft, setTakesLeft] = useState(config.max_takes)
  const resetRecorder = useRef(() => {})

  // Upload as soon as a recording finishes.
  const upload = (blob, seconds) => {
    if (seconds < 1) {
      setError('That recording was too short. Press Start answering and speak your full answer.')
      resetRecorder.current()
      return
    }
    setUploading(true)
    setError(null)
    interviewApi
      .recordAnswer(interviewId, questionIdx, blob, `answer.${extensionFor(blob.type)}`)
      .then((t) => {
        setTake(t)
        setDraft(t.transcript)
        setTakesLeft(t.takes_left)
      })
      .catch((e) => {
        setError(errorMessage(e, 'Your answer could not be transcribed. Please record it again.'))
        if (e.response?.status === 503) onUnavailable?.(errorMessage(e))
        if (e.response?.status === 409 && /takes/.test(e.response?.data?.detail || '')) setTakesLeft(0)
        resetRecorder.current()
      })
      .finally(() => setUploading(false))
  }
  const rec = useRecorder(config.max_seconds, upload)
  useEffect(() => {
    resetRecorder.current = rec.reset
  }, [rec.reset])

  const dirty = rec.state === 'recording' || uploading || !!take
  useEffect(() => onDirtyChange?.(dirty), [dirty]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (rec.errorName === 'NotAllowedError' || rec.errorName === 'NotFoundError') onUnavailable?.(rec.error)
  }, [rec.errorName]) // eslint-disable-line react-hooks/exhaustive-deps

  const startRecording = () => {
    onBeforeRecord?.()
    setError(null)
    rec.start()
  }

  const reRecord = () => {
    setTake(null)
    setDraft('')
    rec.reset()
  }

  const submit = () => {
    if (!take || !draft.trim()) return
    onSubmit(draft.trim(), take.take_id)
  }

  const remaining = Math.max(0, config.max_seconds - rec.elapsed)

  return (
    <div className="space-y-4">
      {uploading ? (
        <div className="flex items-center gap-3 rounded-xl bg-slate-50 p-4 text-sm text-slate-600" role="status">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
          Transcribing your answer… this usually takes less time than the answer itself.
        </div>
      ) : take ? (
        <div className="space-y-3">
          <BlobAudio blob={rec.blob} />
          <div>
            <label htmlFor="transcript" className="text-sm font-medium text-slate-700">
              Your answer, as transcribed
            </label>
            <p className="text-xs text-slate-500">Correct any misheard words before submitting. Fillers like “um” are part of your speaking feedback.</p>
            <textarea
              id="transcript"
              rows={5}
              dir="auto"
              lang={language}
              value={draft}
              maxLength={MAX_TEXT}
              disabled={busy}
              onChange={(e) => setDraft(e.target.value)}
              className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none disabled:bg-slate-50"
            />
          </div>
        </div>
      ) : rec.state === 'recording' ? (
        <div className="space-y-3 rounded-xl border border-red-200 bg-red-50/40 p-4">
          <div className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 font-medium text-red-700">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-red-600" /> Recording {formatTime(rec.elapsed)}
            </span>
            <span className={remaining < 20 ? 'font-medium text-red-600' : 'text-slate-500'}>{formatTime(remaining)} left</span>
          </div>
          <LevelMeter level={rec.level} />
          {rec.elapsed > 3 && rec.level < 0.02 && <p className="text-xs text-amber-700">We can't hear much. Check your microphone isn't muted.</p>}
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center">
          <p className="text-sm text-slate-600">Answer out loud, as you would in a real interview. You'll review the transcript before it's submitted.</p>
          <p className="mt-1 text-xs text-slate-400">Up to {Math.round(config.max_seconds / 60)} minutes · {takesLeft} take{takesLeft === 1 ? '' : 's'} left for this question</p>
        </div>
      )}

      <Alert>{error || rec.error}</Alert>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button variant="ghost" onClick={onSkip} disabled={busy || uploading || rec.state === 'recording'}>
          Skip question
        </Button>
        <div className="flex gap-2">
          {take ? (
            <>
              <Button variant="secondary" onClick={reRecord} disabled={busy || takesLeft <= 0} title={takesLeft <= 0 ? 'No takes left for this question' : undefined}>
                Re-record{takesLeft > 0 ? ` (${takesLeft} left)` : ''}
              </Button>
              <Button onClick={submit} loading={busy} disabled={!draft.trim()}>
                {busy ? 'Interviewer is thinking…' : 'Submit answer'}
              </Button>
            </>
          ) : rec.state === 'recording' ? (
            <Button variant="danger" onClick={rec.stop}>
              ■ Stop
            </Button>
          ) : (
            <Button onClick={startRecording} loading={rec.state === 'starting'} disabled={busy || uploading || takesLeft <= 0}>
              🎤 Start answering
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
