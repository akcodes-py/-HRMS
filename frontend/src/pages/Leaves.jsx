import { useCallback, useEffect, useMemo, useState } from 'react'
import { leaveApi } from '../api/attendanceApi'
import { errorMessage } from '../api/axios'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Avatar,
  Badge,
  EmptyState,
  Field,
  LoadingRows,
  Modal,
  PageHeader,
  Pagination,
  ProgressBar,
  Spinner,
  StatCard,
  statusTone,
} from '../components/ui'
import { formatDate, titleCase, todayISO } from '../lib/format'

const LEAVE_TYPES = ['CASUAL', 'SICK', 'EARNED', 'UNPAID', 'MATERNITY', 'PATERNITY']
const STATUS_FILTERS = ['', 'PENDING', 'APPROVED', 'REJECTED', 'CANCELLED']

export default function Leaves() {
  const { canManage, isManager } = useAuth()
  const toast = useToast()

  const [status, setStatus] = useState('')
  const [rows, setRows] = useState([])
  const [meta, setMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [balance, setBalance] = useState(null)

  const [requestOpen, setRequestOpen] = useState(false)
  const [form, setForm] = useState({
    leave_type: 'CASUAL',
    start_date: todayISO(),
    end_date: todayISO(),
    reason: '',
  })
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  const [reviewing, setReviewing] = useState(null)
  const [decision, setDecision] = useState({ status: 'APPROVED', review_comment: '' })
  const [cancelling, setCancelling] = useState(null)
  const [cancelError, setCancelError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = { page, page_size: 10 }
      if (status) params.status = status
      const [list, balanceData] = await Promise.all([
        leaveApi.list(params),
        leaveApi.balance().catch(() => null),
      ])
      setRows(list.results || [])
      setMeta({ count: list.count || 0, pages: list.pages || 1, page: list.page || 1 })
      setBalance(balanceData)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load leave requests.'))
    } finally {
      setLoading(false)
    }
  }, [page, status])

  useEffect(() => {
    load()
  }, [load])

  const pendingCount = useMemo(
    () => rows.filter((leave) => leave.status === 'PENDING').length,
    [rows],
  )

  const submitRequest = async (event) => {
    event.preventDefault()
    setSaving(true)
    setFormError('')
    try {
      await leaveApi.create(form)
      toast.success('Leave request submitted.')
      setRequestOpen(false)
      setForm({ leave_type: 'CASUAL', start_date: todayISO(), end_date: todayISO(), reason: '' })
      setPage(1)
      load()
    } catch (err) {
      setFormError(errorMessage(err, 'Could not submit your request.'))
    } finally {
      setSaving(false)
    }
  }

  const submitDecision = async () => {
    setSaving(true)
    try {
      await leaveApi.decide(reviewing.id, decision)
      toast.success(`Leave ${decision.status.toLowerCase()}.`)
      setReviewing(null)
      load()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const openReview = (leave, nextStatus) => {
    setReviewing(leave)
    setDecision({ status: nextStatus, review_comment: '' })
  }

  const submitCancel = async () => {
    if (!cancelling) return
    setSaving(true)
    setCancelError('')
    try {
      await leaveApi.cancel(cancelling.id)
      toast.success('Leave request cancelled.')
      setCancelling(null)
      load()
    } catch (err) {
      setCancelError(errorMessage(err, 'Could not cancel this leave request.'))
    } finally {
      setSaving(false)
    }
  }

  const canReview = canManage || isManager

  return (
    <div>
      <PageHeader
        title="Leave management"
        description="Request time off and keep approvals moving."
        actions={
          <button type="button" className="btn-primary" onClick={() => setRequestOpen(true)}>
            <Icon name="plus" className="w-4 h-4" /> Request leave
          </button>
        }
      />

      {balance && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
          {balance.balances
            .filter((item) => ['CASUAL', 'SICK', 'EARNED', 'UNPAID'].includes(item.leave_type))
            .map((item) => {
              const ratio = item.quota ? (item.used / item.quota) * 100 : 0
              return (
                <div key={item.leave_type} className="card p-4">
                  <div className="flex items-center justify-between mb-2">
                    <p className="text-xs font-semibold text-slate-600">{titleCase(item.leave_type)}</p>
                    <span className="text-xs text-slate-500">
                      {item.used}/{item.quota} days
                    </span>
                  </div>
                  <p className="text-2xl font-bold text-slate-900">{item.remaining}</p>
                  <p className="text-[11px] text-slate-400 mb-2">days remaining</p>
                  <ProgressBar value={ratio} tone={ratio > 80 ? 'rose' : ratio > 50 ? 'amber' : 'emerald'} />
                </div>
              )
            })}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3 mb-6">
        <StatCard label="My requests" value={meta.count} icon="calendar" tone="indigo" hint="This list, filtered" />
        <StatCard label="Pending" value={pendingCount} icon="bell" tone="amber" hint="Awaiting review on this page" />
        <StatCard
          label="Approved this year"
          value={balance?.balances?.reduce((sum, item) => sum + item.used, 0) ?? 0}
          icon="check"
          tone="emerald"
          hint="Days used"
        />
      </div>

      <div className="card overflow-hidden">
        <div className="card-header flex-wrap">
          <div className="flex items-center gap-2">
            <p className="card-title">Leave requests</p>
            {canReview && <Badge tone="indigo">Approver access</Badge>}
          </div>
          <div className="flex items-center gap-2">
            <select className="select w-auto text-xs" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1) }}>
              {STATUS_FILTERS.map((option) => (
                <option key={option || 'all'} value={option}>
                  {option ? titleCase(option) : 'All statuses'}
                </option>
              ))}
            </select>
            <button type="button" className="btn-secondary btn-sm" onClick={load}>
              <Icon name="refresh" className="w-4 h-4" /> Refresh
            </button>
          </div>
        </div>

        {error && (
          <div className="p-4">
            <Alert tone="rose">{error}</Alert>
          </div>
        )}

        {loading ? (
          <LoadingRows rows={6} cols={5} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon="calendar"
            title="No leave requests"
            description="When you or your team request time off, it will show up here."
            action={
              <button type="button" className="btn-primary" onClick={() => setRequestOpen(true)}>
                Request leave
              </button>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="bg-slate-50/80">
                <tr>
                  <th className="th">Employee</th>
                  <th className="th">Type</th>
                  <th className="th">Dates</th>
                  <th className="th">Days</th>
                  <th className="th">Status</th>
                  <th className="th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((leave) => (
                  <tr key={leave.id} className="table-row">
                    <td className="td">
                      <div className="flex items-center gap-2.5">
                        <Avatar name={leave.employee_name} size="xs" />
                        <div>
                          <p className="font-medium text-slate-800">{leave.employee_name}</p>
                          <p className="text-[11px] text-slate-500">{leave.employee_code}</p>
                        </div>
                      </div>
                    </td>
                    <td className="td">{leave.leave_type_display}</td>
                    <td className="td whitespace-nowrap text-xs">
                      {formatDate(leave.start_date)} → {formatDate(leave.end_date)}
                    </td>
                    <td className="td font-semibold">{leave.days}</td>
                    <td className="td">
                      <Badge tone={statusTone(leave.status)} dot>
                        {titleCase(leave.status)}
                      </Badge>
                    </td>
                    <td className="td">
                      <div className="flex justify-end gap-1">
                        {leave.status === 'PENDING' && canReview && (
                          <>
                            <button
                              type="button"
                              className="btn-sm btn bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                              onClick={() => openReview(leave, 'APPROVED')}
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn-sm btn bg-rose-50 text-rose-700 hover:bg-rose-100"
                              onClick={() => openReview(leave, 'REJECTED')}
                            >
                              Reject
                            </button>
                          </>
                        )}
                        {(leave.status === 'PENDING' || leave.status === 'APPROVED') && (
                          <button
                            type="button"
                            className="btn-sm btn bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
                            onClick={() => {
                              setCancelError('')
                              setCancelling(leave)
                            }}
                          >
                            Cancel
                          </button>
                        )}
                        {leave.status !== 'PENDING' && leave.status !== 'APPROVED' && (
                          <span className="text-xs text-slate-400">
                            {leave.reviewed_by_name ? `by ${leave.reviewed_by_name}` : '—'}
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={meta.page} pages={meta.pages} count={meta.count} pageSize={10} onChange={setPage} />
      </div>

      <Modal
        open={requestOpen}
        onClose={() => setRequestOpen(false)}
        title="Request leave"
        description="Your manager and HR will be notified."
        size="md"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setRequestOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="leave-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Submit request
            </button>
          </>
        }
      >
        {formError && (
          <div className="mb-4">
            <Alert tone="rose">{formError}</Alert>
          </div>
        )}
        <form id="leave-form" onSubmit={submitRequest} className="space-y-4">
          <Field label="Leave type" required>
            <select
              className="select"
              value={form.leave_type}
              onChange={(event) => setForm({ ...form, leave_type: event.target.value })}
            >
              {LEAVE_TYPES.map((type) => (
                <option key={type} value={type}>
                  {titleCase(type)}
                </option>
              ))}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="From" required>
              <input
                type="date"
                className="input"
                required
                value={form.start_date}
                onChange={(event) => setForm({ ...form, start_date: event.target.value })}
              />
            </Field>
            <Field label="To" required>
              <input
                type="date"
                className="input"
                required
                value={form.end_date}
                onChange={(event) => setForm({ ...form, end_date: event.target.value })}
              />
            </Field>
          </div>
          <Field label="Reason" required>
            <textarea
              className="input min-h-[96px]"
              required
              value={form.reason}
              onChange={(event) => setForm({ ...form, reason: event.target.value })}
              placeholder="Tell your approver why you need this time off…"
            />
          </Field>
        </form>
      </Modal>

      <Modal
        open={Boolean(reviewing)}
        onClose={() => setReviewing(null)}
        title={`${decision.status === 'APPROVED' ? 'Approve' : 'Reject'} leave request`}
        description={reviewing ? `${reviewing.employee_name} · ${reviewing.days} day(s)` : ''}
        size="sm"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setReviewing(null)}>
              Cancel
            </button>
            <button
              type="button"
              className={decision.status === 'APPROVED' ? 'btn-primary' : 'btn-danger'}
              onClick={submitDecision}
              disabled={saving}
            >
              {saving && <Spinner className="w-4 h-4 text-white" />}
              {decision.status === 'APPROVED' ? 'Approve' : 'Reject'}
            </button>
          </>
        }
      >
        <Field label="Comment (optional)">
          <textarea
            className="input min-h-[80px]"
            value={decision.review_comment}
            onChange={(event) => setDecision({ ...decision, review_comment: event.target.value })}
            placeholder="Add context for the employee…"
          />
        </Field>
      </Modal>
      <Modal
        open={Boolean(cancelling)}
        onClose={() => {
          setCancelling(null)
          setCancelError('')
        }}
        title="Cancel leave request?"
        description={
          cancelling
            ? `${cancelling.employee_name} · ${formatDate(cancelling.start_date)} → ${formatDate(cancelling.end_date)} (${cancelling.days} day(s))`
            : ''
        }
        size="sm"
        footer={
          <>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                setCancelling(null)
                setCancelError('')
              }}
              disabled={saving}
            >
              Keep request
            </button>
            <button type="button" className="btn-danger" onClick={submitCancel} disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Cancel leave
            </button>
          </>
        }
      >
        {cancelError && (
          <div className="mb-3">
            <Alert tone="rose">{cancelError}</Alert>
          </div>
        )}
        <p className="text-sm text-slate-600 dark:text-zinc-300">
          {cancelling?.status === 'APPROVED'
            ? 'Cancelling an approved leave reverts the un-marked leave attendance rows for those dates.'
            : 'This pending request will be marked as cancelled.'}
        </p>
      </Modal>
    </div>
  )
}
