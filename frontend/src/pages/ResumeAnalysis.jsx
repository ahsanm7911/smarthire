import { useEffect, useId, useMemo, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { resumeApi } from '../api/endpoints'
import Spinner from '../components/Spinner'
import { Alert, Button, Card } from '../components/ui'

// Dates are stored as "YYYY" or "YYYY-MM"
const DATE_RE = /^(19|20)\d{2}(-(0[1-9]|1[0-2]))?$/

const EMPTY = {
  education: { degree: '', field: null, institution: null, start: null, end: null, grade: null },
  experience: { title: '', company: null, location: null, start: null, end: null, is_current: false, highlights: [] },
  projects: { name: '', year: null, description: null, technologies: [] },
  certifications: { name: '', issuer: null, year: null },
  languages: { name: '', proficiency: null },
}

const SECTIONS = {
  education: {
    title: 'Education',
    heading: (e) => e.degree || 'New education entry',
    fields: [
      ['degree', 'Degree', { required: true }],
      ['field', 'Field of study'],
      ['institution', 'Institution'],
      ['start', 'Start (YYYY or YYYY-MM)', { date: true }],
      ['end', 'End (YYYY or YYYY-MM)', { date: true }],
      ['grade', 'CGPA / grade'],
    ],
  },
  experience: {
    title: 'Experience',
    heading: (e) => [e.title, e.company].filter(Boolean).join(' · ') || 'New position',
    fields: [
      ['title', 'Job title'],
      ['company', 'Company'],
      ['location', 'Location'],
      ['start', 'Start (YYYY-MM)', { date: true }],
      ['end', 'End (YYYY-MM)', { date: true }],
      ['is_current', 'I currently work here', { checkbox: true }],
      ['highlights', 'Highlights (one per line)', { lines: true }],
    ],
  },
  projects: {
    title: 'Projects',
    heading: (e) => e.name || 'New project',
    fields: [
      ['name', 'Project name', { required: true }],
      ['year', 'Year', { date: true }],
      ['description', 'Description', { textarea: true }],
      ['technologies', 'Technologies (comma separated)', { list: true }],
    ],
  },
  certifications: {
    title: 'Certifications',
    heading: (e) => e.name || 'New certification',
    fields: [
      ['name', 'Certification', { required: true }],
      ['issuer', 'Issuer'],
      ['year', 'Year', { date: true }],
    ],
  },
  languages: {
    title: 'Languages',
    heading: (e) => [e.name, e.proficiency].filter(Boolean).join(' · ') || 'New language',
    fields: [
      ['name', 'Language', { required: true }],
      ['proficiency', 'Proficiency'],
    ],
  },
}

const fmtDate = (d) => {
  if (!d) return ''
  const [y, m] = d.split('-')
  return m ? new Date(+y, +m - 1).toLocaleString(undefined, { month: 'short', year: 'numeric' }) : y
}
const fmtRange = (s, e, current) =>
  [fmtDate(s), current ? 'Present' : fmtDate(e)].filter(Boolean).join(' – ')
const fmtMonths = (m) => {
  if (!m) return 'No work experience found'
  const y = Math.floor(m / 12)
  const r = m % 12
  return [y && `${y} yr${y > 1 ? 's' : ''}`, r && `${r} mo`].filter(Boolean).join(' ')
}

function validate(profile) {
  const errors = []
  for (const [key, cfg] of Object.entries(SECTIONS)) {
    profile[key].forEach((item, i) => {
      for (const [f, label, opts = {}] of cfg.fields) {
        if (opts.required && !String(item[f] ?? '').trim())
          errors.push(`${cfg.title} #${i + 1}: ${label} is required.`)
        if (opts.date && item[f] && !DATE_RE.test(item[f]))
          errors.push(`${cfg.title} #${i + 1}: ${label.split(' (')[0]} must look like 2024 or 2024-06.`)
      }
    })
  }
  return errors
}

// ----------------------------------------------------------------------------- skills

function SkillsEditor({ skills, onChange, taxonomy }) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const have = useMemo(() => new Set(skills.map((s) => s.name.toLowerCase())), [skills])

  const suggestions = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return []
    return taxonomy
      .filter((t) => !have.has(t.name.toLowerCase()) && t.name.toLowerCase().includes(q))
      .sort((a, b) => a.name.toLowerCase().indexOf(q) - b.name.toLowerCase().indexOf(q))
      .slice(0, 8)
  }, [query, taxonomy, have])

  const add = (name, category) => {
    const clean = name.trim()
    if (!clean || have.has(clean.toLowerCase()) || skills.length >= 200) return
    const known = taxonomy.find((t) => t.name.toLowerCase() === clean.toLowerCase())
    onChange([
      ...skills,
      { name: known?.name ?? clean, category: known?.category ?? category ?? 'Other', sections: [], mentions: 0, source: 'user' },
    ])
    setQuery('')
    setOpen(false)
  }

  const grouped = useMemo(() => {
    const g = {}
    for (const s of skills) (g[s.category || 'Other'] ??= []).push(s)
    return Object.entries(g).sort(([a], [b]) => (a === 'Other') - (b === 'Other') || a.localeCompare(b))
  }, [skills])

  return (
    <div className="space-y-4">
      <div className="relative max-w-sm">
        <input
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              suggestions[0] ? add(suggestions[0].name) : add(query)
            }
          }}
          maxLength={200}
          placeholder="Add a skill, e.g. Docker"
          aria-label="Add a skill"
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none"
        />
        {open && query.trim() && (
          <ul className="absolute z-10 mt-1 w-full overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
            {suggestions.map((s) => (
              <li key={s.name}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => add(s.name)}
                  className="flex w-full justify-between px-3 py-2 text-left text-sm hover:bg-slate-50"
                >
                  <span>{s.name}</span>
                  <span className="text-xs text-slate-400">{s.category}</span>
                </button>
              </li>
            ))}
            {!suggestions.some((s) => s.name.toLowerCase() === query.trim().toLowerCase()) && (
              <li>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => add(query)}
                  className="w-full px-3 py-2 text-left text-sm text-brand-600 hover:bg-slate-50"
                >
                  Add “{query.trim()}”
                </button>
              </li>
            )}
          </ul>
        )}
      </div>

      {skills.length === 0 && <p className="text-sm text-slate-500">No skills yet. Add some above.</p>}
      {grouped.map(([cat, items]) => (
        <div key={cat}>
          <p className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">{cat}</p>
          <div className="flex flex-wrap gap-2">
            {items.map((s) => {
              const used = s.sections?.some((x) => x === 'experience' || x === 'projects')
              return (
                <span
                  key={s.name}
                  title={
                    s.source === 'user'
                      ? 'Added by you'
                      : `Found in: ${s.sections?.join(', ') || 'resume'}${s.mentions ? ` (${s.mentions}×)` : ''}`
                  }
                  className={`inline-flex items-center gap-1 rounded-full border py-1 pr-1 pl-3 text-sm ${
                    used ? 'border-brand-200 bg-brand-50 text-brand-800' : 'border-slate-200 bg-slate-50 text-slate-700'
                  }`}
                >
                  {s.name}
                  {used && <span className="text-[10px] text-brand-500" aria-label="used in experience or projects">●</span>}
                  <button
                    type="button"
                    onClick={() => onChange(skills.filter((x) => x !== s))}
                    aria-label={`Remove ${s.name}`}
                    className="grid h-5 w-5 place-items-center rounded-full text-slate-400 hover:bg-white hover:text-red-600"
                  >
                    ×
                  </button>
                </span>
              )
            })}
          </div>
        </div>
      ))}
      <p className="text-xs text-slate-400">
        <span className="text-brand-500">●</span> backed by your experience or projects. These skills get deeper interview questions.
      </p>
    </div>
  )
}

