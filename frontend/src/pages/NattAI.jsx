import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import assistantApi from '../api/assistantApi'
import { errorMessage } from '../api/axios'
import Icon from '../components/Icon'
import { Alert, Avatar, ConfirmDialog, Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { classNames } from '../lib/format'

const ROLE_LABELS = {
  ADMIN: 'Administrator',
  HR: 'HR Manager',
  MANAGER: 'Team Manager',
  EMPLOYEE: 'Employee',
}

const MAX_MESSAGE_CHARS = 4000

// Capability cards shown on the empty screen. A card is only offered when
// the signed-in role actually has the backing tool (from /assistant/status/).
const CAPABILITIES = [
  { tools: ['get_leave_balance'], icon: 'calendar', title: 'Leave balance', prompt: 'What is my leave balance?', hint: 'Casual, sick, earned and more' },
  { tools: ['apply_leave'], icon: 'calendar', title: 'Apply for leave', prompt: 'I want to apply for leave', hint: 'Just tell me the dates and reason' },
  { tools: ['get_today_attendance', 'check_in'], icon: 'clock', title: 'Attendance today', prompt: 'Show my attendance today', hint: 'Check in, out and monthly summary' },
  { tools: ['get_my_payslips'], icon: 'wallet', title: 'My payslips', prompt: 'Show my latest payslip', hint: 'Gross, deductions and net pay' },
  { tools: ['get_company_info'], icon: 'building', title: 'Company info', prompt: 'Tell me about our company', hint: 'Departments, headcount and policies' },
  { tools: ['get_company_leave_info'], icon: 'users', title: 'Who is on leave today?', prompt: 'Who is on leave today?', hint: 'Shared with all employees' },
  { tools: ['list_pending_leaves'], icon: 'check', title: 'Pending approvals', prompt: 'Show pending leave requests', hint: 'Approve or reject from chat' },
  { tools: ['get_team_attendance'], icon: 'users', title: 'Team attendance', prompt: "Show my team's attendance today", hint: 'Who is in, late or absent' },
  { tools: ['get_payroll_summary'], icon: 'chart', title: 'Payroll summary', prompt: 'Summarise the latest payroll run', hint: 'Totals for HR and admins' },
  { tools: ['list_open_jobs'], icon: 'briefcase', title: 'Open roles', prompt: 'What jobs are currently open?', hint: 'Current openings across the company' },
]

// Follow-up chips shown after an answer, based on the tools that were used.
const FOLLOW_UPS = {
  get_leave_balance: ['Apply for casual leave', 'Show my leave requests'],
  list_my_leaves: ['What is my leave balance?'],
  apply_leave: ['What is my leave balance?'],
  get_my_payslips: ['Show my attendance this month'],
  get_today_attendance: ['Check me in for today'],
  get_company_info: ['Who is on leave today?', 'What is our leave policy?'],
  get_company_leave_info: ['What is our leave policy?', 'Tell me about our company'],
  list_pending_leaves: ['How many people are in today?'],
  get_company_overview: ['Who is on leave today?'],
}

const THINKING_STAGES = [
  'Thinking…',
  'Checking your records…',
  'Verifying your permissions…',
  'Preparing your answer…',
]

const timeOf = (iso) =>
  new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

const dayLabel = (iso) => {
  const date = new Date(iso)
  const today = new Date()
  const yesterday = new Date(Date.now() - 86400000)
  const sameDay = (a, b) =>
    a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
  if (sameDay(date, today)) return 'Today'
  if (sameDay(date, yesterday)) return 'Yesterday'
  return date.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })
}

const relativeTime = (iso) => {
  const seconds = (Date.now() - new Date(iso).getTime()) / 1000
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

const greeting = () => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

// ---------------------------------------------------------------------------
// Safe rich-text rendering for assistant answers: **bold**, `code`, bullet
// and numbered lists, and ### headings. Built from React nodes (no raw HTML).
// ---------------------------------------------------------------------------
function renderInline(text, keyPrefix) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g).filter(Boolean)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={`${keyPrefix}-${index}`} className="font-semibold text-slate-900 dark:text-white">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={`${keyPrefix}-${index}`} className="italic text-slate-500 dark:text-zinc-400">
          {part.slice(1, -1)}
        </em>
      )
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code key={`${keyPrefix}-${index}`} className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[12px] text-indigo-700">
          {part.slice(1, -1)}
        </code>
      )
    }
    return <span key={`${keyPrefix}-${index}`}>{part}</span>
  })
}

