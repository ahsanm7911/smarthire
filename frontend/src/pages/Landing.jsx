import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

const features = [
  ['Resume-based questions', 'Upload your CV and get HR, technical and behavioural questions tailored to you.'],
  ['Voice interview', 'Answer out loud. Speech is transcribed and checked for fluency and filler words.'],
  ['Facial & confidence analysis', 'Webcam-based emotion, eye-contact and stress signals feed a confidence score.'],
  ['Actionable reports', 'Get a detailed report with strengths, weaknesses and an improvement plan.'],
  ['English & Urdu', 'Practise in the language you are most comfortable with.'],
  ['Track progress', 'Review past sessions and watch your scores improve over time.'],
]

export default function Landing() {
  const { user } = useAuth()
  return (
    <div className="space-y-16 py-8">
      <section className="mx-auto max-w-3xl text-center">
        <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
          AI Interview Simulator
        </span>
        <h1 className="mt-4 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
          Walk into your next interview prepared.
        </h1>
        <p className="mt-4 text-lg text-slate-600">
          SmartHire runs realistic mock interviews, analyses how you answer and how you come across,
          and gives you personalised feedback.
        </p>
        <div className="mt-8 flex justify-center gap-3">
          <Link
            to={user ? '/dashboard' : '/register'}
            className="rounded-lg bg-brand-600 px-6 py-3 font-medium text-white hover:bg-brand-700"
          >
            {user ? 'Go to dashboard' : 'Create free account'}
          </Link>
          {!user && (
            <Link
              to="/login"
              className="rounded-lg border border-slate-300 bg-white px-6 py-3 font-medium text-slate-700 hover:bg-slate-50"
            >
              Log in
            </Link>
          )}
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {features.map(([title, text]) => (
          <div key={title} className="rounded-2xl border border-slate-200 bg-white p-5">
            <h3 className="font-semibold text-slate-900">{title}</h3>
            <p className="mt-1 text-sm text-slate-600">{text}</p>
          </div>
        ))}
      </section>
    </div>
  )
}
