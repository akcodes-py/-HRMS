import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/axios'
import { recruitingApi } from '../api/recruitingApi'
import Icon from '../components/Icon'
import { Alert, Modal, Spinner } from '../components/ui'
import { classNames } from '../lib/format'

const RECOMMENDATION_TONES = {
  STRONG_FIT: 'bg-emerald-500/15 text-emerald-300 ring-emerald-400/30',
  MODERATE_FIT: 'bg-amber-500/15 text-amber-300 ring-amber-400/30',
  LOW_FIT: 'bg-rose-500/15 text-rose-300 ring-rose-400/30',
}

function FitRing({ score }) {
  const radius = 52
  const circumference = 2 * Math.PI * radius
  const offset = circumference - (Math.max(0, Math.min(100, score)) / 100) * circumference
  const stroke = score >= 70 ? '#34d399' : score >= 40 ? '#fbbf24' : '#fb7185'
  return (
    <div className="relative h-36 w-36">
      <svg viewBox="0 0 128 128" className="h-36 w-36 -rotate-90">
        <circle cx="64" cy="64" r={radius} fill="none" stroke="#1e293b" strokeWidth="10" />
        <circle
          cx="64"
          cy="64"
          r={radius}
          fill="none"
          stroke={stroke}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-4xl font-extrabold text-white">{score}</span>
        <span className="text-[11px] font-semibold uppercase tracking-widest text-slate-400">Fit score</span>
      </div>
    </div>
  )
}