// ----------------------------------------------------------------------------- list sections

const inputCls =
  'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none'

function ItemEditor({ item, fields, onChange }) {
  const uid = useId()
  const set = (k, v) => onChange({ ...item, [k]: v })
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {fields.map(([key, label, opts = {}]) => {
        const id = `${uid}-${key}`
        if (opts.checkbox)
          return (
            <label key={key} className="flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
              <input
                type="checkbox"
                checked={!!item[key]}
                onChange={(e) => onChange({ ...item, [key]: e.target.checked, ...(e.target.checked ? { end: null } : {}) })}
              />
              {label}
            </label>
          )
        const wide = opts.textarea || opts.lines || opts.list
        const value = opts.lines ? (item[key] || []).join('\n') : opts.list ? (item[key] || []).join(', ') : (item[key] ?? '')
        const update = (v) =>
          set(
            key,
            opts.lines
              ? v.split('\n').map((x) => x.slice(0, 500)).slice(0, 20)
              : opts.list
                ? v.split(',').map((x) => x.trimStart()).slice(0, 30)
                : v === '' && !opts.required
                  ? null
                  : v,
          )
        return (
          <div key={key} className={`space-y-1 ${wide ? 'sm:col-span-2' : ''}`}>
            <label htmlFor={id} className="block text-xs font-medium text-slate-600">
              {label}
            </label>
            {opts.textarea || opts.lines ? (
              <textarea id={id} rows={opts.lines ? 4 : 3} value={value} onChange={(e) => update(e.target.value)} className={inputCls} />
            ) : (
              <input
                id={id}
                value={value}
                disabled={key === 'end' && item.is_current}
                maxLength={opts.date ? 7 : 200}
                placeholder={opts.date ? '2024-06' : ''}
                onChange={(e) => update(e.target.value)}
                className={`${inputCls} disabled:bg-slate-100`}
              />
            )}
          </div>
        )
      })}
    </div>
  )
}

