import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { interviewApi, resumeApi, userApi } from '../api/endpoints'
import { Card } from '../components/ui'
import { useAuth } from '../context/AuthContext'

const upcoming = [
  ['Voice & video interviews', 'Answer out loud with webcam behaviour analysis', 'Modules 4–5'],
  ['Feedback reports', 'Scores, strengths and an improvement plan', 'Modules 6–7'],
  ['Progress history', 'Track how your confidence improves', 'Module 7'],
]

export default function Dashboard() {
  const { user } = useAuth()
  const [resumes, setResumes] = useState(null)
  const [candidate, setCandidate] = useState(null)
  const [interviews, setInterviews] = useState(null)

  useEffect(() => {
    resumeApi
      .list()
      .then(setResumes)
      .catch(() => setResumes([]))
    interviewApi
      .list()
      .then(setInterviews)
      .catch(() => setInterviews([]))
    // 404 simply means no analysed resume yet
    userApi
      .candidateProfile()
      .then(setCandidate)
      .catch(() => setCandidate(null))
  }, [])

  // Skills used in experience/projects first, then by mention count
  const topSkills = (candidate?.profile.skills ?? [])
    .map((s) => ({ ...s, used: s.sections?.some((x) => x === 'experience' || x === 'projects') }))
    .sort((a, b) => b.used - a.used || b.mentions - a.mentions)
    .slice(0, 8)

  const active = resumes?.find((r) => r.is_active)
  const profileComplete = user.field_of_interest && user.experience_level

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          Hi, {user.full_name.split(' ')[0]} 👋
        </h1>
        <p className="text-slate-500">Let's get you ready for your next interview.</p>
      </div>

      <InterviewCard interviews={interviews} />

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h2 className="font-semibold text-slate-900">Your resume</h2>
          {resumes === null ? (
            <p className="mt-2 text-sm text-slate-400">Loading…</p>
          ) : active ? (
            <>
              <p className="mt-2 text-sm text-slate-600">
                Active: <span className="font-medium">{active.original_filename}</span>
              </p>
              {candidate ? (
                <div className="mt-3 space-y-2">
                  <div className="flex flex-wrap gap-1">
                    {candidate.profile.domains.map((d) => (
                      <span key={d} className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
                        {d}
                      </span>
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {topSkills.map((s) => (
                      <span key={s.name} className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                        {s.name}
                      </span>
                    ))}
                    {candidate.profile.skills.length > topSkills.length && (
                      <span className="px-1 text-xs text-slate-400">
                        +{candidate.profile.skills.length - topSkills.length} more
                      </span>
                    )}
                  </div>
                </div>
              ) : active.parse_status === 'failed' ? (
                <p className="mt-2 text-sm text-red-600">We couldn't analyse this resume.</p>
              ) : null}
            </>
          ) : (
            <p className="mt-2 text-sm text-slate-600">
              Upload your resume so we can tailor interview questions to you.
            </p>
          )}
          <div className="mt-4 flex gap-4">
            {candidate && (
              <Link
                to={`/resume/${candidate.resume_id}`}
                className="text-sm font-medium text-brand-600 hover:underline"
              >
                Review analysis →
              </Link>
            )}
            <Link to="/resume" className="text-sm font-medium text-brand-600 hover:underline">
              {active ? 'Manage resumes →' : 'Upload resume →'}
            </Link>
          </div>
        </Card>

        <Card>
          <h2 className="font-semibold text-slate-900">Your profile</h2>
          <p className="mt-2 text-sm text-slate-600">
            {profileComplete
              ? `${user.field_of_interest} · ${user.experience_level.replace('_', ' ')} · ${
                  user.preferred_language === 'ur' ? 'Urdu' : 'English'
                }`
              : 'Add your field of interest and experience level for better questions.'}
          </p>
          <Link
            to="/profile"
            className="mt-4 inline-block text-sm font-medium text-brand-600 hover:underline"
          >
            {profileComplete ? 'Edit profile →' : 'Complete profile →'}
          </Link>
        </Card>
      </div>

      <div>
        <h2 className="mb-3 text-sm font-semibold tracking-wide text-slate-500 uppercase">
          Coming soon
        </h2>
        <div className="grid gap-4 md:grid-cols-3">
          {upcoming.map(([title, text, mod]) => (
            <div
              key={title}
              className="rounded-2xl border border-dashed border-slate-300 bg-white/50 p-5"
            >
              <p className="font-medium text-slate-700">{title}</p>
              <p className="mt-1 text-sm text-slate-500">{text}</p>
              <p className="mt-3 text-xs text-slate-400">{mod}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function InterviewCard({ interviews }) {
  const active = interviews?.find((i) => i.status === 'active')
  const done = interviews?.filter((i) => i.status === 'completed').length ?? 0
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-gradient-to-r from-brand-600 to-brand-700 p-6 text-white shadow-sm">
      <div>
        <h2 className="text-lg font-semibold">{active ? 'Continue your interview' : 'Practise a mock interview'}</h2>
        <p className="mt-1 text-sm text-white/80">
          {active
            ? `${active.answered} of ${active.planned} questions answered so far.`
            : 'HR, technical and behavioural questions generated from your resume, in English or Urdu.'}
          {done > 0 && ` · ${done} completed`}
        </p>
      </div>
      <div className="flex gap-2">
        {done > 0 && (
          <Link to="/interviews" className="rounded-lg px-4 py-2 text-sm font-medium text-white/90 hover:bg-white/10">
            History
          </Link>
        )}
        <Link
          to={active ? `/interview/${active.id}` : '/interview/new'}
          className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-brand-700 hover:bg-brand-50"
        >
          {active ? 'Resume →' : 'Start interview →'}
        </Link>
      </div>
    </div>
  )
}
