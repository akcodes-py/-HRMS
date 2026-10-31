import { useCallback, useEffect, useMemo, useState } from 'react'
import attendanceApi from '../api/attendanceApi'
import employeeApi from '../api/employeeApi'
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
  Spinner,
  StatCard,
  statusTone,
} from '../components/ui'
import { formatDate, monthName, titleCase, todayISO } from '../lib/format'

const STATUSES = ['PRESENT', 'LATE', 'HALF_DAY', 'ABSENT', 'WFH', 'LEAVE', 'HOLIDAY']

const monthBounds = (month, year) => {
  const start = `${year}-${String(month).padStart(2, '0')}-01`
  const end = new Date(year, month, 0).toISOString().slice(0, 10)
  return { start, end }
}

export default function Attendance() {
  const { canManage, user } = useAuth()
  const toast = useToast()
  const now = new Date()

  const [month, setMonth] = useState(now.getMonth() + 1)
  const [year, setYear] = useState(now.getFullYear())
  const [rows, setRows] = useState([])
  const [meta, setMeta] = useState({ count: 0, pages: 1, page: 1 })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [summary, setSummary] = useState(null)
  const [today, setToday] = useState(null)
  const [punching, setPunching] = useState(false)
  const [employees, setEmployees] = useState([])

  const [recordOpen, setRecordOpen] = useState(false)
  const [recordForm, setRecordForm] = useState({
    employee: '',
    date: todayISO(),
    check_in: '',
    check_out: '',
    status: 'PRESENT',
    notes: '',
  })
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  const [bulkOpen, setBulkOpen] = useState(false)
  const [bulkForm, setBulkForm] = useState({ date: todayISO(), status: 'ABSENT' })

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    const { start, end } = monthBounds(month, year)
    try {
      const [list, summaryData, todayData] = await Promise.all([
        attendanceApi.list({ page, page_size: 12, date__gte: start, date__lte: end }),
        attendanceApi.summary({ month, year }),
        attendanceApi.today().catch(() => null),
      ])
      setRows(list.results || [])
      setMeta({ count: list.count || 0, pages: list.pages || 1, page: list.page || 1 })
      setSummary(summaryData)
      setToday(todayData)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load attendance.'))
    } finally {
      setLoading(false)
    }
  }, [month, year, page])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (canManage) {
      employeeApi.list({ page_size: 200 }).then((data) => setEmployees(data.results || [])).catch(() => {})
    }
  }, [canManage])

  const monthOptions = useMemo(
    () => Array.from({ length: 12 }, (_, index) => ({ value: index + 1, label: monthName(index + 1) })),
    [],
  )
  const years = useMemo(() => {
    const current = new Date().getFullYear()
    return [current, current - 1, current - 2]
  }, [])

  const punch = async (type) => {
    setPunching(true)
    try {
      if (type === 'in') await attendanceApi.checkIn()
      else await attendanceApi.checkOut()
      toast.success(type === 'in' ? 'Checked in successfully.' : 'Checked out successfully.')
      load()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setPunching(false)
    }
  }

  const submitRecord = async (event) => {
    event.preventDefault()
    setSaving(true)
    setFormError('')
    const payload = {
      employee: recordForm.employee,
      date: recordForm.date,
      status: recordForm.status,
      notes: recordForm.notes,
      check_in: recordForm.check_in ? new Date(recordForm.check_in).toISOString() : null,
      check_out: recordForm.check_out ? new Date(recordForm.check_out).toISOString() : null,
    }
    try {
      await attendanceApi.create(payload)
      toast.success('Attendance record saved.')
      setRecordOpen(false)
      load()
    } catch (err) {
      setFormError(errorMessage(err, 'Could not save attendance.'))
    } finally {
      setSaving(false)
    }
  }

  const submitBulk = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const result = await attendanceApi.bulkMark(bulkForm)
      toast.success(`${result.created} attendance records created.`)
      setBulkOpen(false)
      load()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const todayRecord = today?.record
  const checkedIn = Boolean(todayRecord?.check_in)
  const checkedOut = Boolean(todayRecord?.check_out)

  return (
    <div>
      <PageHeader
        title="Attendance"
        description="Track daily presence, hours and overtime across the company."
        actions={
          canManage ? (
            <>
              <button type="button" className="btn-secondary" onClick={() => setBulkOpen(true)}>
                <Icon name="check" className="w-4 h-4" /> Bulk mark
              </button>
              <button type="button" className="btn-primary" onClick={() => setRecordOpen(true)}>
                <Icon name="plus" className="w-4 h-4" /> Add record
              </button>
            </>
          ) : null
        }
      />

      <div className="grid gap-4 lg:grid-cols-3 mb-6">
        <div className="card p-5 lg:col-span-2">
          <div className="flex flex-col sm:flex-row sm:items-center gap-4 justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Today</p>
              <p className="text-lg font-bold text-slate-900 mt-0.5">{formatDate(new Date())}</p>
              <p className="text-sm text-slate-500 mt-1">
                {user?.employee_id ? `Employee ${user.employee_id}` : 'No employee profile linked'}
              </p>
            </div>
            <div className="flex items-center gap-4">
              <div className="text-center">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">In</p>
                <p className="text-sm font-semibold text-slate-800">{todayRecord?.check_in_time || '—'}</p>
              </div>
              <div className="text-center">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Out</p>
                <p className="text-sm font-semibold text-slate-800">{todayRecord?.check_out_time || '—'}</p>
              </div>
              <div className="text-center">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Hours</p>
                <p className="text-sm font-semibold text-slate-800">{todayRecord?.worked_hours ?? 0}</p>
              </div>
              {user?.employee_id && (
                <button
                  type="button"
                  className={checkedIn && !checkedOut ? 'btn-danger' : 'btn-primary'}
                  onClick={() => punch(checkedIn && !checkedOut ? 'out' : 'in')}
                  disabled={punching || (checkedIn && checkedOut)}
                >
                  {punching && <Spinner className="w-4 h-4 text-white" />}
                  {checkedIn && !checkedOut ? 'Check out' : checkedIn ? 'Completed' : 'Check in'}
                </button>
              )}
            </div>
          </div>
          {todayRecord && (
            <div className="mt-4 flex items-center gap-2 text-xs text-slate-500">
              <Badge tone={statusTone(todayRecord.status)} dot>
                {titleCase(todayRecord.status)}
              </Badge>
              {todayRecord.is_late && <Badge tone="amber">Late arrival</Badge>}
              {Number(todayRecord.overtime_hours) > 0 && (
                <Badge tone="violet">{todayRecord.overtime_hours}h overtime</Badge>
              )}
            </div>
          )}
        </div>

        <div className="card p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">Period</p>
          <div className="grid grid-cols-2 gap-2">
            <select className="select" value={month} onChange={(event) => { setMonth(Number(event.target.value)); setPage(1) }}>
              {monthOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <select className="select" value={year} onChange={(event) => { setYear(Number(event.target.value)); setPage(1) }}>
              {years.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </div>
          <p className="text-xs text-slate-500 mt-3">
            {meta.count} records for {monthName(month)} {year}
          </p>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
        <StatCard label="Total hours" value={`${summary?.total_hours ?? 0}h`} icon="clock" tone="indigo" hint="Recorded this period" />
        <StatCard label="Overtime" value={`${summary?.overtime_hours ?? 0}h`} icon="arrowUp" tone="violet" hint="Above standard hours" />
        <StatCard label="Late arrivals" value={summary?.late_count ?? 0} icon="bell" tone="amber" hint="After grace period" />
        <StatCard label="Average / day" value={`${summary?.average_hours ?? 0}h`} icon="chart" tone="emerald" hint="Across all records" />
      </div>

      {error && (
        <div className="mb-4">
          <Alert tone="rose">{error}</Alert>
        </div>
      )}

      <div className="card overflow-hidden">
        <div className="card-header">
          <p className="card-title">Attendance register</p>
          <div className="flex gap-2">
            {summary?.by_status?.map((item) => (
              <Badge key={item.status} tone={statusTone(item.status)}>
                {titleCase(item.status)} · {item.count}
              </Badge>
            ))}
          </div>
        </div>

        {loading ? (
          <LoadingRows rows={7} cols={6} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon="clock"
            title="No attendance records"
            description={`Nothing has been recorded for ${monthName(month)} ${year} yet.`}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead className="bg-slate-50/80">
                <tr>
                  <th className="th">Date</th>
                  <th className="th">Employee</th>
                  <th className="th">Check in</th>
                  <th className="th">Check out</th>
                  <th className="th">Hours</th>
                  <th className="th">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((record) => (
                  <tr key={record.id} className="table-row">
                    <td className="td whitespace-nowrap font-medium text-slate-800">{formatDate(record.date)}</td>
                    <td className="td">
                      <div className="flex items-center gap-2.5">
                        <Avatar name={record.employee_name} size="xs" />
                        <div>
                          <p className="font-medium text-slate-800">{record.employee_name}</p>
                          <p className="text-[11px] text-slate-500">{record.employee_code}</p>
                        </div>
                      </div>
                    </td>
                    <td className="td whitespace-nowrap">{record.check_in_time || '—'}</td>
                    <td className="td whitespace-nowrap">{record.check_out_time || '—'}</td>
                    <td className="td whitespace-nowrap">
                      <span className="font-semibold">{record.worked_hours}h</span>
                      {Number(record.overtime_hours) > 0 && (
                        <span className="text-[11px] text-violet-600 ml-1">+{record.overtime_hours}</span>
                      )}
                    </td>
                    <td className="td">
                      <Badge tone={statusTone(record.status)} dot>
                        {titleCase(record.status)}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={meta.page} pages={meta.pages} count={meta.count} pageSize={12} onChange={setPage} />
      </div>

      <Modal
        open={recordOpen}
        onClose={() => setRecordOpen(false)}
        title="Add attendance record"
        size="md"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setRecordOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="attendance-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Save record
            </button>
          </>
        }
      >
        {formError && (
          <div className="mb-4">
            <Alert tone="rose">{formError}</Alert>
          </div>
        )}
        <form id="attendance-form" onSubmit={submitRecord} className="grid sm:grid-cols-2 gap-4">
          <Field label="Employee" required className="sm:col-span-2">
            <select
              className="select"
              required
              value={recordForm.employee}
              onChange={(event) => setRecordForm({ ...recordForm, employee: event.target.value })}
            >
              <option value="">Select employee</option>
              {employees.map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.full_name} ({employee.employee_id})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Date" required>
            <input
              type="date"
              className="input"
              required
              value={recordForm.date}
              onChange={(event) => setRecordForm({ ...recordForm, date: event.target.value })}
            />
          </Field>
          <Field label="Status">
            <select
              className="select"
              value={recordForm.status}
              onChange={(event) => setRecordForm({ ...recordForm, status: event.target.value })}
            >
              {STATUSES.map((status) => (
                <option key={status} value={status}>
                  {titleCase(status)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Check in">
            <input
              type="datetime-local"
              className="input"
              value={recordForm.check_in}
              onChange={(event) => setRecordForm({ ...recordForm, check_in: event.target.value })}
            />
          </Field>
          <Field label="Check out">
            <input
              type="datetime-local"
              className="input"
              value={recordForm.check_out}
              onChange={(event) => setRecordForm({ ...recordForm, check_out: event.target.value })}
            />
          </Field>
          <Field label="Notes" className="sm:col-span-2">
            <input
              className="input"
              value={recordForm.notes}
              onChange={(event) => setRecordForm({ ...recordForm, notes: event.target.value })}
              placeholder="Optional remarks"
            />
          </Field>
        </form>
      </Modal>

      <Modal
        open={bulkOpen}
        onClose={() => setBulkOpen(false)}
        title="Bulk mark attendance"
        description="Creates records for every active employee that has none on the selected day."
        size="sm"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setBulkOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="bulk-form" className="btn-primary" disabled={saving}>
              {saving && <Spinner className="w-4 h-4 text-white" />} Apply
            </button>
          </>
        }
      >
        <form id="bulk-form" onSubmit={submitBulk} className="space-y-4">
          <Field label="Date" required>
            <input
              type="date"
              className="input"
              required
              value={bulkForm.date}
              onChange={(event) => setBulkForm({ ...bulkForm, date: event.target.value })}
            />
          </Field>
          <Field label="Status" required>
            <select
              className="select"
              value={bulkForm.status}
              onChange={(event) => setBulkForm({ ...bulkForm, status: event.target.value })}
            >
              {STATUSES.map((status) => (
                <option key={status} value={status}>
                  {titleCase(status)}
                </option>
              ))}
            </select>
          </Field>
        </form>
      </Modal>
    </div>
  )
}