function RichText({ text }) {
  const lines = (text || '').split('\n')
  const blocks = []
  let list = null

  const flushList = () => {
    if (!list) return
    const items = list.items.map((item, index) => (
      <li key={`${list.key}-${index}`} className="leading-relaxed">
        {renderInline(item, `${list.key}-${index}`)}
      </li>
    ))
    blocks.push(
      list.type === 'ul' ? (
        <ul key={list.key} className="list-disc space-y-1 pl-5">{items}</ul>
      ) : (
        <ol key={list.key} className="list-decimal space-y-1 pl-5">{items}</ol>
      ),
    )
    list = null
  }

  lines.forEach((raw, index) => {
    const line = raw.trim()
    const bullet = line.match(/^[-•*]\s+(.*)$/)
    const numbered = line.match(/^\d+[.)]\s+(.*)$/)
    if (bullet || numbered) {
      const type = bullet ? 'ul' : 'ol'
      if (!list || list.type !== type) {
        flushList()
        list = { type, key: `list-${index}`, items: [] }
      }
      list.items.push(bullet ? bullet[1] : numbered[1])
      return
    }
    flushList()
    if (!line) return
    const heading = line.match(/^#{1,3}\s+(.*)$/)
    if (heading) {
      blocks.push(
        <p key={`h-${index}`} className="pt-1 font-semibold text-slate-900">
          {renderInline(heading[1], `h-${index}`)}
        </p>,
      )
      return
    }
    blocks.push(
      <p key={`p-${index}`} className="leading-relaxed">
        {renderInline(line, `p-${index}`)}
      </p>,
    )
  })
  flushList()
  return <div className="space-y-1.5">{blocks}</div>
}

const TRACE_STATUS_TONES = {
  ALLOWED: 'text-emerald-600',
  BLOCKED: 'text-rose-600',
  INJECTION_BLOCKED: 'text-amber-600',
  ACTION_EXECUTED: 'text-sky-600',
}

