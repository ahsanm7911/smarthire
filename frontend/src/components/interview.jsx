// Shared bits for the interview pages.
import { AnswerAudio, SpeechMetrics } from '../speech/SpeechUI'
import { VisionMetrics } from '../vision/VisionUI'

export const TYPE_LABEL = { hr: 'HR', technical: 'Technical', behavioural: 'Behavioural', mixed: 'Mixed' }
export const LANG_LABEL = { en: 'English', ur: 'اردو' }

const CATEGORY_STYLE = {
  hr: 'bg-sky-50 text-sky-700',
  technical: 'bg-violet-50 text-violet-700',
  behavioural: 'bg-amber-50 text-amber-700',
}
const DIFF_STYLE = {
  easy: 'bg-green-50 text-green-700',
  medium: 'bg-slate-100 text-slate-700',
  hard: 'bg-red-50 text-red-700',
}

export function Chip({ children, className = '' }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${className}`}>{children}</span>
}

export function QuestionMeta({ q }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {q.is_follow_up ? (
        <Chip className="bg-brand-50 text-brand-700">Follow-up</Chip>
      ) : (
        <Chip className={CATEGORY_STYLE[q.category]}>{TYPE_LABEL[q.category]}</Chip>
      )}
      <Chip className={DIFF_STYLE[q.difficulty]}>{q.difficulty}</Chip>
      {q.domain && <Chip className="bg-slate-50 text-slate-500">{q.domain}</Chip>}
    </div>
  )
}

export const textDir = (language) => (language === 'ur' ? { dir: 'rtl', lang: 'ur' } : { dir: 'ltr', lang: 'en' })

export function StatusChip({ status }) {
  const s = {
    active: ['bg-brand-50 text-brand-700', 'In progress'],
    completed: ['bg-green-100 text-green-700', 'Completed'],
    abandoned: ['bg-slate-100 text-slate-500', 'Abandoned'],
  }[status]
  return <Chip className={s[0]}>{s[1]}</Chip>
}

// Question/answer history. `showAssessment` only after the interview ends (speech metrics likewise arrive only then).
export function Transcript({ questions, language, showAssessment = false, interviewId }) {
  const dir = textDir(language)
  return (
    <ol className="space-y-4">
      {questions.map((q) => (
        <li key={q.idx} className={`rounded-xl border border-slate-200 bg-white p-4 ${q.is_follow_up ? 'ml-6' : ''}`}>
          <QuestionMeta q={q} />
          <p {...dir} className="mt-2 font-medium text-slate-800">
            {q.text}
          </p>
          {q.answer ? (
            q.answer.skipped ? (
              <p className="mt-2 text-sm text-slate-400 italic">Skipped</p>
            ) : (
              <>
                {q.answer.mode === 'voice' && (
                  <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <Chip className="bg-rose-50 text-rose-700">🎤 Spoken · {Math.round(q.answer.speech.duration_s)} s</Chip>
                    {q.answer.speech.edited && <span>Transcript corrected by you</span>}
                  </p>
                )}
                <p dir="auto" className="mt-2 rounded-lg bg-slate-50 p-3 text-sm whitespace-pre-wrap text-slate-700">
                  {q.answer.text}
                </p>
                {q.answer.mode === 'voice' && interviewId && <AnswerAudio interviewId={interviewId} questionIdx={q.idx} />}
                {q.answer.speech?.metrics && <SpeechMetrics m={q.answer.speech.metrics} />}
                {q.answer.vision && <VisionMetrics m={q.answer.vision} />}
              </>
            )
          ) : (
            <p className="mt-2 text-sm text-slate-400 italic">Not answered</p>
          )}
          {showAssessment && q.assessment && (
            <p className="mt-2 text-xs text-slate-500">
              Answer depth signal: {q.assessment.quality}/5{q.assessment.note ? ` · ${q.assessment.note}` : ''}
            </p>
          )}
        </li>
      ))}
    </ol>
  )
}
