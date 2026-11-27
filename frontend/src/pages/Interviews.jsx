import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { interviewApi } from '../api/endpoints'
import Spinner from '../components/Spinner'
import { Alert, Card } from '../components/ui'
import { LANG_LABEL, StatusChip, TYPE_LABEL } from '../components/interview'

const fmt = (d) => new Date(d).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export default function Interviews() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [deleting, setDeleting] = useState(null)

  const remove = async (s) => {
    if (!window.confirm('Delete this interview and its recordings? This cannot be undone.')) return
    setDeleting(s.id)
    setError(null)
    try {
      await interviewApi.remove(s.id)
      setItems((list) => list.filter((x) => x.id !== s.id))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setDeleting(null)
    }
  }

  useEffect(() => {
    interviewApi
      .list()
      .then(setItems)
      .catch((e) => {
        setItems([])
        setError(errorMessage(e))
      })
  }, [])

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Interviews</h1>
          <p className="text-slate-500">Your mock interview history.</p>
        </div>
        <Link to="/interview/new" className="inline-flex items-center rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700">
          New interview
        </Link>
      </div>
      <Alert>{error}</Alert>
      <Alert type="info">Scores and personalised feedback reports will appear here once the evaluation modules are added.</Alert>

      <Card className="p-0">
        {items === null ? (
          <div className="flex justify-center p-8">
            <Spinner />
          </div>
        ) : items.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">
            No interviews yet.{' '}
            <Link to="/interview/new" className="text-brand-600 hover:underline">Start your first one</Link>.
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {items.map((s) => (
              <li key={s.id} className="flex items-center hover:bg-slate-50">
                <Link to={`/interview/${s.id}`} className="flex min-w-0 flex-1 flex-wrap items-center gap-3 py-4 pl-6">
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 font-medium text-slate-800">
                      {TYPE_LABEL[s.config.type]} interview <StatusChip status={s.status} />
                    </p>
                    <p className="text-xs text-slate-500">
                      {fmt(s.created_at)} · {LANG_LABEL[s.config.language]} · {s.answered}/{s.planned} answered
                    </p>
                  </div>
                  <span className="text-sm font-medium text-brand-600">{s.status === 'active' ? 'Continue →' : 'View →'}</span>
                </Link>
                <button
                  type="button"
                  onClick={() => remove(s)}
                  disabled={deleting === s.id}
                  className="mx-3 rounded-lg px-2 py-1 text-xs font-medium text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                  aria-label="Delete interview"
                >
                  {deleting === s.id ? 'Deleting…' : 'Delete'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