function ToolTrace({ calls = [], onPendingAction, pendingBusy = [] }) {
  if (!calls.length) return null
  return (
    <div className="mt-2.5 space-y-2 border-t border-slate-100 pt-2.5">
      {calls.map((call, index) => {
        const status = call.status || (call.ok ? 'ALLOWED' : 'BLOCKED')
        const blocked = status === 'BLOCKED' || status === 'INJECTION_BLOCKED'
        const pending = call.pending_action
        const busy = pending && pendingBusy.includes(pending.id)
        return (
          <div key={`${call.tool}-${index}`} className="space-y-1.5">
            <p className="font-mono text-[11px] leading-relaxed text-slate-500 dark:text-zinc-400">
              <span className="text-amber-500">⚡</span> {call.tool}
              {call.tenant ? ` · ${call.tenant}` : ''}
              {call.role ? ` · ${call.role}` : ''}
              {' · '}
              <span className={classNames('font-bold', TRACE_STATUS_TONES[status] || 'text-slate-500')}>
                {status.replaceAll('_', ' ')}
              </span>
              {call.telemetry
                ? ` · ${call.telemetry.latency_ms} ms · ₹${Number(call.telemetry.est_cost_inr || 0).toFixed(4)}`
                : ''}
            </p>
            {call.grounded !== undefined && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span
                  className={classNames(
                    'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1',
                    call.grounded
                      ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
                      : 'bg-slate-100 text-slate-500 ring-slate-200',
                  )}
                >
                  <Icon name={call.grounded ? 'check' : 'x'} className="h-3 w-3" strokeWidth={2.4} />
                  {call.grounded ? 'Grounded' : 'Not grounded'}
                </span>
                {(call.citations || []).map((citation) => (
                  <span
                    key={citation}
                    className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 font-mono text-[11px] font-medium text-indigo-700 ring-1 ring-indigo-200"
                    title={citation}
                  >
                    <Icon name="shield" className="h-3 w-3" />
                    {citation}
                  </span>
                ))}
              </div>
            )}
            {pending && (
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-3">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-indigo-900">
                  <Icon name="clock" className="h-3.5 w-3.5" /> Confirm this action
                </p>
                <p className="mt-1 text-xs leading-relaxed text-indigo-800">{pending.summary}</p>
                <div className="mt-2.5 flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onPendingAction?.(pending.id, 'confirm')}
                    className="btn-primary btn-sm disabled:opacity-50"
                  >
                    {busy ? 'Submitting…' : 'Confirm & Submit'}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onPendingAction?.(pending.id, 'cancel')}
                    className="btn-secondary btn-sm disabled:opacity-50"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
            {blocked && !pending && (
              <div className="rounded-xl border border-rose-300 bg-rose-50 p-3 text-xs leading-relaxed text-rose-800">
                <p className="flex items-center gap-1.5 font-semibold">
                  <Icon name="shield" className="h-3.5 w-3.5" /> Security block
                </p>
                <p className="mt-1">{call.error || call.summary || 'This action was blocked by policy.'}</p>
              </div>
            )}
            {!blocked && !pending && call.error && (
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700 ring-1 ring-rose-100">
                <Icon name="x" className="h-3 w-3" strokeWidth={2.4} />
                {call.error}
              </span>
            )}
          </div>
        )
      })}
    </div>
  )
}

