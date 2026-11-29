import { useEffect, useRef, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { interviewApi } from '../api/endpoints'
import Spinner from '../components/Spinner'
import { Alert, Button, Card } from '../components/ui'
import { LANG_LABEL, QuestionMeta, StatusChip, TYPE_LABEL, Transcript, textDir } from '../components/interview'
import { SpeechSummary } from '../speech/SpeechUI'
import VoiceAnswer from '../speech/VoiceAnswer'
import { recorderSupported } from '../speech/useRecorder'
import { useSpeaker } from '../speech/useSpeaker'
import { cameraSupported, useFaceTracker } from '../vision/useFaceTracker'
import { CameraPreview, VisionSummary } from '../vision/VisionUI'

const MAX = 4000
const pref = (key, fallback) => localStorage.getItem(`smarthire.${key}`) ?? fallback
const setPref = (key, value) => localStorage.setItem(`smarthire.${key}`, value)

export default function InterviewRoom() {
  const { id } = useParams()
  const [s, setS] = useState(null)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [speechCfg, setSpeechCfg] = useState(null)
  const [mode, setMode] = useState(() => pref('answerMode', 'voice')) // voice | type
  const [voiceOn, setVoiceOn] = useState(() => pref('readQuestions', '1') === '1')
  const [voiceDirty, setVoiceDirty] = useState(false)
  const [notice, setNotice] = useState(null)
  const inputRef = useRef(null)
  const bottomRef = useRef(null)
  const speaker = useSpeaker(s?.config.language || 'en', { serverTts: !!speechCfg?.tts })
  // Server audio for a question (used only when the browser has no voice for the interview language).
  const say = (q) => speaker.speak(q.text, { key: `q:${id}:${q.idx}`, fetch: () => interviewApi.questionAudio(id, q.idx) })

  useEffect(() => {
    interviewApi.get(id).then(setS).catch((e) => setLoadError(errorMessage(e)))
    interviewApi.speechConfig().then(setSpeechCfg).catch(() => setSpeechCfg({ enabled: false }))
  }, [id])

  const voiceAvailable = !!speechCfg?.enabled && recorderSupported

  // Facial analysis: on when the candidate agreed at setup and the server supports it; can be turned off here.
  const [camOff, setCamOff] = useState(false)
  const currentIdx = useRef(null)
  useEffect(() => {
    currentIdx.current = s?.current_question?.idx ?? null
  }, [s])
  const camWanted = !!s && s.status === 'active' && !!s.config.camera && !!speechCfg?.vision && cameraSupported
  const tracker = useFaceTracker({
    enabled: camWanted && !camOff,
    nudges: true,
    onWindow: (w) => (currentIdx.current == null ? null : interviewApi.visionWindow(id, currentIdx.current, w)),
  })
  const answerMode = voiceAvailable ? mode : 'type'
  const current = s?.current_question

  useEffect(() => {
    if (current) {
      if (answerMode === 'type') inputRef.current?.focus()
      bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
  }, [current?.idx]) // eslint-disable-line react-hooks/exhaustive-deps

  // Camera frames between questions belong to neither question.
  useEffect(() => {
    tracker.discard()
  }, [current?.idx]) // eslint-disable-line react-hooks/exhaustive-deps

  // The interviewer reads each new question aloud.
  useEffect(() => {
    if (current && voiceOn && speaker.available) say(current)
  }, [current?.idx, speaker.available]) // eslint-disable-line react-hooks/exhaustive-deps

  const toggleVoice = () => {
    const on = !voiceOn
    setVoiceOn(on)
    setPref('readQuestions', on ? '1' : '0')
    if (!on) speaker.cancel()
    else if (current) say(current)
  }
  const chooseMode = (m) => {
    setMode(m)
    setPref('answerMode', m)
    setNotice(null)
  }

  // Unsent answers (typed or recorded) would be lost; the interview itself can always be resumed.
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) => (!!draft.trim() || voiceDirty) && currentLocation.pathname !== nextLocation.pathname,
  )
  useEffect(() => {
    if (blocker.state === 'blocked') {
      if (window.confirm('Your answer has not been submitted. Leave anyway? You can resume this interview later.')) blocker.proceed()
      else blocker.reset()
    }
  }, [blocker])

  const send = async (skipped = false, voice = null) => {
    if (!current || busy) return
    if (!skipped && !voice && !draft.trim()) return setError('Type your answer, or skip the question.')
    setBusy(skipped ? 'skip' : 'answer')
    setError(null)
    speaker.cancel()
    await tracker.flush() // the last seconds of camera data belong to this answer
    const body = skipped
      ? { question_idx: current.idx, skipped: true }
      : voice
        ? { question_idx: current.idx, text: voice.text, speech_take_id: voice.takeId }
        : { question_idx: current.idx, text: draft.trim() }
    try {
      const next = await interviewApi.answer(id, body)
      setDraft('')
      setVoiceDirty(false)
      setS(next)
    } catch (e) {
      setError(errorMessage(e))
      // Out of sync (e.g. answered in another tab): reload the session.
      if (e.response?.status === 409) interviewApi.get(id).then(setS).catch(() => {})
    } finally {
      setBusy(null)
    }
  }

  const end = async () => {
    if (!window.confirm('End this interview now? Unanswered questions will be skipped.')) return
    setBusy('end')
    speaker.cancel()
    try {
      setDraft('')
      setVoiceDirty(false)
      setS(await interviewApi.end(id))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  if (loadError)
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Alert>{loadError}</Alert>
        <Link to="/interviews" className="text-sm text-brand-600 hover:underline">← Interviews</Link>
      </div>
    )
  if (!s)
    return (
      <div className="flex justify-center p-12">
        <Spinner />
      </div>
    )

  const lang = s.config.language
  const finished = s.status !== 'active'
  const history = current ? s.questions.slice(0, -1) : s.questions
  const progress = Math.min(100, Math.round(((finished ? s.planned : s.current_slot - 1) / s.planned) * 100))

  return (
    <div className="mx-auto max-w-3xl space-y-6 pb-12">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link to="/interviews" className="text-sm text-brand-600 hover:underline">← Interviews</Link>
          <h1 className="mt-1 flex items-center gap-2 text-2xl font-bold text-slate-900">
            {TYPE_LABEL[s.config.type]} interview <StatusChip status={s.status} />
          </h1>
          <p className="text-sm text-slate-500">
            {LANG_LABEL[lang]} · {s.config.difficulty_mode === 'adaptive' ? 'adaptive difficulty' : `${s.config.start_difficulty} difficulty`}
            {s.generic && ' · general questions (no analysed resume)'}
            {!s.ai_generated && ' · from the question bank'}
          </p>
        </div>
        {!finished && (
          <Button variant="secondary" onClick={end} loading={busy === 'end'} disabled={!!busy}>
            End interview
          </Button>
        )}
      </div>

      <div>
        <div className="mb-1 flex justify-between text-xs text-slate-500">
          <span>{finished ? 'Finished' : `Question ${s.current_slot} of ${s.planned}${current?.is_follow_up ? ' · follow-up' : ''}`}</span>
          <span>{s.answered} answered</span>
        </div>
        <div className="h-2 overflow-hidden rounded bg-slate-200">
          <div className="h-full bg-brand-600 transition-all" style={{ width: `${progress}%` }} />
        </div>
      </div>

      {finished && (
        <Card>
          <h2 className="font-semibold text-slate-900">{s.status === 'completed' ? 'Interview complete 🎉' : 'Interview closed'}</h2>
          <p className="mt-1 text-sm text-slate-600">
            Your answers are saved below. Detailed scores, strengths and an improvement plan arrive with the feedback
            modules (6–7). The “answer depth” signal shown here is only what was used to adapt question difficulty.
          </p>
          <SpeechSummary s={s.speech_summary} />
          <VisionSummary s={s.vision_summary} />
          <div className="mt-4 flex gap-2">
            <Link to="/interview/new" className="inline-flex items-center rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
              Start another
            </Link>
          </div>
        </Card>
      )}

      {camWanted && !camOff && <CameraPreview tracker={tracker} onTurnOff={() => setCamOff(true)} />}

      {history.length > 0 && <Transcript questions={history} language={lang} showAssessment={finished} interviewId={id} />}

      {current && (
        <Card className="space-y-4 border-brand-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <QuestionMeta q={current} />
            {speaker.available && (
              <div className="flex items-center gap-1">
                <button type="button" onClick={() => say(current)} className="rounded-lg px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100" title="Hear the question again">
                  {speaker.loading ? '🔊 Loading…' : speaker.speaking ? '🔊 Speaking…' : '🔊 Replay'}
                </button>
                <button type="button" onClick={toggleVoice} aria-pressed={voiceOn} className="rounded-lg px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100">
                  {voiceOn ? 'Read aloud: on' : 'Read aloud: off'}
                </button>
              </div>
            )}
          </div>
          <p {...textDir(lang)} className="text-lg font-medium text-slate-900">
            {current.text}
          </p>
          {speaker.blocked && voiceOn && (
            <p className="text-xs text-slate-500">Your browser blocked the interviewer's voice until you interact with the page. Press 🔊 Replay to hear the question.</p>
          )}
          {speaker.error && voiceOn && <p className="text-xs text-slate-500">{speaker.error}</p>}
          {speaker.voicesLoaded && !speaker.available && (
            <p className="text-xs text-slate-500">
              {lang === 'ur'
                ? 'Your browser has no Urdu voice, so questions are shown as text only. (Microsoft Edge includes Urdu voices.)'
                : 'Your browser has no voice to read questions aloud, so they are shown as text only.'}
            </p>
          )}

          {voiceAvailable && (
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5" role="group" aria-label="Answer mode">
              {[['voice', '🎤 Speak'], ['type', '⌨️ Type']].map(([m, label]) => (
                <button
                  key={m}
                  type="button"
                  aria-pressed={answerMode === m}
                  disabled={!!busy || voiceDirty || (m === 'voice' && !!draft.trim())}
                  onClick={() => chooseMode(m)}
                  className={`rounded-md px-3 py-1 text-sm font-medium disabled:cursor-not-allowed ${answerMode === m ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-50 disabled:text-slate-300'}`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          <Alert type="info">{notice}</Alert>

          {answerMode === 'voice' ? (
            <>
              <Alert>{error}</Alert>
              <VoiceAnswer
                key={current.idx}
                interviewId={id}
                questionIdx={current.idx}
                language={lang}
                config={speechCfg}
                busy={!!busy}
                onSubmit={(text, takeId) => send(false, { text, takeId })}
                onSkip={() => send(true)}
                onBeforeRecord={speaker.cancel}
                onDirtyChange={setVoiceDirty}
                onUnavailable={(msg) => {
                  setVoiceDirty(false)
                  setMode('type')
                  setNotice(`${msg} Switched to typing for now.`)
                }}
              />
            </>
          ) : (
            <>
              <div>
                <label htmlFor="answer" className="sr-only">Your answer</label>
                <textarea
                  id="answer"
                  ref={inputRef}
                  rows={6}
                  dir="auto"
                  value={draft}
                  maxLength={MAX}
                  disabled={!!busy}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) send()
                  }}
                  placeholder={lang === 'ur' ? 'اپنا جواب یہاں لکھیں…' : 'Type your answer as you would say it in the interview…'}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none disabled:bg-slate-50"
                />
                <div className="mt-1 flex justify-between text-xs text-slate-400">
                  <span>Ctrl + Enter to submit</span>
                  <span>{draft.length}/{MAX}</span>
                </div>
              </div>
              <Alert>{error}</Alert>
              <div className="flex items-center justify-between gap-3">
                <Button variant="ghost" onClick={() => send(true)} loading={busy === 'skip'} disabled={!!busy}>
                  Skip question
                </Button>
                <Button onClick={() => send()} loading={busy === 'answer'} disabled={!!busy || !draft.trim()}>
                  {busy === 'answer' ? 'Interviewer is thinking…' : 'Submit answer'}
                </Button>
              </div>
            </>
          )}
        </Card>
      )}
      <div ref={bottomRef} />
    </div>
  )
}
