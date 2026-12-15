import { useCallback, useEffect, useState } from 'react'
import { auditApi } from '../api/auditApi'
import { errorMessage } from '../api/axios'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Avatar,
  Badge,
  EmptyState,
  LoadingRows,
  PageHeader,
  Pagination,
  StatCard,
  statusTone,
} from '../components/ui'
import { classNames, formatDateTime, titleCase } from '../lib/format'

const ACTIONS = ['', 'LOGIN', 'CREATE', 'UPDATE', 'DELETE', 'APPROVE', 'REJECT', 'GENERATE']

const STATUS_FILTERS = [
  { value: '', label: 'All statuses' },
  { value: 'ALLOWED', label: 'Allowed' },
  { value: 'BLOCKED', label: 'Blocked' },
  { value: 'INJECTION_BLOCKED', label: 'Injection blocked' },
  { value: 'ACTION_EXECUTED', label: 'Action executed' },
]

const STATUS_TONES = {
  ALLOWED: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  BLOCKED: 'bg-rose-50 text-rose-700 ring-rose-200',
  INJECTION_BLOCKED: 'bg-amber-50 text-amber-700 ring-amber-200',
  ACTION_EXECUTED: 'bg-sky-50 text-sky-700 ring-sky-200',
}

export default function AuditLogs() {
  const toast = useToast()
  const [rows, setRows] = useState([])
  const [meta, setMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({ search: '', action: '', status: '' })
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = { page, page_size: 15 }
      if (filters.search) params.search = filters.search
      if (filters.action) params.action = filters.action
      if (filters.status) params.status = filters.status
      const [list, summaryData] = await Promise.all([
        auditApi.list(params),
        auditApi.summary().catch(() => null),
      ])
      setRows(list.results || [])
      setMeta({ count: list.count || 0, pages: list.pages || 1, page: list.page || 1 })
      setSummary(summaryData)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load the audit trail.'))
      toast.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [page, filters, toast])

  useEffect(() => {
    load()
  }, [load])

  const topAction = summary?.by_action?.[0]

  return (
    <div>
      <PageHeader
        title="Audit trail"
        description="Every change made in the system, who made it and when."
        actions={
          <button type="button" className="btn-secondary" onClick={load}>
            <Icon name="refresh" className="w-4 h-4" /> Refresh
          </button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
        <StatCard label="Total events" value={summary?.total ?? 0} icon="shield" tone="indigo" hint="All time" />
        <StatCard label="Most common" value={topAction ? titleCase(topAction.action) : '—'} icon="chart" tone="violet" hint={topAction ? `${topAction.count} events` : ''} />
        <StatCard label="This page" value={rows.length} icon="filter" tone="sky" />
        <StatCard label="Retention" value="Unlimited" icon="clock" tone="emerald" hint="Stored in database" />
      </div>

      <div className="mb-4 flex flex-wrap gap-1.5" role="tablist" aria-label="Filter by status">
        {STATUS_FILTERS.map((item) => (
          <button
            key={item.value || 'all'}
            type="button"
            role="tab"
            aria-selected={filters.status === item.value}
            onClick={() => { setFilters({ ...filters, status: item.value }); setPage(1) }}
            className={classNames(
              'rounded-full px-3 py-1.5 text-xs font-semibold ring-1 transition',
              filters.status === item.value
                ? 'bg-slate-900 text-white ring-slate-900'
                : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50',
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="card mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="relative sm:col-span-2">
            <Icon name="search" className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              className="input pl-9"
              placeholder="Search by description, model or object id…"
              value={filters.search}
              onChange={(event) => { setFilters({ ...filters, search: event.target.value }); setPage(1) }}
            />
          </div>
          <select
            className="select"
            value={filters.action}
            onChange={(event) => { setFilters({ ...filters, action: event.target.value }); setPage(1) }}
          >
            <option value="">All actions</option>
            {ACTIONS.filter(Boolean).map((action) => (
              <option key={action} value={action}>{titleCase(action)}</option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="mb-4">
          <Alert tone="rose">{error}</Alert>
        </div>
      )}

      <div className="card overflow-hidden">
        {loading ? (
          <LoadingRows rows={8} cols={5} />
        ) : rows.length === 0 ? (
          <EmptyState icon="shield" title="No audit events" description="Changes will be recorded here automatically." />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="bg-slate-50/80">
                <tr>
                  <th className="th">When</th>
                  <th className="th">Actor</th>
                  <th className="th">Action</th>
                  <th className="th">Entity</th>
                  <th className="th">Details</th>
                  <th className="th">IP</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((log) => (
                  <tr key={log.id} className="table-row">
                    <td className="td whitespace-nowrap text-xs text-slate-500">{formatDateTime(log.created_at)}</td>
                    <td className="td">
                      <div className="flex items-center gap-2">
                        <Avatar name={log.user_name} size="xs" />
                        <div>
                          <p className="text-sm font-medium text-slate-800">{log.user_name}</p>
                          <p className="text-[11px] text-slate-500">{log.user_email || 'system'}</p>
                        </div>
                      </div>
                    </td>
                    <td className="td">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge tone={statusTone(log.action)} dot>{titleCase(log.action)}</Badge>
                        {log.status && (
                          <span className={classNames('rounded-full px-2 py-0.5 text-[11px] font-bold ring-1', STATUS_TONES[log.status] || STATUS_TONES.ALLOWED)}>
                            {log.status.replaceAll('_', ' ')}
                          </span>
                        )}
                        {log.tool_name && <span className="font-mono text-[11px] text-slate-400">{log.tool_name}</span>}
                        {log.tenant_slug && <span className="text-[11px] text-slate-400">· {log.tenant_slug}</span>}
                      </div>
                    </td>
                    <td className="td">
                      <p className="text-sm text-slate-700">{log.model_name || '—'}</p>
                      {log.object_id && <p className="text-[11px] text-slate-400">#{log.object_id}</p>}
                    </td>
                    <td className="td max-w-xs">
                      <p className="text-sm text-slate-600 truncate" title={log.description}>{log.description || '—'}</p>
                      <p className="text-[11px] text-slate-400">{log.method} {log.path} · {log.status_code ?? '—'}</p>
                    </td>
                    <td className="td text-xs text-slate-500">{log.ip_address || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={meta.page} pages={meta.pages} count={meta.count} pageSize={15} onChange={setPage} />
      </div>
    </div>
  )
}