function ConversationList({ conversations, activeId, onOpen, onDelete, onNew, retentionDays }) {
  const [query, setQuery] = useState('')
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase()
    if (!term) return conversations
    return conversations.filter((item) => item.title.toLowerCase().includes(term))
  }, [conversations, query])

  const groups = useMemo(() => {
    const today = []
    const week = []
    const older = []
    const now = Date.now()
    filtered.forEach((item) => {
      const age = now - new Date(item.last_activity).getTime()
      if (age < 86400000) today.push(item)
      else if (age < 7 * 86400000) week.push(item)
      else older.push(item)
    })
    return [
      { label: 'Today', items: today },
      { label: 'Previous 7 days', items: week },
      { label: 'Older', items: older },
    ].filter((group) => group.items.length)
  }, [filtered])

  return (
    <div className="flex h-full flex-col">
      <div className="space-y-2 border-b border-slate-100 p-3">
        <button type="button" onClick={onNew} className="btn-primary w-full">
          <Icon name="plus" className="h-4 w-4" /> New chat
        </button>
        <div className="relative">
          <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search conversations…"
            className="input py-2 pl-9 text-xs"
            aria-label="Search conversations"
          />
        </div>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto p-2">
        {filtered.length === 0 && (
          <p className="px-2 py-8 text-center text-xs text-slate-400">
            {query ? 'No conversations match your search.' : 'No conversations yet. Start a new chat below.'}
          </p>
        )}
        {groups.map((group) => (
          <div key={group.label}>
            <p className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              {group.label}
            </p>
            <div className="space-y-0.5">
              {group.items.map((conversation) => (
                <div
                  key={conversation.id}
                  className={classNames(
                    'group flex items-center gap-1 rounded-xl px-2 py-2 transition-colors',
                    activeId === conversation.id ? 'bg-indigo-50' : 'hover:bg-slate-50',
                  )}
                >
                  <button
                    type="button"
                    onClick={() => onOpen(conversation.id)}
                    className="min-w-0 flex-1 rounded-lg text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40"
                  >
                    <p
                      className={classNames(
                        'truncate text-sm font-medium',
                        activeId === conversation.id ? 'text-indigo-700' : 'text-slate-700',
                      )}
                    >
                      {conversation.title}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {relativeTime(conversation.last_activity)} · {conversation.message_count} messages
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(conversation)}
                    className="rounded-lg p-1.5 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 focus:opacity-100 group-hover:opacity-100"
                    aria-label={`Delete ${conversation.title}`}
                    title="Delete conversation"
                  >
                    <Icon name="trash" className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="border-t border-slate-100 p-3 text-[11px] leading-relaxed text-slate-400">
        <span className="flex items-start gap-1.5">
          <Icon name="shield" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>Private to your account. Threads inactive for {retentionDays} days are removed automatically.</span>
        </span>
      </div>
    </div>
  )
}

export default function NattAI() {
  const { user } = useAuth()
  const [status, setStatus] = useState(null)
  const [conversations, setConversations] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(true)
  const [threadLoading, setThreadLoading] = useState(false)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [pendingBusy, setPendingBusy] = useState([])
  const [error, setError] = useState('')
  const [lastFailed, setLastFailed] = useState('')
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [copiedId, setCopiedId] = useState(null)
  const [nearBottom, setNearBottom] = useState(true)
  const [thinkingStage, setThinkingStage] = useState(0)
  const [elapsed, setElapsed] = useState(0)

  const endRef = useRef(null)
  const inputRef = useRef(null)
  const scrollRef = useRef(null)

  const toolNames = useMemo(
    () => new Set((status?.tools || []).map((tool) => tool.name)),
    [status],
  )
  const capabilities = useMemo(
    () => CAPABILITIES.filter((card) => !status || card.tools.some((tool) => toolNames.has(tool))),
    [status, toolNames],
  )

  const openThread = useCallback(async (id) => {
    setActiveId(id)
    setSidebarOpen(false)
    setThreadLoading(true)
    setError('')
    setLastFailed('')
    try {
      const data = await assistantApi.messages(id)
      setMessages(data.results || [])
      setNearBottom(true)
    } catch (err) {
      setMessages([])
      setError(errorMessage(err, 'Unable to load that conversation.'))
    } finally {
      setThreadLoading(false)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    const bootstrap = async () => {
      try {
        const [info, list] = await Promise.all([
          assistantApi.status(),
          assistantApi.conversations(),
        ])
        if (cancelled) return
        setStatus(info)
        setConversations(list)
        if (list.length) await openThread(list[0].id)
      } catch (err) {
        if (!cancelled) setError(errorMessage(err, 'Unable to reach Natt AI.'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    bootstrap()
    return () => {
      cancelled = true
    }
  }, [openThread])

  // Auto-grow the composer up to a comfortable height.
  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [draft])

  // Thinking stages + elapsed timer while waiting for the model.
  useEffect(() => {
    if (!sending) return undefined
    setThinkingStage(0)
    setElapsed(0)
    const started = Date.now()
    const tick = window.setInterval(() => {
      const seconds = Math.floor((Date.now() - started) / 1000)
      setElapsed(seconds)
      setThinkingStage(Math.min(THINKING_STAGES.length - 1, Math.floor(seconds / 4)))
    }, 500)
    return () => window.clearInterval(tick)
  }, [sending])

  useEffect(() => {
    if (nearBottom) endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, sending, nearBottom])

  const onScroll = () => {
    const el = scrollRef.current
    if (!el) return
    setNearBottom(el.scrollHeight - el.scrollTop - el.clientHeight < 140)
  }

  const scrollToBottom = () => {
    setNearBottom(true)
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }

  const refreshConversations = async () => {
    try {
      setConversations(await assistantApi.conversations())
    } catch {
      /* the chat still works even if the sidebar is stale */
    }
  }

  const submit = async (raw) => {
    const text = (raw ?? draft).trim()
    if (!text || sending) return
    if (!status?.configured) {
      setError('Natt AI needs an OpenRouter API key before it can answer. Add OPENROUTER_API_KEY to backend/.env and restart the API.')
      return
    }

    setSending(true)
    setError('')
    setLastFailed('')
    setDraft('')
    setNearBottom(true)
    const optimistic = {
      id: `local-${Date.now()}`,
      role: 'USER',
      content: text,
      tool_calls: [],
      created_at: new Date().toISOString(),
    }
    setMessages((current) => [...current, optimistic])

    try {
      const data = await assistantApi.chat({
        message: text,
        ...(activeId ? { conversation_id: activeId } : {}),
      })
      setActiveId(data.conversation.id)
      setMessages((current) => [...current, data.reply])
      refreshConversations()
    } catch (err) {
      setMessages((current) => current.filter((item) => item.id !== optimistic.id))
      setDraft(text)
      setLastFailed(text)
      setError(errorMessage(err, 'Natt AI could not answer that. Please try again.'))
    } finally {
      setSending(false)
      inputRef.current?.focus()
    }
  }

  const decidePending = async (id, action) => {
    setPendingBusy((current) => [...current, id])
    setError('')
    try {
      await assistantApi.pendingAction(id, action)
      if (activeId) await openThread(activeId)
    } catch (err) {
      setError(errorMessage(err, 'Unable to complete that action.'))
    } finally {
      setPendingBusy((current) => current.filter((item) => item !== id))
    }
  }

  const startNewChat = () => {
    setActiveId(null)
    setMessages([])
    setError('')
    setLastFailed('')
    setSidebarOpen(false)
    inputRef.current?.focus()
  }

  const removeConversation = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await assistantApi.remove(deleteTarget.id)
      setConversations((current) => current.filter((item) => item.id !== deleteTarget.id))
      if (activeId === deleteTarget.id) startNewChat()
      setDeleteTarget(null)
    } catch (err) {
      setError(errorMessage(err, 'Unable to delete that conversation.'))
    } finally {
      setDeleting(false)
    }
  }

  const copyMessage = async (message) => {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopiedId(message.id)
      window.setTimeout(() => setCopiedId((current) => (current === message.id ? null : current)), 1600)
    } catch {
      /* clipboard unavailable (permissions) — silently ignore */
    }
  }

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  if (loading) {
    return (
      <div className="card flex h-[60vh] items-center justify-center">
        <div className="flex items-center gap-3 text-sm text-slate-500">
          <Spinner /> Loading Natt AI…
        </div>
      </div>
    )
  }

  const unconfigured = status && !status.configured
  const firstName = user?.first_name || user?.full_name?.split(' ')[0] || 'there'
  const roleLabel = ROLE_LABELS[user?.role] || 'Employee'
  const activeTitle = conversations.find((item) => item.id === activeId)?.title || 'New conversation'

  // Group messages under day separators.
  const grouped = []
  messages.forEach((message) => {
    const label = dayLabel(message.created_at)
    const last = grouped[grouped.length - 1]
    if (last && last.label === label) last.items.push(message)
    else grouped.push({ label, items: [message] })
  })

  const lastAssistant = [...messages].reverse().find((item) => item.role === 'ASSISTANT')
  const followUps = !sending && lastAssistant
    ? [...new Set((lastAssistant.tool_calls || []).flatMap((call) => FOLLOW_UPS[call.tool] || []))].slice(0, 3)
    : []

  const sidebar = (
    <ConversationList
      conversations={conversations}
      activeId={activeId}
      onOpen={openThread}
      onDelete={setDeleteTarget}
      onNew={startNewChat}
      retentionDays={status?.retention_days ?? 30}
    />
  )

  return (
    <div className="space-y-4 overflow-x-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2.5 text-xl font-bold text-slate-900">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-md shadow-indigo-500/25">
              <Icon name="sparkles" className="h-5 w-5" />
            </span>
            Natt AI
            <span className="badge bg-indigo-50 text-indigo-700 ring-1 ring-indigo-100">{roleLabel}</span>
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Your HR copilot — answers and actions always follow your role and permissions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
          <span className="hidden rounded-full bg-slate-100 px-2.5 py-1 font-medium sm:inline-block dark:bg-zinc-800 dark:text-zinc-300">
            Chats reset after {status?.retention_days ?? 30} days
          </span>
        </div>
      </div>

      {unconfigured && (
        <Alert tone="amber" title="Natt AI is not configured yet">
          Add your OpenRouter key as <code className="font-mono">OPENROUTER_API_KEY</code> in{' '}
          <code className="font-mono">backend/.env</code>, then restart the API. Everything else is ready.
        </Alert>
      )}

      {error && (
        <div className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
          <Icon name="x" className="h-4 w-4 shrink-0 text-rose-500" strokeWidth={2.4} />
          <p className="flex-1">{error}</p>
          {lastFailed && (
            <button type="button" onClick={() => submit(lastFailed)} className="btn-secondary btn-sm shrink-0">
              <Icon name="refresh" className="h-3.5 w-3.5" /> Retry
            </button>
          )}
          <button type="button" onClick={() => { setError(''); setLastFailed('') }} className="shrink-0 opacity-60 hover:opacity-100" aria-label="Dismiss error">
            <Icon name="x" className="w-4 h-4" />
          </button>
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-[300px_1fr]">
        <aside className="card hidden max-h-[calc(100dvh-11rem)] flex-col overflow-hidden xl:flex">
          {sidebar}
        </aside>

        {/* Mobile conversation drawer */}
        {sidebarOpen && (
          <div className="fixed inset-0 z-50 xl:hidden" role="dialog" aria-modal="true" aria-label="Conversations">
            <div className="absolute inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={() => setSidebarOpen(false)} />
            <div className="absolute inset-y-0 left-0 flex w-[85vw] max-w-xs flex-col bg-white shadow-2xl">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                <p className="text-sm font-semibold text-slate-800">Conversations</p>
                <button type="button" onClick={() => setSidebarOpen(false)} className="btn-ghost -mr-2 p-2" aria-label="Close conversations">
                  <Icon name="x" className="w-5 h-5" />
                </button>
              </div>
              <div className="min-h-0 flex-1">{sidebar}</div>
            </div>
          </div>
        )}

        <section className="card no-lift relative flex h-[calc(100dvh-11rem)] min-h-[480px] min-w-0 flex-1 flex-col overflow-hidden">
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-3 py-3 sm:px-4">
            <div className="flex min-w-0 items-center gap-2.5">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                className="btn-ghost -ml-1 p-2 xl:hidden"
                aria-label="Open conversation history"
              >
                <Icon name="menu" className="h-5 w-5" />
              </button>
              <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white">
                <Icon name="sparkles" className="h-4.5 w-4.5" />
                <span
                  className={classNames(
                    'absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-white',
                    unconfigured ? 'bg-amber-400' : 'bg-emerald-400',
                  )}
                  title={unconfigured ? 'Not configured' : 'Online'}
                />
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-slate-800">{activeTitle}</p>
                <p className="text-[11px] text-slate-400">
                  {status?.tools?.length ?? 0} actions available to your role
                </p>
              </div>
            </div>
            <button type="button" onClick={startNewChat} className="btn-secondary btn-sm shrink-0">
              <Icon name="plus" className="h-3.5 w-3.5" /> <span className="hidden sm:inline">New chat</span>
            </button>
          </div>

          <div
            ref={scrollRef}
            onScroll={onScroll}
            className="flex-1 overflow-y-auto bg-slate-50 px-3 py-5 sm:px-5 dark:bg-zinc-950"
            role="log"
            aria-live="polite"
            aria-label="Chat messages"
          >
            {threadLoading ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-500">
                <Spinner className="mr-2 h-4 w-4" /> Loading conversation…
              </div>
            ) : messages.length === 0 ? (
              <div className="mx-auto flex min-h-full w-full max-w-2xl flex-col justify-center py-6">
                <div className="text-center">
                  <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-3xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-lg shadow-indigo-500/25">
                    <Icon name="sparkles" className="h-8 w-8" />
                  </div>
                  <h2 className="text-xl font-bold text-slate-900">
                    {greeting()}, {firstName}
                  </h2>
                  <p className="mx-auto mt-1.5 max-w-md text-sm leading-relaxed text-slate-500">
                    Ask about leave, attendance, payslips or company policy. I can also apply for
                    leave, check you in and out, and handle approvals you are allowed to make.
                  </p>
                </div>
                <div className="mt-6 grid gap-2.5 sm:grid-cols-2">
                  {capabilities.map((card) => (
                    <button
                      key={card.title}
                      type="button"
                      onClick={() => submit(card.prompt)}
                      disabled={sending || !status?.configured}
                      className="group flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-3.5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-md disabled:opacity-50"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 transition group-hover:bg-indigo-100">
                        <Icon name={card.icon} className="h-4.5 w-4.5" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold text-slate-800">{card.title}</span>
                        <span className="block truncate text-xs text-slate-400">{card.hint}</span>
                      </span>
                      <Icon name="chevronRight" className="mt-1 h-4 w-4 shrink-0 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-indigo-500" />
                    </button>
                  ))}
                </div>
                <p className="mt-5 flex items-center justify-center gap-1.5 text-center text-[11px] text-slate-400">
                  <Icon name="shield" className="h-3.5 w-3.5" />
                  Every answer is checked against your role permissions before you see it.
                </p>
              </div>
            ) : (
              <div className="mx-auto w-full max-w-3xl space-y-6">
                {grouped.map((group) => (
                  <div key={group.label} className="space-y-4">
                    <div className="flex items-center gap-3" aria-hidden="true">
                      <span className="h-px flex-1 bg-slate-200/80" />
                      <span className="text-[11px] font-medium text-slate-400">{group.label}</span>
                      <span className="h-px flex-1 bg-slate-200/80" />
                    </div>
                    {group.items.map((message) => {
                      const mine = message.role === 'USER'
                      const isLastAssistant = !mine && message.id === lastAssistant?.id
                      return (
                        <div key={message.id} className="animate-[slideIn_0.25s_ease_both]">
                          <div className={classNames('group flex gap-2.5', mine ? 'flex-row-reverse' : 'justify-start')}>
                            {mine ? (
                              <Avatar name={user?.full_name || user?.email || 'You'} size="sm" className="mt-0.5" />
                            ) : (
                              <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-sm">
                                <Icon name="sparkles" className="h-4 w-4" />
                              </span>
                            )}
                            <div className={classNames('min-w-0 max-w-[85%] sm:max-w-[78%]', mine ? 'text-right' : 'text-left')}>
                              <div
                                className={classNames(
                                  'inline-block rounded-2xl px-3.5 py-2.5 text-left text-sm shadow-sm',
                                  mine
                                    ? 'rounded-br-md bg-indigo-600 text-white'
                                    : 'rounded-bl-md border border-slate-200 bg-white text-slate-700',
                                )}
                              >
                                {mine ? (
                                  <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>
                                ) : (
                                  <RichText text={message.content} />
                                )}
                                {!mine && (
                                  <ToolTrace
                                    calls={message.tool_calls}
                                    onPendingAction={decidePending}
                                    pendingBusy={pendingBusy}
                                  />
                                )}
                              </div>
                              <div className={classNames('mt-1 flex items-center gap-2 text-[10px] text-slate-400', mine && 'justify-end')}>
                                <span>{timeOf(message.created_at)}</span>
                                {!mine && (
                                  <button
                                    type="button"
                                    onClick={() => copyMessage(message)}
                                    className="inline-flex items-center gap-1 rounded-md px-1 py-0.5 font-medium text-slate-400 opacity-0 transition hover:bg-slate-100 hover:text-slate-600 focus:opacity-100 group-hover:opacity-100"
                                    aria-label="Copy answer"
                                  >
                                    <Icon name={copiedId === message.id ? 'check' : 'copy'} className="h-3 w-3" strokeWidth={2.2} />
                                    {copiedId === message.id ? 'Copied' : 'Copy'}
                                  </button>
                                )}
                              </div>
                            </div>
                          </div>
                          {isLastAssistant && followUps.length > 0 && (
                            <div className="mt-2.5 flex flex-wrap gap-1.5 pl-11">
                              {followUps.map((prompt) => (
                                <button
                                  key={prompt}
                                  type="button"
                                  onClick={() => submit(prompt)}
                                  className="rounded-full border border-indigo-200 bg-indigo-50/60 px-3 py-1.5 text-xs font-medium text-indigo-700 transition hover:border-indigo-300 hover:bg-indigo-50"
                                >
                                  {prompt}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                ))}
              </div>
            )}

            {sending && (
              <div className="mx-auto mt-5 flex w-full max-w-3xl items-center gap-2.5 animate-[slideIn_0.25s_ease_both]">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-sm">
                  <Icon name="sparkles" className="h-4 w-4" />
                </span>
                <div className="flex items-center gap-2.5 rounded-2xl rounded-bl-md border border-slate-200 bg-white px-4 py-3 shadow-sm">
                  <span className="flex items-center gap-1">
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.3s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400 [animation-delay:-0.15s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-indigo-400" />
                  </span>
                  <span className="text-xs font-medium text-slate-500">{THINKING_STAGES[thinkingStage]}</span>
                  {elapsed >= 2 && <span className="text-[11px] tabular-nums text-slate-400">{elapsed}s</span>}
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {!nearBottom && messages.length > 0 && (
            <button
              type="button"
              onClick={scrollToBottom}
              className="absolute bottom-32 left-1/2 flex h-9 w-9 -translate-x-1/2 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 shadow-lg transition hover:bg-slate-50"
              aria-label="Scroll to latest message"
              title="Scroll to latest message"
            >
              <Icon name="arrowDown" className="h-4 w-4" />
            </button>
          )}

          <form
            onSubmit={(event) => {
              event.preventDefault()
              submit()
            }}
            className="border-t border-slate-100 bg-white p-3 sm:p-4"
          >
            <div
              className={classNames(
                'flex items-end gap-2 rounded-2xl border bg-white p-1.5 pl-3 transition focus-within:border-indigo-400 focus-within:ring-4 focus-within:ring-indigo-500/10',
                unconfigured ? 'border-slate-200 bg-slate-50' : 'border-slate-200',
              )}
            >
              <textarea
                ref={inputRef}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={onKeyDown}
                rows={1}
                maxLength={MAX_MESSAGE_CHARS}
                placeholder={unconfigured ? 'Add OPENROUTER_API_KEY to enable chat…' : 'Ask Natt AI anything about HR…'}
                disabled={sending || unconfigured}
                aria-label="Message Natt AI"
                className="max-h-40 min-h-[36px] flex-1 resize-none bg-transparent py-1.5 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none disabled:opacity-60"
              />
              <span
                className={classNames(
                  'hidden pb-2 text-[11px] tabular-nums sm:block',
                  draft.length > MAX_MESSAGE_CHARS - 500 ? 'text-amber-500' : 'text-slate-300',
                )}
                aria-hidden="true"
              >
                {draft.length}/{MAX_MESSAGE_CHARS}
              </span>
              <button
                type="submit"
                disabled={!draft.trim() || sending || !status?.configured}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-white shadow-sm shadow-indigo-600/25 transition hover:bg-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/50 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400 disabled:shadow-none"
                aria-label="Send message"
                title="Send (Enter)"
              >
                {sending ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="arrowUp" className="h-4.5 w-4.5" strokeWidth={2.2} />}
              </button>
            </div>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-slate-400">
              <span className="hidden sm:inline">
                <kbd className="rounded border border-slate-200 bg-slate-50 px-1 font-sans">Enter</kbd> to send ·{' '}
                <kbd className="rounded border border-slate-200 bg-slate-50 px-1 font-sans">Shift + Enter</kbd> for a new line
              </span>
              <span className="flex items-center gap-1">
                <Icon name="shield" className="h-3 w-3" />
                Scoped to your role · Natt AI can make mistakes — verify payroll and leave data
              </span>
            </div>
          </form>
        </section>
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={removeConversation}
        loading={deleting}
        title="Delete this conversation?"
        message="The whole thread will be removed from your account. This cannot be undone."
        confirmLabel="Delete chat"
      />
    </div>
  )
}
