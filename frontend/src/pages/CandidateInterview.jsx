import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { errorMessage } from '../api/axios'
import { recruitingApi } from '../api/recruitingApi'
import Icon from '../components/Icon'
import { Spinner } from '../components/ui'

function formatWhen(value) {
  if (!value) return ''
  return new Date(value).toLocaleString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function useCountdown(target, skew) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!target) return undefined
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [target])
  if (!target) return ''
  const diff = Math.max(0, Math.floor((new Date(target).getTime() - now - skew) / 1000))
  const hours = Math.floor(diff / 3600)
  const minutes = Math.floor((diff % 3600) / 60)
  const seconds = diff % 60
  if (hours > 0) return `${hours}h ${minutes}m`
  return `${minutes}m ${String(seconds).padStart(2, '0')}s`
}

export default function CandidateInterview() {
  const { token } = useParams()
  const [info, setInfo] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [email, setEmail] = useState('')
  const [question, setQuestion] = useState(null)
  const [answer, setAnswer] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [skew, setSkew] = useState(0)

  const load = useCallback(async () => {
    try {
      const data = await recruitingApi.candidateInterviewGet(token)
      setInfo(data)
      setSkew(new Date(data.server_now).getTime() - Date.now())
    } catch (err) {
      setLoadError(errorMessage(err, 'This interview link is not valid.'))
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => {
    load()
  }, [load])

  const target = info?.state === 'upcoming' ? info.scheduled_at : info?.expires_at
  const remaining = useCountdown(target, skew)

  useEffect(() => {
    if (!info || info.state !== 'upcoming') return undefined
    const timer = setInterval(() => {
      if (Date.now() + skew >= new Date(info.scheduled_at).getTime()) load()
    }, 5000)
    return () => clearInterval(timer)
  }, [info, skew, load])

  const start = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await recruitingApi.candidateInterviewStart(token, { email })
      setQuestion(data)
    } catch (err) {
      setError(errorMessage(err, 'Could not start the interview.'))
    } finally {
      setBusy(false)
    }
  }

  const submit = async (event) => {
    event.preventDefault()
    if (!answer.trim()) return
    setBusy(true)
    setError('')
    try {
      const data = await recruitingApi.candidateInterviewAnswer(token, {
        email,
        answer,
      })
      setQuestion(data)
      setAnswer('')
      if (data.done) setInfo((current) => ({ ...current, completed: true }))
    } catch (err) {
      setError(errorMessage(err, 'Could not submit the answer.'))
    } finally {
      setBusy(false)
    }
  }

  const card = (children) => (
    <div className="flex min-h-dvh items-center justify-center bg-gradient-to-br from-indigo-50 via-white to-violet-50 p-4 dark:from-zinc-950 dark:via-zinc-950 dark:to-indigo-950">
      <div className="w-full max-w-xl rounded-3xl bg-white p-6 shadow-xl ring-1 ring-slate-200 sm:p-8 dark:bg-zinc-900 dark:ring-zinc-800">
        <div className="mb-6 flex items-center gap-3">
          <img src="/logo.svg" alt="PeopleOS" className="h-10 w-10" />
          <div className="leading-tight">
            <p className="text-sm font-bold text-slate-900 dark:text-white">PeopleOS</p>
            <p className="text-[11px] text-slate-500 dark:text-zinc-400">
              {info?.company || 'AI screening interview'}
            </p>
          </div>
        </div>
        {children}
      </div>
    </div>
  )

  if (loading) {
    return card(
      <div className="flex items-center gap-3 py-10 text-sm text-slate-500 dark:text-zinc-400">
        <Spinner className="h-5 w-5" /> Loading your interview…
      </div>,
    )
  }

  if (loadError || !info) {
    return card(
      <div className="py-8 text-center">
        <Icon name="x" className="mx-auto mb-3 h-10 w-10 text-rose-500" />
        <p className="text-lg font-bold text-slate-900 dark:text-white">Link not available</p>
        <p className="mt-1 text-sm text-slate-500 dark:text-zinc-400">
          {loadError || 'This interview link is not valid. Ask HR for a new one.'}
        </p>
      </div>,
    )
  }

  if (info.completed || question?.done) {
    return card(
      <div className="py-8 text-center">
        <span className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-300">
          <Icon name="check" className="h-7 w-7" strokeWidth={2.4} />
        </span>
        <p className="text-xl font-bold text-slate-900 dark:text-white">Interview complete</p>
        <p className="mt-2 text-sm leading-relaxed text-slate-500 dark:text-zinc-400">
          Thanks, {info.candidate_name || 'there'}. Your answers were submitted to the hiring team.
          They will review the scorecard and get back to you by email.
        </p>
      </div>,
    )
  }

  if (info.state === 'expired') {
    return card(
      <div className="py-8 text-center">
        <Icon name="clock" className="mx-auto mb-3 h-10 w-10 text-amber-500" />
        <p className="text-lg font-bold text-slate-900 dark:text-white">This link has expired</p>
        <p className="mt-1 text-sm text-slate-500 dark:text-zinc-400">
          The interview window closed. Ask your recruiter for a fresh link.
        </p>
      </div>,
    )
  }

  if (info.state === 'upcoming') {
    return card(
      <div className="py-6 text-center">
        <span className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300">
          <Icon name="calendar" className="h-7 w-7" />
        </span>
        <p className="text-xl font-bold text-slate-900 dark:text-white">Your interview opens soon</p>
        <p className="mt-2 text-sm text-slate-500 dark:text-zinc-400">
          Scheduled for <strong>{formatWhen(info.scheduled_at)}</strong>
        </p>
        <p className="mt-4 font-mono text-3xl font-bold text-indigo-600 dark:text-indigo-300">
          {remaining}
        </p>
        <p className="mt-3 text-xs leading-relaxed text-slate-500 dark:text-zinc-400">
          The link activates exactly at the start time and stays open for {info.window_minutes}{' '}
          minutes. This page refreshes automatically.
        </p>
      </div>,
    )
  }

  if (!question) {
    return card(
      <form onSubmit={start} className="space-y-4">
        <div>
          <p className="text-xl font-bold text-slate-900 dark:text-white">
            Hi {info.candidate_name || 'there'} 👋
          </p>
          <p className="mt-1 text-sm leading-relaxed text-slate-500 dark:text-zinc-400">
            This AI screening interview is open until{' '}
            <strong>{formatWhen(info.expires_at)}</strong> ({info.window_minutes} minutes). Enter
            the email address that received this invite to begin.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-500 ring-1 ring-slate-200 dark:bg-zinc-800 dark:text-zinc-300 dark:ring-zinc-700">
          <Icon name="mail" className="h-4 w-4 shrink-0 text-indigo-500" />
          Invite sent to <strong>{info.candidate_email}</strong>
        </div>
        <div>
          <label className="label" htmlFor="ci-email">
            Your email
          </label>
          <input
            id="ci-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@example.com"
            className="input"
          />
        </div>
        {error && (
          <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30">
            {error}
          </p>
        )}
        <div className="flex items-center justify-between gap-3">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30">
            <Icon name="clock" className="h-3.5 w-3.5" /> {remaining} left
          </span>
          <button type="submit" disabled={busy} className="btn-primary disabled:opacity-50">
            {busy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="play" className="h-4 w-4" />}
            Start interview
          </button>
        </div>
      </form>,
    )
  }

  return card(
    <form onSubmit={submit} className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-widest text-indigo-500">
            Question {question.index + 1} of {question.total}
          </p>
          <p className="text-xs text-slate-500 dark:text-zinc-400">
            {question.skill ? `Focus: ${question.skill}` : 'Behavioral question'}
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30">
          <Icon name="clock" className="h-3.5 w-3.5" /> {remaining}
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-zinc-800">
        <div
          className="h-full rounded-full bg-indigo-500 transition-all duration-300"
          style={{ width: `${(question.index / Math.max(question.total, 1)) * 100}%` }}
        />
      </div>
      <p className="text-lg font-semibold leading-snug text-slate-900 dark:text-white">
        {question.question}
      </p>
      <textarea
        rows={6}
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
        placeholder="Type your answer… Be specific and give a concrete example."
        className="input resize-y"
      />
      {error && (
        <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30">
          {error}
        </p>
      )}
      <div className="flex justify-end">
        <button type="submit" disabled={busy || !answer.trim()} className="btn-primary disabled:opacity-50">
          {busy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="send" className="h-4 w-4" />}
          {question.index + 1 === question.total ? 'Finish interview' : 'Next question'}
        </button>
      </div>
    </form>,
  )
}
