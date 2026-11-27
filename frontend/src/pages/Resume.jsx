import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { resumeApi } from '../api/endpoints'
import Spinner from '../components/Spinner'
import { Alert, Button, Card } from '../components/ui'

const MAX_MB = 5
const ACCEPT = ['.pdf', '.docx']

const formatSize = (b) => (b < 1024 * 1024 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`)
const formatDate = (d) =>
  new Date(d).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

function validateFile(file) {
  const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
  if (!ACCEPT.includes(ext)) return 'Only PDF and DOCX files are allowed.'
  if (file.size > MAX_MB * 1024 * 1024) return `File is too large (max ${MAX_MB} MB).`
  if (file.size === 0) return 'The file is empty.'
  return null
}

export default function Resume() {
  const [resumes, setResumes] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState(null)
  const [status, setStatus] = useState({})
  const [busyId, setBusyId] = useState(null)
  const inputRef = useRef(null)

  const load = () =>
    resumeApi
      .list()
      .then(setResumes)
      .catch((err) => {
        setResumes([])
        setStatus({ error: errorMessage(err) })
      })

  useEffect(() => {
    load()
  }, [])

  const handleFile = async (file) => {
    if (!file) return
    const err = validateFile(file)
    if (err) return setStatus({ error: err })

    setStatus({})
    setProgress(0)
    try {
      const r = await resumeApi.upload(file, setProgress)
      setStatus(
        r.parse_status === 'completed'
          ? { success: `"${file.name}" uploaded and analysed. Review the extracted profile below.` }
          : { error: `"${file.name}" was uploaded but couldn't be analysed: ${r.parse_error}` },
      )
      await load()
    } catch (e) {
      setStatus({ error: errorMessage(e) })
    } finally {
      setProgress(null)
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  const onDrop = (e) => {
    e.preventDefault()
    setDragging(false)
    handleFile(e.dataTransfer.files?.[0])
  }

  const onDelete = async (r) => {
    if (!window.confirm(`Delete "${r.original_filename}"?`)) return
    setBusyId(r.id)
    try {
      await resumeApi.remove(r.id)
      setStatus({ success: 'Resume deleted.' })
      await load()
    } catch (e) {
      setStatus({ error: errorMessage(e) })
    } finally {
      setBusyId(null)
    }
  }

  const onDownload = async (r) => {
    setBusyId(r.id)
    try {
      await resumeApi.download(r)
    } catch (e) {
      setStatus({ error: errorMessage(e, 'Download failed.') })
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Your resume</h1>
        <p className="text-slate-500">
          We use your latest resume to personalise interview questions.
        </p>
      </div>

      <Alert>{status.error}</Alert>
      <Alert type="success">{status.success}</Alert>

      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => progress === null && inputRef.current?.click()}
        className={`cursor-pointer rounded-2xl border-2 border-dashed p-10 text-center transition ${
          dragging ? 'border-brand-500 bg-brand-50' : 'border-slate-300 bg-white hover:bg-slate-50'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT.join(',')}
          className="hidden"
          onChange={(e) => handleFile(e.target.files?.[0])}
        />
        {progress !== null ? (
          <div className="mx-auto max-w-xs space-y-2">
            <p className="text-sm font-medium text-slate-700">
              {progress < 100 ? `Uploading… ${progress}%` : 'Analysing your resume…'}
            </p>
            <div className="h-2 overflow-hidden rounded bg-slate-200">
              <div className="h-full bg-brand-600 transition-all" style={{ width: `${progress}%` }} />
            </div>
          </div>
        ) : (
          <>
            <p className="font-medium text-slate-700">Drag & drop your resume here</p>
            <p className="mt-1 text-sm text-slate-500">
              or <span className="text-brand-600">browse files</span>: PDF or DOCX, up to {MAX_MB}{' '}
              MB
            </p>
          </>
        )}
      </div>

      <Card className="p-0">
        <div className="border-b border-slate-100 px-6 py-4">
          <h2 className="font-semibold text-slate-900">Uploaded resumes</h2>
        </div>
        {resumes === null ? (
          <div className="flex justify-center p-8">
            <Spinner />
          </div>
        ) : resumes.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">No resumes uploaded yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {resumes.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-3 px-6 py-4">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs font-bold text-slate-500 uppercase">
                  {r.original_filename.split('.').pop()}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-800">
                    {r.original_filename}
                    {r.is_active && (
                      <span className="ml-2 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-700">
                        Active
                      </span>
                    )}
                  </p>
                  <p className="text-xs text-slate-500">
                    {formatSize(r.size)} · {formatDate(r.uploaded_at)} · <StatusBadge resume={r} />
                  </p>
                  {r.parse_status === 'failed' && r.parse_error && (
                    <p className="mt-1 text-xs text-red-600">{r.parse_error}</p>
                  )}
                </div>
                <div className="flex gap-2">
                  <Link
                    to={`/resume/${r.id}`}
                    className="inline-flex items-center rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700"
                  >
                    {{ completed: 'View analysis', failed: 'Details' }[r.parse_status] ?? 'Analyse'}
                  </Link>
                  <Button variant="secondary" disabled={busyId === r.id} onClick={() => onDownload(r)}>
                    Download
                  </Button>
                  <Button variant="danger" disabled={busyId === r.id} onClick={() => onDelete(r)}>
                    Delete
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}

function StatusBadge({ resume }) {
  const styles = {
    completed: ['bg-green-100 text-green-700', resume.profile_edited ? 'Analysed · edited' : 'Analysed'],
    failed: ['bg-red-100 text-red-700', 'Analysis failed'],
    pending: ['bg-slate-100 text-slate-600', 'Not analysed'],
  }
  const [cls, label] = styles[resume.parse_status] ?? styles.pending
  return <span className={`rounded-full px-2 py-0.5 font-medium ${cls}`}>{label}</span>
}
