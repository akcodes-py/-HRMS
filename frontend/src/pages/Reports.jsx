import { useCallback, useEffect, useMemo, useState } from 'react'
import reportApi from '../api/reportApi'
import { errorMessage } from '../api/axios'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Badge,
  EmptyState,
  PageHeader,
  ProgressBar,
  Spinner,
  StatCard,
} from '../components/ui'
import { compactCurrency, currency, formatDate, monthShort, titleCase } from '../lib/format'

const toCsv = (rows, headers) => {
  const escape = (value) => `"${String(value ?? '').replaceAll('"', '""')}"`
  return [headers.map(escape).join(','), ...rows.map((row) => row.map(escape).join(','))].join('\n')
}

const download = (filename, content) => {
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export default function Reports() {
  const toast = useToast()
  const [headcount, setHeadcount] = useState(null)
  const [payroll, setPayroll] = useState(null)
  const [attendance, setAttendance] = useState(null)
  const [cost, setCost] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [headcountData, payrollData, attendanceData, costData] = await Promise.all([
        reportApi.headcount(),
        reportApi.payrollTrend(),
        reportApi.attendanceTrend({ days: 30 }),
        reportApi.departmentCost(),
      ])
      setHeadcount(headcountData)
      setPayroll(payrollData)
      setAttendance(attendanceData)
      setCost(costData)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load reports.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const payrollMax = useMemo(
    () => Math.max(1, ...(payroll?.runs || []).map((run) => Number(run.net))),
    [payroll],
  )
  const attendanceMax = useMemo(
    () =>
      Math.max(
        1,
        ...(attendance?.results || []).map((row) => row.present + row.absent + row.leave),
      ),
    [attendance],
  )
  const totalCost = useMemo(
    () => (cost?.results || []).reduce((sum, row) => sum + Number(row.monthly_cost || 0), 0),
    [cost],
  )

  const exportHeadcount = () => {
    const rows = (headcount?.by_department || []).map((row) => [row.department__name || 'Unassigned', row.count])
    download('headcount-by-department.csv', toCsv(rows, ['Department', 'Headcount']))
    toast.success('Headcount report exported.')
  }

  const exportPayroll = () => {
    const rows = (payroll?.runs || []).map((run) => [run.label, run.gross, run.deductions, run.net, run.status])
    download('payroll-trend.csv', toCsv(rows, ['Period', 'Gross', 'Deductions', 'Net', 'Status']))
    toast.success('Payroll report exported.')
  }

  if (loading && !headcount) {
    return (
      <div className="flex flex-col items-center justify-center py-32 gap-3">
        <Spinner className="w-8 h-8" />
        <p className="text-sm text-slate-500">Crunching the numbers…</p>
      </div>
    )
  }

  if (error) {
    return (
      <Alert tone="rose" title="Reports unavailable">
        {error}
      </Alert>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & analytics"
        description="Headcount, cost and attendance insights for better people decisions."
        actions={
          <>
            <button type="button" className="btn-secondary" onClick={exportHeadcount}>
              <Icon name="download" className="w-4 h-4" /> Headcount CSV
            </button>
            <button type="button" className="btn-secondary" onClick={exportPayroll}>
              <Icon name="download" className="w-4 h-4" /> Payroll CSV
            </button>
            <button type="button" className="btn-primary" onClick={load}>
              <Icon name="refresh" className="w-4 h-4" /> Refresh
            </button>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total headcount" value={headcount?.total ?? 0} icon="users" tone="indigo" hint={`${headcount?.by_department?.length ?? 0} departments`} />
        <StatCard label="Monthly payroll cost" value={compactCurrency(totalCost)} icon="wallet" tone="violet" hint="Active base salaries" />
        <StatCard label="Average net pay" value={currency(payroll?.average_net_pay ?? 0)} icon="chart" tone="emerald" hint={`${payroll?.total_payslips ?? 0} payslips generated`} />
        <StatCard label="Attendance rows (30d)" value={attendance?.results?.length ?? 0} icon="clock" tone="sky" hint="Days with records" />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <div className="card">
          <div className="card-header">
            <div>
              <p className="card-title">Payroll trend</p>
              <p className="text-xs text-slate-500">Net pay per processed cycle</p>
            </div>
            <Badge tone="violet">{payroll?.runs?.length ?? 0} runs</Badge>
          </div>
          <div className="p-5">
            {!payroll?.runs?.length ? (
              <EmptyState icon="wallet" title="No payroll history" />
            ) : (
              <div className="flex items-end gap-2 h-48">
                {payroll.runs.map((run) => (
                  <div key={`${run.year}-${run.month}`} className="flex-1 group relative flex flex-col items-center justify-end h-full">
                    <div className="w-full bg-gradient-to-t from-indigo-500 to-violet-400 rounded-t-md" style={{ height: `${Math.max(4, (Number(run.net) / payrollMax) * 100)}%` }} />
                    <span className="text-[10px] text-slate-400 mt-1.5">{monthShort(run.month)}</span>
                    <div className="absolute -top-8 hidden group-hover:block bg-slate-900 text-white text-[10px] rounded px-2 py-1 whitespace-nowrap z-10">
                      {compactCurrency(run.net)} net
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <p className="card-title">Attendance (last 30 days)</p>
              <p className="text-xs text-slate-500">Present vs leave vs absent</p>
            </div>
          </div>
          <div className="p-5">
            {!attendance?.results?.length ? (
              <EmptyState icon="clock" title="No attendance data" />
            ) : (
              <div className="flex items-end gap-1 h-48">
                {attendance.results.map((row) => {
                  const total = row.present + row.absent + row.leave
                  return (
                    <div key={row.date} className="flex-1 group relative flex items-end h-full">
                      <div className="w-full rounded-t-sm overflow-hidden" style={{ height: `${Math.max(3, (total / attendanceMax) * 100)}%` }}>
                        <div className="bg-emerald-500" style={{ height: `${(row.present / Math.max(total, 1)) * 100}%` }} />
                        <div className="bg-amber-400" style={{ height: `${(row.leave / Math.max(total, 1)) * 100}%` }} />
                        <div className="bg-rose-400" style={{ height: `${(row.absent / Math.max(total, 1)) * 100}%` }} />
                      </div>
                      <div className="absolute -top-8 hidden group-hover:block bg-slate-900 text-white text-[10px] rounded px-2 py-1 whitespace-nowrap z-10">
                        {formatDate(row.date)}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="card">
          <div className="card-header">
            <p className="card-title">Headcount by department</p>
          </div>
          <div className="p-5 space-y-4">
            {(headcount?.by_department || []).map((row) => {
              const max = Math.max(1, ...(headcount?.by_department || []).map((item) => item.count))
              return (
                <div key={row.department__name || 'none'}>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span className="font-medium text-slate-700">{row.department__name || 'Unassigned'}</span>
                    <span className="text-slate-500">{row.count}</span>
                  </div>
                  <ProgressBar value={(row.count / max) * 100} />
                </div>
              )
            })}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <p className="card-title">Employment mix</p>
          </div>
          <div className="p-5 space-y-3">
            {(headcount?.by_type || []).map((row) => (
              <div key={row.employment_type} className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-2.5">
                <span className="text-sm text-slate-600">{titleCase(row.employment_type)}</span>
                <Badge tone="indigo">{row.count}</Badge>
              </div>
            ))}
            <div className="pt-3 border-t border-slate-100 space-y-2">
              {(headcount?.by_status || []).map((row) => (
                <div key={row.status} className="flex items-center justify-between text-sm">
                  <span className="text-slate-500">{titleCase(row.status)}</span>
                  <span className="font-semibold text-slate-800">{row.count}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <p className="card-title">Cost by department</p>
            <Badge tone="violet">{compactCurrency(totalCost)}</Badge>
          </div>
          <div className="p-5">
            {(cost?.results || []).length === 0 ? (
              <EmptyState icon="chart" title="No cost data" />
            ) : (
              <table className="w-full text-sm">
                <tbody className="divide-y divide-slate-100">
                  {cost.results.map((row) => (
                    <tr key={row.department__name || 'none'}>
                      <td className="py-2.5 text-slate-600">{row.department__name || 'Unassigned'}</td>
                      <td className="py-2.5 text-center text-xs text-slate-400">{row.headcount}</td>
                      <td className="py-2.5 text-right font-semibold text-slate-800">{compactCurrency(row.monthly_cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <p className="card-title">Joiners by month</p>
            <p className="text-xs text-slate-500">{headcount?.year}</p>
          </div>
        </div>
        <div className="p-5">
          <div className="flex items-end gap-2 h-40">
            {(headcount?.monthly || []).map((row) => {
              const max = Math.max(1, ...(headcount?.monthly || []).map((item) => item.joiners))
              return (
                <div key={row.month} className="flex-1 flex flex-col items-center justify-end h-full">
                  <div className="w-full max-w-[28px] bg-sky-400 rounded-t-md" style={{ height: `${Math.max(2, (row.joiners / max) * 100)}%` }} title={`${row.joiners} joiners`} />
                  <span className="text-[10px] text-slate-400 mt-1.5">{monthShort(row.month)}</span>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