function toLocalDateTimeInput(date) {
  const pad = (value) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function SkillChips({ title, skills, tone }) {
  return (
    <div>
      <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">{title}</p>
      {skills?.length ? (
        <div className="flex flex-wrap gap-1.5">
          {skills.map((skill) => (
            <span key={skill} className={classNames('rounded-full px-2.5 py-1 text-xs font-medium ring-1', tone)}>
              {skill}
            </span>
          ))}
        </div>
      ) : (
        <p className="text-sm text-slate-500">None detected</p>
      )}
    </div>
  )
}

export default function RecruitingCopilot() {
  const [jd, setJd] = useState('')
  const [resume, setResume] = useState('')
  const [candidateName, setCandidateName] = useState('')
  const [result, setResult] = useState(null)
  const [history, setHistory] = useState([])
  const [screening, setScreening] = useState(false)
  const [error, setError] = useState('')
  const [inviteOpen, setInviteOpen] = useState(false)
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteWhen, setInviteWhen] = useState('')
  const [inviteBusy, setInviteBusy] = useState(false)
  const [inviteError, setInviteError] = useState('')
  const [inviteResult, setInviteResult] = useState(null)
  const [copied, setCopied] = useState(false)

  const openInvite = () => {
    setInviteEmail('')
    setInviteWhen(toLocalDateTimeInput(new Date(Date.now() + 4 * 3600 * 1000)))
    setInviteError('')
    setInviteResult(null)
    setCopied(false)
    setInviteOpen(true)
  }

  const sendInvite = async () => {
    if (!result?.id) return
    setInviteBusy(true)
    setInviteError('')
    try {
      const data = await recruitingApi.aiInterviewLink({
        screening_id: result.id,
        candidate_email: inviteEmail,
        scheduled_at: new Date(inviteWhen).toISOString(),
      })
      setInviteResult(data)
    } catch (err) {
      setInviteError(errorMessage(err, 'Could not send the interview link.'))
    } finally {
      setInviteBusy(false)
    }
  }

  const copyInvite = async () => {
    try {
      await navigator.clipboard.writeText(inviteResult.link)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  const loadHistory = useCallback(async () => {
    try {
      const data = await recruitingApi.screenList()
      const list = Array.isArray(data) ? data : data.results || []
      setHistory(list)
      if (list.length) {
        setResult((current) => current || list[0])
      }
    } catch {
      setHistory([])
    }
  }, [])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  const onFile = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    setError('')
    try {
      const form = new FormData()
      form.append('resume_file', file)
      form.append('job_description', jd || 'General role')
      form.append('candidate_name', candidateName)
      const data = await recruitingApi.screenCreate(form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setResult(data)
      loadHistory()
    } catch (err) {
      setError(errorMessage(err, 'Screening failed.'))
    }
  }

  const onScreen = async () => {
    if (!jd.trim() || !resume.trim()) {
      setError('Paste both the job description and the resume text.')
      return
    }
    setScreening(true)
    setError('')
    try {
      const data = await recruitingApi.screenCreate({
        job_description: jd,
        resume_text: resume,
        candidate_name: candidateName,
      })
      setResult(data)
      loadHistory()
    } catch (err) {
      setError(errorMessage(err, 'Screening failed.'))
    } finally {
      setScreening(false)
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="flex items-center gap-2.5 text-xl font-bold text-slate-900">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-md shadow-indigo-500/25">
            <Icon name="sparkles" className="h-5 w-5" />
          </span>
          Recruiting Copilot
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Resume-to-JD screening with evidence quotes and interview questions. HR and Admin only — candidate PII is masked before scoring.
        </p>
      </div>

      {error && <Alert tone="rose">{error}</Alert>}

      <div className="grid gap-4 xl:grid-cols-2">
        <section className="rounded-2xl bg-slate-900 p-5 text-slate-200 shadow-sm">
          <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-400" htmlFor="rc-name">
            Candidate name (optional)
          </label>
          <input
            id="rc-name"
            value={candidateName}
            onChange={(e) => setCandidateName(e.target.value)}
            placeholder="e.g. Asha Verma"
            className="input mb-4 border-slate-700 bg-slate-800 text-slate-100 placeholder:text-slate-500"
          />
          <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-400" htmlFor="rc-jd">
            Job description
          </label>
          <textarea
            id="rc-jd"
            value={jd}
            onChange={(e) => setJd(e.target.value)}
            rows={7}
            placeholder="Paste the job description — skills, experience, responsibilities…"
            className="input mb-4 resize-y border-slate-700 bg-slate-800 text-slate-100 placeholder:text-slate-500"
          />
          <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-400" htmlFor="rc-resume">
            Resume text
          </label>
          <textarea
            id="rc-resume"
            value={resume}
            onChange={(e) => setResume(e.target.value)}
            rows={9}
            placeholder="Paste the resume text here, or upload a PDF below…"
            className="input mb-4 resize-y border-slate-700 bg-slate-800 text-slate-100 placeholder:text-slate-500"
          />
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={onScreen} disabled={screening} className="btn-primary disabled:opacity-50">
              {screening ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="sparkles" className="h-4 w-4" />}
              Screen candidate
            </button>
            <label className="btn-secondary cursor-pointer">
              <Icon name="upload" className="h-4 w-4" /> Upload resume PDF
              <input type="file" accept=".pdf,.txt,.md" className="hidden" onChange={onFile} />
            </label>
          </div>
        </section>

        <section className="rounded-2xl bg-slate-900 p-5 text-slate-200 shadow-sm">
          {result ? (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center gap-5">
                <FitRing score={result.fit_score} />
                <div>
                  <p className="text-lg font-bold text-white">{result.candidate_name || 'Candidate'}</p>
                  <span
                    className={classNames(
                      'mt-2 inline-flex rounded-full px-3 py-1 text-xs font-bold ring-1',
                      RECOMMENDATION_TONES[result.recommendation] || RECOMMENDATION_TONES.LOW_FIT,
                    )}
                  >
                    {result.recommendation?.replaceAll('_', ' ')}
                  </span>
                </div>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <SkillChips title="Matched skills" skills={result.matched_skills} tone="bg-emerald-500/15 text-emerald-300 ring-emerald-400/30" />
                <SkillChips title="Missing skills" skills={result.missing_skills} tone="bg-rose-500/15 text-rose-300 ring-rose-400/30" />
              </div>
              {result.evidence_quotes?.length > 0 && (
                <div>
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Evidence from resume</p>
                  <ul className="space-y-1.5">
                    {result.evidence_quotes.map((quote) => (
                      <li key={quote} className="rounded-lg bg-slate-800 px-3 py-2 text-sm italic leading-relaxed text-slate-300">
                        “{quote}”
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {result.interview_questions?.length > 0 && (
                <div>
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Suggested interview questions</p>
                  <ol className="list-decimal space-y-1.5 pl-5 text-sm leading-relaxed text-slate-200">
                    {result.interview_questions.map((question) => (
                      <li key={question}>{question}</li>
                    ))}
                  </ol>
                </div>
              )}
              <div className="flex flex-wrap items-center gap-3 border-t border-slate-800 pt-4">
                <button type="button" onClick={openInvite} className="btn-primary btn-sm">
                  <Icon name="mail" className="h-4 w-4" /> Send AI interview link
                </button>
                <p className="text-xs text-slate-400">
                  Emails a private link: opens at the scheduled time, 30 minutes only.
                </p>
              </div>
            </div>
          ) : (
            <div className="flex h-full min-h-[320px] flex-col items-center justify-center text-center">
              <Icon name="briefcase" className="mb-3 h-10 w-10 text-slate-600" />
              <p className="max-w-sm text-sm leading-relaxed text-slate-400">
                Paste a job description and a resume, then screen the candidate. The fit score, skill gaps, evidence quotes and interview questions will appear here.
              </p>
            </div>
          )}
        </section>
      </div>

      {history.length > 0 && (
        <section className="card p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-800">Recent screenings</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead>
                <tr>
                  <th className="th">Candidate</th>
                  <th className="th">Fit score</th>
                  <th className="th">Recommendation</th>
                  <th className="th">Matched</th>
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.id} className="table-row cursor-pointer" onClick={() => setResult(item)}>
                    <td className="td text-sm font-medium text-slate-800">{item.candidate_name || 'Candidate'}</td>
                    <td className="td text-sm font-bold text-slate-800">{item.fit_score}</td>
                    <td className="td">
                      <span className={classNames('rounded-full px-2 py-0.5 text-[11px] font-bold ring-1', RECOMMENDATION_TONES[item.recommendation] || RECOMMENDATION_TONES.LOW_FIT)}>
                        {item.recommendation?.replaceAll('_', ' ')}
                      </span>
                    </td>
                    <td className="td text-xs text-slate-500">{(item.matched_skills || []).join(', ') || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Send the AI interview link?"
        description="The candidate receives a private link by email. It opens exactly at the scheduled time and closes after 30 minutes."
        footer={
          inviteResult ? (
            <button type="button" className="btn-secondary" onClick={() => setInviteOpen(false)}>
              Close
            </button>
          ) : (
            <>
              <button type="button" className="btn-secondary" onClick={() => setInviteOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                onClick={sendInvite}
                disabled={inviteBusy || !inviteEmail.trim() || !inviteWhen}
                className="btn-primary disabled:opacity-50"
              >
                {inviteBusy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="send" className="h-4 w-4" />}
                Send link
              </button>
            </>
          )
        }
      >
        {inviteResult ? (
          <div className="space-y-3">
            <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-700 ring-1 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/30">
              Email sent to <strong>{inviteResult.candidate_email}</strong>. Interview opens{' '}
              {new Date(inviteResult.scheduled_at).toLocaleString()} and closes 30 minutes later.
            </p>
            <div className="flex items-center gap-2">
              <input readOnly value={inviteResult.link} className="input font-mono text-xs" />
              <button type="button" onClick={copyInvite} className="btn-secondary shrink-0">
                <Icon name={copied ? 'check' : 'copy'} className="h-4 w-4" />
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <label className="label" htmlFor="invite-email">
                Candidate email
              </label>
              <input
                id="invite-email"
                type="email"
                value={inviteEmail}
                onChange={(event) => setInviteEmail(event.target.value)}
                placeholder="candidate@example.com"
                className="input"
              />
            </div>
            <div>
              <label className="label" htmlFor="invite-when">
                Interview starts
              </label>
              <input
                id="invite-when"
                type="datetime-local"
                value={inviteWhen}
                onChange={(event) => setInviteWhen(event.target.value)}
                className="input"
              />
              <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
                Send at least 4 hours before. Only this email address can enter the interview.
              </p>
            </div>
            {inviteError && <Alert tone="rose">{inviteError}</Alert>}
          </div>
        )}
      </Modal>
    </div>
  )
}
