import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/axios'
import { reportApi } from '../api/reportApi'
import { systemApi } from '../api/systemApi'
import Icon from '../components/Icon'
import { useToast } from '../components/Toast'
import { useAuth } from '../context/AuthContext'
import { Alert, PageHeader, Spinner } from '../components/ui'
import { classNames } from '../lib/format'

const EMAIL_STATUS_TONES = {
  SENT: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-400/30',
  CONSOLE: 'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-500/10 dark:text-sky-300 dark:ring-sky-400/30',
  FAILED: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-400/30',
}

const EMAIL_FILTERS = [
  { value: '', label: 'All' },
  { value: 'SENT', label: 'Sent' },
  { value: 'CONSOLE', label: 'Console' },
  { value: 'FAILED', label: 'Failed' },
]

const WEBHOOK_TONES = {
  DELIVERED: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  FAILED: 'bg-rose-50 text-rose-700 ring-rose-200',
  QUEUED: 'bg-amber-50 text-amber-700 ring-amber-200',
  LOCAL: 'bg-slate-100 text-slate-600 ring-slate-200',
}

export default function Analytics() {
  const { user } = useAuth()
  const toast = useToast()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [emailLogs, setEmailLogs] = useState([])
  const [emailStatus, setEmailStatus] = useState('')
  const [selectedEmail, setSelectedEmail] = useState(null)
  const [sendingTest, setSendingTest] = useState(false)
  const [evals, setEvals] = useState(null)
  const [evalsLoading, setEvalsLoading] = useState(false)
  const [evalsMissing, setEvalsMissing] = useState(false)
  const [evalsError, setEvalsError] = useState('')
  const isHrAdmin = user?.role === 'HR' || user?.role === 'ADMIN'

  const loadEmails = useCallback(async () => {
    try {
      const params = emailStatus ? { status: emailStatus } : {}
      const res = await systemApi.emailLogs(params)
      setEmailLogs(Array.isArray(res) ? res : res.results || [])
    } catch {
      setEmailLogs([])
    }
  }, [emailStatus])

  useEffect(() => {
    loadEmails()
  }, [loadEmails])

  const sendTestEmail = async () => {
    setSendingTest(true)
    try {
      await systemApi.testEmail()
      toast.success(`Test email sent to ${user?.email || 'your inbox'}.`)
      loadEmails()
    } catch (err) {
      toast.error(errorMessage(err, 'Could not send the test email.'))
    } finally {
      setSendingTest(false)
    }
  }

  const loadEvals = useCallback(async () => {
    if (!isHrAdmin) return
    setEvalsLoading(true)
    setEvalsError('')
    setEvalsMissing(false)
    try {
      const res = await reportApi.evals()
      setEvals(res)
    } catch (err) {
      if (err?.response?.status === 404) {
        setEvals(null)
        setEvalsMissing(true)
      } else {
        setEvals(null)
        setEvalsError(errorMessage(err, 'Unable to load the AI eval report.'))
      }
    } finally {
      setEvalsLoading(false)
    }
  }, [isHrAdmin])

  useEffect(() => {
    loadEvals()
  }, [loadEvals])

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await reportApi.analyticsOverview()
      setData(res)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load people analytics.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) {
    return (
      <div className="card flex h-[50vh] items-center justify-center">
        <div className="flex items-center gap-3 text-sm text-slate-500">
          <Spinner /> Loading people analytics…
        </div>
      </div>
    )
  }

  const kpis = data?.kpis || {}
  const pulse = data?.pulse || {}
  const cards = [
    { label: 'Active headcount', value: kpis.active_headcount ?? 0, icon: 'users', tone: 'bg-indigo-50 text-indigo-600' },
    { label: 'Leave utilization', value: `${kpis.leave_utilization_percent ?? 0}%`, icon: 'calendar', tone: 'bg-emerald-50 text-emerald-600' },
    { label: 'AI queries handled', value: kpis.ai_queries_handled ?? 0, icon: 'sparkles', tone: 'bg-violet-50 text-violet-600' },
    { label: 'Security blocks', value: kpis.security_blocks ?? 0, icon: 'shield', tone: 'bg-rose-50 text-rose-600' },
    { label: 'Avg candidate fit', value: kpis.avg_candidate_fit_score ?? 0, icon: 'briefcase', tone: 'bg-sky-50 text-sky-600' },
  ]

  return (
    <div className="space-y-4">
      <PageHeader
        title="People Analytics"
        description={`Tenant-scoped KPIs, sentiment pulse and webhook activity${data?.tenant_name ? ` · ${data.tenant_name}` : ''}.`}
        actions={
          <button type="button" className="btn-secondary" onClick={load}>
            <Icon name="refresh" className="w-4 h-4" /> Refresh
          </button>
        }
      />

      {error && <Alert tone="rose">{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {cards.map((card) => (
          <div key={card.label} className="card p-4">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">{card.label}</p>
              <span className={classNames('flex h-8 w-8 items-center justify-center rounded-lg', card.tone)}>
                <Icon name={card.icon} className="h-4 w-4" />
              </span>
            </div>
            <p className="mt-2 text-2xl font-extrabold text-slate-900">{card.value}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <section className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-zinc-100">
            <Icon name="filter" className="h-4 w-4 text-indigo-500" /> Hiring funnel
          </h2>
          <div className="mt-4 space-y-2.5">
            {[
              ['Screened', data?.funnel?.screened],
              ['Voice screen', data?.funnel?.voice_screen],
              ['Technical + video', data?.funnel?.technical_video],
              ['Scheduled', data?.funnel?.scheduled],
              ['Hired / onboarding', data?.funnel?.hired],
            ].map(([label, value]) => {
              const max = Math.max(1, data?.funnel?.screened || 0)
              const pct = Math.round(((value || 0) / max) * 100)
              return (
                <div key={label}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-600 dark:text-zinc-300">{label}</span>
                    <span className="font-bold tabular-nums text-slate-800 dark:text-zinc-100">{value || 0}</span>
                  </div>
                  <div className="h-2.5 overflow-hidden rounded-full bg-slate-100 dark:bg-zinc-800">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-700"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
          <div className="mt-5 grid grid-cols-3 gap-2 border-t border-slate-100 pt-4 dark:border-zinc-800">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Grounded rate</p>
              <p className="text-lg font-extrabold tabular-nums text-slate-900 dark:text-white">{data?.governance?.grounded_rate ?? 0}%</p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">RBAC blocks</p>
              <p className="text-lg font-extrabold tabular-nums text-slate-900 dark:text-white">{data?.governance?.rbac_blocks ?? 0}</p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Integrity flags</p>
              <p className="text-lg font-extrabold tabular-nums text-slate-900 dark:text-white">{data?.governance?.integrity_flags ?? 0}</p>
            </div>
          </div>
          <p className="mt-3 text-xs text-slate-400 dark:text-zinc-500">
            Onboarding plans: {data?.onboarding?.plans ?? 0} · Quiz completion: {data?.onboarding?.quiz_completion_rate ?? 0}% · Avg quiz score: {data?.onboarding?.avg_quiz_score ?? 0}
          </p>
        </section>

        <section className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <Icon name="sparkles" className="h-4 w-4 text-indigo-500" /> Employee pulse summary
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{pulse.summary || 'No feedback yet.'}</p>
          <div className="mt-4 space-y-4">
            <div>
              <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-600">Top strengths</p>
              {pulse.top_strengths?.length ? (
                <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
                  {pulse.top_strengths.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-400">None recorded</p>
              )}
            </div>
            <div>
              <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-rose-600">Attrition risks</p>
              {pulse.attrition_risks?.length ? (
                <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
                  {pulse.attrition_risks.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-400">None recorded</p>
              )}
            </div>
            <div>
              <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-indigo-600">Recommended HR actions</p>
              {pulse.recommended_actions?.length ? (
                <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
                  {pulse.recommended_actions.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-400">—</p>
              )}
            </div>
          </div>
        </section>

        <section className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <Icon name="send" className="h-4 w-4 text-indigo-500" /> Webhook activity
          </h2>
          <p className="mt-1 text-xs text-slate-400">Outbound events for n8n / Slack — leave.requested, candidate.shortlisted, security.blocked.</p>
          <div className="mt-3 space-y-2">
            {(data?.webhooks || []).length === 0 && (
              <p className="py-6 text-center text-sm text-slate-400">No webhook events yet. Actions like HITL leave confirmations will appear here.</p>
            )}
            {(data?.webhooks || []).map((hook) => (
              <div key={hook.id} className="flex items-center gap-3 rounded-xl border border-slate-100 px-3 py-2.5">
                <span className="font-mono text-xs font-semibold text-slate-700">{hook.event_type}</span>
                <span className="flex-1 truncate font-mono text-[11px] text-slate-400">
                  {hook.response_code ? `HTTP ${hook.response_code}` : new Date(hook.created_at).toLocaleString()}
                </span>
                <span className={classNames('rounded-full px-2 py-0.5 text-[11px] font-bold ring-1', WEBHOOK_TONES[hook.status] || WEBHOOK_TONES.LOCAL)}>
                  {hook.status}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>

      {isHrAdmin && (
        <section className="card no-lift p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-zinc-100">
                <Icon name="shield" className="h-4 w-4 text-indigo-500" /> AI evaluation report
              </h2>
              <p className="mt-1 text-xs text-slate-400 dark:text-zinc-500">
                Latest golden-dataset run covering grounding, cross-tenant isolation, RBAC, prompt injection and HITL.
              </p>
            </div>
            <button type="button" onClick={loadEvals} disabled={evalsLoading} className="btn-secondary btn-sm disabled:opacity-50">
              {evalsLoading ? <Spinner className="h-3.5 w-3.5" /> : <Icon name="refresh" className="h-3.5 w-3.5" />}
              Refresh
            </button>
          </div>

          {evalsLoading ? (
            <div className="flex items-center gap-2 py-8 text-sm text-slate-500 dark:text-zinc-400">
              <Spinner className="h-4 w-4" /> Loading eval report…
            </div>
          ) : evalsMissing ? (
            <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center dark:border-zinc-700 dark:bg-zinc-800/40">
              <p className="text-sm font-semibold text-slate-700 dark:text-zinc-200">No eval report yet</p>
              <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
                Run <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[11px] dark:bg-zinc-700">python manage.py run_ai_evals --offline</code> to generate one.
              </p>
            </div>
          ) : evalsError ? (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <Alert tone="rose">{evalsError}</Alert>
              <button type="button" className="btn-secondary btn-sm" onClick={loadEvals}>
                Retry
              </button>
            </div>
          ) : evals ? (
            <div className="mt-4 space-y-4">
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-zinc-800">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Pass rate</p>
                  <p className="mt-1 text-2xl font-extrabold tabular-nums text-slate-900 dark:text-white">
                    {evals.passed_cases ?? 0}/{evals.total_cases ?? 0}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-zinc-800">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Citation accuracy</p>
                  <p className="mt-1 text-2xl font-extrabold tabular-nums text-slate-900 dark:text-white">
                    {evals.citation_accuracy ?? 0}%
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-zinc-800">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Security block rate</p>
                  <p className="mt-1 text-2xl font-extrabold tabular-nums text-slate-900 dark:text-white">
                    {evals.security_block_rate ?? 0}%
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-zinc-800">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">p95 latency</p>
                  <p className="mt-1 text-2xl font-extrabold tabular-nums text-slate-900 dark:text-white">
                    {evals.p95_latency_ms ?? 0} ms
                  </p>
                </div>
              </div>

              {evals.categories && Object.keys(evals.categories).length > 0 && (
                <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                  {Object.entries(evals.categories).map(([category, bucket]) => (
                    <div key={category} className="flex items-center justify-between rounded-xl border border-slate-100 px-3 py-2.5 dark:border-zinc-800">
                      <span className="font-mono text-xs font-medium text-slate-700 dark:text-zinc-200">{category}</span>
                      <span className="text-xs font-bold tabular-nums text-slate-900 dark:text-white">
                        {bucket.passed}/{bucket.total} ({bucket.pass_rate}%)
                      </span>
                    </div>
                  ))}
                </div>
              )}

              <p className="text-[11px] text-slate-400 dark:text-zinc-500">
                Mode: {evals.mode || 'offline'} · Generated {evals.generated_at ? new Date(evals.generated_at).toLocaleString() : '—'}
              </p>
            </div>
          ) : null}
        </section>
      )}

      <section className="card no-lift p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-zinc-100">
              <Icon name="send" className="h-4 w-4 text-indigo-500" /> Email delivery log
            </h2>
            <p className="mt-1 text-xs text-slate-400 dark:text-zinc-500">
              Tenant-branded platform emails — OTP, recruiting, scheduling, offers, onboarding, leave receipts and security alerts.
            </p>
          </div>
          {isHrAdmin && (
            <button type="button" onClick={sendTestEmail} disabled={sendingTest} className="btn-primary btn-sm disabled:opacity-50">
              {sendingTest ? <Spinner className="h-3.5 w-3.5 text-white" /> : <Icon name="send" className="h-3.5 w-3.5" />}
              Send Test Email
            </button>
          )}
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5" role="tablist" aria-label="Filter emails by status">
          {EMAIL_FILTERS.map((item) => (
            <button
              key={item.value || 'all'}
              type="button"
              role="tab"
              aria-selected={emailStatus === item.value}
              onClick={() => setEmailStatus(item.value)}
              className={classNames(
                'rounded-full px-3 py-1.5 text-xs font-semibold ring-1 transition-all duration-200 active:scale-[0.98]',
                emailStatus === item.value
                  ? 'bg-slate-900 text-white ring-slate-900 dark:bg-white dark:text-zinc-900 dark:ring-white'
                  : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-800 dark:hover:bg-zinc-800',
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="mt-3 space-y-2">
          {emailLogs.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-400 dark:text-zinc-500">No emails recorded for this filter yet.</p>
          )}
          {emailLogs.map((entry) => (
            <button
              key={entry.id}
              type="button"
              onClick={() => setSelectedEmail(entry)}
              className="flex w-full items-center gap-3 rounded-xl border border-slate-100 px-3 py-2.5 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-sm dark:border-zinc-800 dark:hover:border-zinc-700"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-slate-800 dark:text-zinc-100">{entry.subject || entry.event_type}</span>
                <span className="block truncate font-mono text-[11px] text-slate-400 dark:text-zinc-500">
                  {entry.event_type} · {entry.recipient_email} · {new Date(entry.created_at).toLocaleString()}
                </span>
              </span>
              <span className={classNames('shrink-0 rounded-full px-2 py-0.5 text-[11px] font-bold ring-1', EMAIL_STATUS_TONES[entry.status] || EMAIL_STATUS_TONES.CONSOLE)}>
                {entry.status}
              </span>
            </button>
          ))}
        </div>
      </section>

      {selectedEmail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Email details">
          <div className="absolute inset-0 bg-slate-900/60 backdrop-blur-sm" onClick={() => setSelectedEmail(null)} />
          <div className="card no-lift modal-in relative w-full max-w-md p-6">
            <div className="flex items-start justify-between gap-3">
              <h2 className="text-base font-bold text-slate-900 dark:text-white">Email preview</h2>
              <button type="button" onClick={() => setSelectedEmail(null)} className="btn-ghost -mr-2 -mt-1 p-1.5" aria-label="Close">
                <Icon name="x" className="h-4 w-4" />
              </button>
            </div>
            <dl className="mt-4 space-y-2.5 text-sm">
              <div className="flex justify-between gap-4"><dt className="text-slate-400 dark:text-zinc-500">Subject</dt><dd className="text-right font-medium text-slate-800 dark:text-zinc-100">{selectedEmail.subject || '—'}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-400 dark:text-zinc-500">Recipient</dt><dd className="text-right font-mono text-xs text-slate-800 dark:text-zinc-100">{selectedEmail.recipient_email}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-400 dark:text-zinc-500">Event</dt><dd className="font-mono text-xs text-slate-800 dark:text-zinc-100">{selectedEmail.event_type}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-400 dark:text-zinc-500">Tenant</dt><dd className="text-slate-800 dark:text-zinc-100">{selectedEmail.tenant || '—'}</dd></div>
              <div className="flex justify-between gap-4"><dt className="text-slate-400 dark:text-zinc-500">Sent</dt><dd className="text-slate-800 dark:text-zinc-100">{new Date(selectedEmail.created_at).toLocaleString()}</dd></div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-400 dark:text-zinc-500">Status</dt>
                <dd><span className={classNames('rounded-full px-2 py-0.5 text-[11px] font-bold ring-1', EMAIL_STATUS_TONES[selectedEmail.status] || EMAIL_STATUS_TONES.CONSOLE)}>{selectedEmail.status}</span></dd>
              </div>
              {selectedEmail.error_message && (
                <div><dt className="mb-1 text-slate-400 dark:text-zinc-500">Error</dt><dd className="rounded-lg bg-rose-50 px-3 py-2 font-mono text-xs text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{selectedEmail.error_message}</dd></div>
              )}
            </dl>
          </div>
        </div>
      )}
    </div>
  )
}
