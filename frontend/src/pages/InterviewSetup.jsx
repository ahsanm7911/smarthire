import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { interviewApi, userApi } from '../api/endpoints'
import { Alert, Button, Card } from '../components/ui'
import { TYPE_LABEL } from '../components/interview'
import { useAuth } from '../context/AuthContext'
import DeviceCheck from '../speech/DeviceCheck'
import { cameraSupported } from '../vision/useFaceTracker'

const TYPES = [
  ['mixed', 'A realistic mix: warm-up, technical, behavioural and HR questions.'],
  ['technical', 'Questions about your skills, projects and the technical domains on your resume.'],
  ['behavioural', 'Past situations: teamwork, deadlines, conflict, failure. Answer with STAR.'],
  ['hr', 'Motivation, background, goals and fit for the role.'],
]
const DIFFICULTIES = [
  ['adaptive', 'Adaptive', 'Starts at medium and adjusts to your answers.'],
  ['easy', 'Easy', ''],
  ['medium', 'Medium', ''],
  ['hard', 'Hard', ''],
]

export default function InterviewSetup() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [type, setType] = useState('mixed')
  const [difficulty, setDifficulty] = useState('adaptive')
  const [count, setCount] = useState(8)
  const [language, setLanguage] = useState(user.preferred_language || 'en')
  const [candidate, setCandidate] = useState(undefined)
  const [active, setActive] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [voiceEnabled, setVoiceEnabled] = useState(false)
  const [ttsEnabled, setTtsEnabled] = useState(false)
  const [visionEnabled, setVisionEnabled] = useState(false)
  const [camera, setCamera] = useState(() => localStorage.getItem('smarthire.camera') !== '0')
  const useCamera = visionEnabled && cameraSupported && camera

  useEffect(() => {
    userApi.candidateProfile().then(setCandidate).catch(() => setCandidate(null))
    interviewApi.active().then(setActive).catch(() => {})
    interviewApi
      .speechConfig()
      .then((c) => {
        setVoiceEnabled(c.enabled)
        setTtsEnabled(!!c.tts)
        setVisionEnabled(!!c.vision)
      })
      .catch(() => {})
  }, [])

  const needsSkills = type === 'technical' || type === 'mixed'
  const blocked = needsSkills && candidate === null && !user.field_of_interest

  const start = async () => {
    setBusy(true)
    setError(null)
    try {
      const s = await interviewApi.start({
        type,
        num_questions: count,
        language,
        difficulty_mode: difficulty === 'adaptive' ? 'adaptive' : 'fixed',
        start_difficulty: difficulty === 'adaptive' ? 'medium' : difficulty,
        camera: useCamera,
      })
      navigate(`/interview/${s.id}`)
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">New mock interview</h1>
        <p className="text-slate-500">Questions are generated for you from your resume and adapt as you answer.</p>
      </div>

      {active && (
        <Alert type="info">
          You have an unfinished {TYPE_LABEL[active.config.type]} interview ({active.answered}/{active.planned}{' '}
          answered).{' '}
          <Link to={`/interview/${active.id}`} className="font-medium underline">
            Continue it
          </Link>{' '}
          or start a new one below (the unfinished one will be closed).
        </Alert>
      )}
      <Alert>{error}</Alert>

      <Card className="space-y-6">
        <fieldset>
          <legend className="mb-2 text-sm font-semibold text-slate-700">Interview type</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {TYPES.map(([key, desc]) => (
              <label
                key={key}
                className={`cursor-pointer rounded-xl border p-4 transition ${
                  type === key ? 'border-brand-500 bg-brand-50 ring-2 ring-brand-100' : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <input type="radio" name="type" value={key} checked={type === key} onChange={() => setType(key)} className="sr-only" />
                <span className="font-medium text-slate-900">{TYPE_LABEL[key]}</span>
                <span className="mt-1 block text-sm text-slate-500">{desc}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 text-sm font-semibold text-slate-700">Difficulty</legend>
          <div className="flex flex-wrap gap-2">
            {DIFFICULTIES.map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setDifficulty(key)}
                aria-pressed={difficulty === key}
                className={`rounded-lg border px-4 py-2 text-sm font-medium ${
                  difficulty === key ? 'border-brand-500 bg-brand-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {difficulty === 'adaptive'
              ? DIFFICULTIES[0][2]
              : 'All questions stay at this level.'}
          </p>
        </fieldset>

        <div className="grid gap-6 sm:grid-cols-2">
          <div>
            <label htmlFor="count" className="mb-2 block text-sm font-semibold text-slate-700">
              Questions: {count}
            </label>
            <input id="count" type="range" min={3} max={15} value={count} onChange={(e) => setCount(+e.target.value)} className="w-full accent-brand-600" />
            <p className="text-xs text-slate-500">About {Math.round(count * 2)} minutes. Follow-up questions may be added.</p>
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold text-slate-700">Language</p>
            <div className="flex gap-2">
              {[['en', 'English'], ['ur', 'اردو (Urdu)']].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setLanguage(key)}
                  aria-pressed={language === key}
                  className={`rounded-lg border px-4 py-2 text-sm font-medium ${
                    language === key ? 'border-brand-500 bg-brand-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {visionEnabled && cameraSupported && (
          <label className="flex items-start gap-3 rounded-xl border border-slate-200 p-4">
            <input
              type="checkbox"
              checked={camera}
              onChange={(e) => {
                setCamera(e.target.checked)
                localStorage.setItem('smarthire.camera', e.target.checked ? '1' : '0')
              }}
              className="mt-1 h-4 w-4 accent-brand-600"
            />
            <span className="text-sm">
              <span className="font-semibold text-slate-700">Analyse my facial expressions</span>
              <span className="block text-slate-500">
                Uses your webcam to measure eye contact, expressions and signs of stress, for your feedback. Tracking
                runs in your browser; only small face snapshots are checked by the server and nothing is recorded or
                stored as video or images.
              </span>
            </span>
          </label>
        )}

        <DeviceCheck language={language} voiceEnabled={voiceEnabled} ttsEnabled={ttsEnabled} cameraEnabled={useCamera} />

        <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">
          {candidate === undefined ? (
            'Checking your profile…'
          ) : candidate ? (
            <>
              Questions will be based on your{' '}
              <Link to={`/resume/${candidate.resume_id}`} className="font-medium text-brand-600 hover:underline">
                analysed resume
              </Link>
              {candidate.profile.domains.length > 0 && <> ({candidate.profile.domains.slice(0, 3).join(', ')})</>}.
            </>
          ) : blocked ? (
            <>
              Technical questions need your skills.{' '}
              <Link to="/resume" className="font-medium text-brand-600 hover:underline">Upload a resume</Link> or set a{' '}
              <Link to="/profile" className="font-medium text-brand-600 hover:underline">field of interest</Link>, or choose an HR
              or behavioural interview.
            </>
          ) : (
            <>
              You haven't analysed a resume yet, so questions will be general.{' '}
              <Link to="/resume" className="font-medium text-brand-600 hover:underline">Upload one</Link> for personalised questions.
            </>
          )}
        </div>

        <div className="flex justify-end">
          <Button onClick={start} loading={busy} disabled={blocked || candidate === undefined}>
            {busy ? 'Preparing your questions…' : 'Start interview'}
          </Button>
        </div>
      </Card>
    </div>
  )
}