function ItemSummary({ section, item }) {
  if (section === 'education')
    return (
      <p className="text-sm text-slate-600">
        {[item.institution, fmtRange(item.start, item.end), item.grade && `Grade: ${item.grade}`].filter(Boolean).join(' · ')}
      </p>
    )
  if (section === 'experience')
    return (
      <>
        <p className="text-sm text-slate-600">{[item.location, fmtRange(item.start, item.end, item.is_current)].filter(Boolean).join(' · ')}</p>
        {item.highlights?.length > 0 && (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">
            {item.highlights.filter(Boolean).map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        )}
      </>
    )
  if (section === 'projects')
    return (
      <>
        {item.year && <p className="text-sm text-slate-500">{fmtDate(item.year)}</p>}
        {item.description && <p className="mt-1 text-sm text-slate-600">{item.description}</p>}
        {item.technologies?.filter(Boolean).length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {item.technologies.filter(Boolean).map((t) => (
              <span key={t} className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                {t}
              </span>
            ))}
          </div>
        )}
      </>
    )
  if (section === 'certifications')
    return <p className="text-sm text-slate-600">{[item.issuer, item.year && fmtDate(item.year)].filter(Boolean).join(' · ')}</p>
  return null
}

function ListSection({ section, items, onChange }) {
  const cfg = SECTIONS[section]
  const [editing, setEditing] = useState(null)
  const update = (i, v) => onChange(items.map((x, j) => (j === i ? v : x)))
  const remove = (i) => {
    onChange(items.filter((_, j) => j !== i))
    setEditing(null)
  }
  const add = () => {
    onChange([...items, { ...EMPTY[section] }])
    setEditing(items.length)
  }
  return (
    <Card>
      <div className="mb-4 flex items-center justify-between">
        <h2 className="font-semibold text-slate-900">
          {cfg.title} <span className="font-normal text-slate-400">({items.length})</span>
        </h2>
        <Button variant="ghost" onClick={add}>
          + Add
        </Button>
      </div>
      {items.length === 0 && <p className="text-sm text-slate-500">Nothing found. Add an entry if your resume has one.</p>}
      <ul className="space-y-3">
        {items.map((item, i) => (
          <li key={i} className="rounded-xl border border-slate-200 p-4">
            <div className="flex items-start justify-between gap-3">
              <p className="font-medium text-slate-800">{cfg.heading(item)}</p>
              <div className="flex shrink-0 gap-1">
                <Button variant="ghost" className="px-2 py-1" onClick={() => setEditing(editing === i ? null : i)}>
                  {editing === i ? 'Done' : 'Edit'}
                </Button>
                <Button variant="ghost" className="px-2 py-1 text-red-600" onClick={() => remove(i)}>
                  Delete
                </Button>
              </div>
            </div>
            {editing === i ? (
              <div className="mt-3">
                <ItemEditor item={item} fields={cfg.fields} onChange={(v) => update(i, v)} />
              </div>
            ) : (
              <div className="mt-1">
                <ItemSummary section={section} item={item} />
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}

// ----------------------------------------------------------------------------- page

// Strip blanks the editors leave behind before saving.
function clean(profile) {
  const trimList = (xs) => (xs || []).map((x) => x.trim()).filter(Boolean)
  return {
    ...profile,
    experience: profile.experience.map((e) => ({ ...e, highlights: trimList(e.highlights) })),
    projects: profile.projects.map((p) => ({ ...p, technologies: trimList(p.technologies) })),
  }
}

export default function ResumeAnalysis() {
  const { id } = useParams()
  const [data, setData] = useState(null)
  const [draft, setDraft] = useState(null)
  const [taxonomy, setTaxonomy] = useState([])
  const [status, setStatus] = useState({})
  const [busy, setBusy] = useState(null)
  const [loadError, setLoadError] = useState(null)

  const accept = (d) => {
    setData(d)
    setDraft(d.profile ? structuredClone(d.profile) : null)
  }

  useEffect(() => {
    resumeApi.getProfile(id).then(accept).catch((e) => setLoadError(errorMessage(e)))
    resumeApi.skillsTaxonomy().then(setTaxonomy).catch(() => {})
  }, [id])

  const dirty = useMemo(
    () => !!(data?.profile && draft && JSON.stringify(data.profile) !== JSON.stringify(draft)),
    [data, draft],
  )

  // Warn before leaving with unsaved changes (in-app navigation and tab close).
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname)
  useEffect(() => {
    if (blocker.state === 'blocked') {
      if (window.confirm('You have unsaved changes. Leave anyway?')) blocker.proceed()
      else blocker.reset()
    }
  }, [blocker])
  useEffect(() => {
    if (!dirty) return
    const h = (e) => e.preventDefault()
    window.addEventListener('beforeunload', h)
    return () => window.removeEventListener('beforeunload', h)
  }, [dirty])

  const run = async (name, fn, success) => {
    setBusy(name)
    setStatus({})
    try {
      accept(await fn())
      setStatus({ success })
    } catch (e) {
      setStatus({ error: errorMessage(e) })
    } finally {
      setBusy(null)
    }
  }

  const save = () => {
    const errors = validate(draft)
    if (errors.length) return setStatus({ error: errors.slice(0, 3).join(' ') })
    run('save', () => resumeApi.updateProfile(id, clean(draft)), 'Your changes are saved. Interviews will use this profile.')
  }
  const reanalyse = () =>
    run('reparse', () => resumeApi.reparse(id, false), 'Resume analysed again. Your edits were kept.')
  const reset = () => {
    if (!window.confirm('Replace your edits with what the parser extracted? This cannot be undone.')) return
    run('reset', () => resumeApi.reparse(id, true), 'Profile reset to the parser output.')
  }

  if (loadError)
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Alert>{loadError}</Alert>
        <Link to="/resume" className="text-sm text-brand-600 hover:underline">
          ← Back to resumes
        </Link>
      </div>
    )
  if (!data)
    return (
      <div className="flex justify-center p-12">
        <Spinner />
      </div>
    )

  const { resume } = data
  const meta = data.parsed_profile?.meta
  const set = (k) => (v) => setDraft((d) => ({ ...d, [k]: v }))

  return (
    <div className="mx-auto max-w-4xl space-y-6 pb-24">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <Link to="/resume" className="text-sm text-brand-600 hover:underline">
            ← Resumes
          </Link>
          <h1 className="mt-1 text-2xl font-bold text-slate-900">Resume analysis</h1>
          <p className="truncate text-slate-500">
            {resume.original_filename}
            {resume.profile_edited && <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-700">Edited by you</span>}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" loading={busy === 'reparse'} disabled={!!busy || dirty} onClick={reanalyse}
            title={dirty ? 'Save or discard your changes first' : ''}>
            Re-analyse
          </Button>
          {resume.profile_edited && (
            <Button variant="danger" loading={busy === 'reset'} disabled={!!busy} onClick={reset}>
              Reset to parser output
            </Button>
          )}
        </div>
      </div>

      <Alert>{status.error}</Alert>
      <Alert type="success">{status.success}</Alert>

      {resume.parse_status !== 'completed' || !draft ? (
        <Card>
          {resume.parse_status === 'pending' ? (
            <>
              <h2 className="font-semibold text-slate-900">This resume hasn't been analysed yet</h2>
              <p className="mt-2 text-sm text-slate-600">
                It was uploaded before resume analysis was available. Analyse it now to extract your skills and experience.
              </p>
              <Button className="mt-4" loading={busy === 'reparse'} onClick={reanalyse}>
                Analyse now
              </Button>
            </>
          ) : (
            <>
              <h2 className="font-semibold text-slate-900">We couldn't analyse this resume</h2>
              <p className="mt-2 text-sm text-slate-600">{resume.parse_error}</p>
              <p className="mt-2 text-sm text-slate-500">
                Try uploading a text-based PDF or a DOCX file (exported from Word or Google Docs, not a scan).
              </p>
            </>
          )}
        </Card>
      ) : (
        <>
          {meta?.warnings?.length > 0 && (
            <Alert type="info">
              {meta.warnings.map((w) => (
                <p key={w}>{w}</p>
              ))}
            </Alert>
          )}

          <Card>
            <div className="grid gap-6 md:grid-cols-[1fr_auto]">
              <div className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  {[['name', 'Name'], ['email', 'Email'], ['phone', 'Phone'], ['location', 'Location']].map(([k, label]) => (
                    <div key={k} className="space-y-1">
                      <label htmlFor={`c-${k}`} className="block text-xs font-medium text-slate-600">{label}</label>
                      <input
                        id={`c-${k}`}
                        value={draft.contact[k] ?? ''}
                        maxLength={200}
                        onChange={(e) => set('contact')({ ...draft.contact, [k]: e.target.value || null })}
                        className={inputCls}
                      />
                    </div>
                  ))}
                </div>
                {draft.contact.links?.length > 0 && (
                  <p className="text-sm break-all text-slate-500">{draft.contact.links.join(' · ')}</p>
                )}
                <div className="space-y-1">
                  <label htmlFor="summary" className="block text-xs font-medium text-slate-600">Summary</label>
                  <textarea
                    id="summary"
                    rows={3}
                    maxLength={3000}
                    value={draft.summary ?? ''}
                    onChange={(e) => set('summary')(e.target.value || null)}
                    className={inputCls}
                  />
                </div>
              </div>
              <div className="space-y-4 md:w-56">
                <div>
                  <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Experience</p>
                  <p className="mt-1 text-lg font-semibold text-slate-900">{fmtMonths(data.profile.total_experience_months)}</p>
                </div>
                <div>
                  <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Domains</p>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {data.profile.domains.length ? (
                      data.profile.domains.map((d) => (
                        <span key={d} className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">{d}</span>
                      ))
                    ) : (
                      <span className="text-sm text-slate-400">None detected</span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-400">Updated from your skills when you save.</p>
                </div>
              </div>
            </div>
          </Card>

          <Card>
            <h2 className="mb-4 font-semibold text-slate-900">
              Skills <span className="font-normal text-slate-400">({draft.skills.length})</span>
            </h2>
            <SkillsEditor skills={draft.skills} onChange={set('skills')} taxonomy={taxonomy} />
          </Card>

          {Object.keys(SECTIONS).map((k) => (
            <ListSection key={k} section={k} items={draft[k]} onChange={set(k)} />
          ))}

          {meta && (
            <p className="text-xs text-slate-400">
              Parser v{meta.parser_version} · sections found: {meta.sections_found.join(', ') || 'none'}
              {!meta.ner_enabled && ' · NER model not installed (rule-based only)'}
            </p>
          )}
        </>
      )}

      {dirty && (
        <div className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-200 bg-white/95 backdrop-blur">
          <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3">
            <p className="text-sm text-slate-600">You have unsaved changes.</p>
            <div className="flex gap-2">
              <Button variant="secondary" disabled={!!busy} onClick={() => setDraft(structuredClone(data.profile))}>
                Discard
              </Button>
              <Button loading={busy === 'save'} onClick={save}>
                Save changes
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
