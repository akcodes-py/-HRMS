import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import attendanceApi from '../api/attendanceApi'
import reportApi from '../api/reportApi'
import { errorMessage } from '../api/axios'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import {
  Alert,
  Badge,
  EmptyState,
  ProgressBar,
  Spinner,
  StatCard,
} from '../components/ui'
import { compactCurrency, formatDate, formatTime, monthShort, relativeTime } from '../lib/format'

export default function Dashboard() {
  const { user, canManage } = useAuth()
  const toast = useToast()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [today, setToday] = useState(null)
  const [punching, setPunching] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [dashboard, todayRecord] = await Promise.all([
        reportApi.dashboard(),
        attendanceApi.today().catch(() => null),
      ])
      setData(dashboard)
      setToday(todayRecord)
    } catch (err) {
      setError(errorMessage(err, 'Unable to load the dashboard.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const punch = async (type) => {
    setPunching(true)
    try {
      if (type === 'in') {
        await attendanceApi.checkIn()
        toast.success('Checked in. Have a productive day!')
      } else {
        await attendanceApi.checkOut()
        toast.success('Checked out. See you tomorrow!')
      }
      await load()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setPunching(false)
    }
  }

  const trendMax = useMemo(() => {
    const rows = data?.charts?.attendance_trend || []
    return Math.max(1, ...rows.map((row) => row.present + row.absent + row.leave))
  }, [data])

  const headcountMax = useMemo(() => {
    const rows = data?.charts?.headcount_by_department || []
    return Math.max(1, ...rows.map((row) => row.count))
  }, [data])

  if (loading && !data) {
    return (
      <div className="flex flex-col items-center justify-center py-32 gap-3">
        <Spinner className="w-8 h-8" />
        <p className="text-sm text-slate-500">Loading your dashboard…</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="max-w-xl">
        <Alert tone="rose" title="Dashboard unavailable">
          {error}
          <button type="button" onClick={load} className="ml-2 underline font-semibold">
            Retry
          </button>
        </Alert>
      </div>
    )
  }

  const isEmployee = user?.role === 'EMPLOYEE'
  const myToday = data?.me?.today
  const recorded = today?.record || myToday
  const checkedIn = myToday?.checked_in || recorded?.check_in
  const checkedOut = myToday?.checked_out || recorded?.check_out

  return (
    <div className="space-y-6">
      <div className="card overflow-hidden">
        <div className="bg-gradient-to-r from-slate-900 via-slate-900 to-indigo-950 px-6 py-6 text-white">
          <div className="flex flex-col lg:flex-row lg:items-center gap-6 justify-between">
            <div>
              <p className="text-xs uppercase tracking-widest text-indigo-300 font-semibold">
                {formatDate(new Date())}
              </p>
              <h1 className="text-2xl font-bold mt-1">
                Good to see you, {user?.first_name || user?.username} 👋
              </h1>
              <p className="text-sm text-slate-300 mt-1">
                {data.today.present} people are in today · {data.today.attendance_rate}% attendance
              </p>
            </div>

            <div className="flex items-center gap-3 bg-white/5 border border-white/10 rounded-2xl px-4 py-3">
              <div className="text-center px-2">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Check in</p>
                <p className="text-sm font-semibold">
                  {recorded?.check_in ? formatTime(recorded.check_in) : '—'}
                </p>
              </div>
              <div className="w-px h-8 bg-white/10" />
              <div className="text-center px-2">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Check out</p>
                <p className="text-sm font-semibold">
                  {recorded?.check_out ? formatTime(recorded.check_out) : '—'}
                </p>
              </div>
              <div className="w-px h-8 bg-white/10" />
              <div className="text-center px-2">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Hours</p>
                <p className="text-sm font-semibold">{recorded?.worked_hours ?? 0}h</p>
              </div>
              {user?.employee_id && (
                <button
                  type="button"
                  onClick={() => punch(checkedIn ? 'out' : 'in')}
                  disabled={punching || (checkedIn && checkedOut)}
                  className="btn bg-white text-slate-900 hover:bg-slate-100 ml-2"
                >
                  {punching && <Spinner className="w-4 h-4" />}
                  {!checkedIn ? 'Check in' : checkedOut ? 'Done for today' : 'Check out'}
                </button>
              )}
            </div>
          </div>
        </div>

        {!user?.employee_id && (
          <div className="px-6 py-3 bg-amber-50 border-t border-amber-100 text-xs text-amber-800 flex items-center gap-2">
            <Icon name="bell" className="w-4 h-4" />
            Your account has no employee profile yet. Ask HR to link your profile to enable attendance.
          </div>
        )}
      </div>

      {isEmployee ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="My leave balance"
            value={`${data.me?.leave_balance?.CASUAL ?? 0} casual`}
            hint={`${data.me?.leave_balance?.SICK ?? 0} sick · ${data.me?.leave_balance?.EARNED ?? 0} earned left`}
            icon="calendar"
            tone="indigo"
          />
          <StatCard
            label="My attendance today"
            value={myToday?.status?.replaceAll('_', ' ') || 'Not marked'}
            hint={`${myToday?.worked_hours ?? 0} hours logged`}
            icon="clock"
            tone="emerald"
          />
          <StatCard
            label="My pending requests"
            value={data.me?.pending_my_requests ?? 0}
            hint={`${data.me?.approved_leaves_this_year ?? 0} approved this year`}
            icon="check"
            tone="amber"
          />
          <Link to="/natt-ai" className="card block p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Quick Natt AI</p>
            <p className="mt-2 flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
              <Icon name="sparkles" className="h-5 w-5 text-indigo-500" /> Ask anything about HR
            </p>
            <p className="mt-1 text-xs text-slate-500">Leave, attendance, payslips &amp; policy — scoped to you.</p>
          </Link>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Headcount"
            value={data.company.active_employees}
            hint={`${data.company.probation} on probation · ${data.company.departments} departments`}
            icon="users"
            tone="indigo"
          />
          <StatCard
            label="Present today"
            value={`${data.today.present}/${data.company.active_employees}`}
            hint={`${data.today.late} late · ${data.today.not_marked} not marked`}
            icon="clock"
            tone="emerald"
          />
          <StatCard
            label="Pending approvals"
            value={data.pending_actions.leave_requests}
            hint={`${data.pending_actions.applications} candidates in pipeline`}
            icon="calendar"
            tone="amber"
          />
          <StatCard
            label="Monthly payroll"
            value={compactCurrency(data.company.monthly_payroll_cost)}
            hint={
              Number(data.company.monthly_payroll_cost) > 0
                ? data.payroll.last_run
                  ? `${monthShort(data.payroll.last_run)} ${data.payroll.last_run_year} · ${data.payroll.payslip_count || data.company.active_employees} employees`
                  : `${data.company.active_employees} employees · base salaries`
                : 'No payroll processed yet'
            }
            icon="wallet"
            tone="violet"
          />
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-3">
        {!isEmployee && (
        <>
        <div className="card xl:col-span-2">
          <div className="card-header">
            <div>
              <p className="card-title">Attendance trend</p>
              <p className="text-xs text-slate-500">Present, absent and on leave — last 30 days</p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-slate-500">
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500" />Present</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-400" />Leave</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-400" />Absent</span>
            </div>
          </div>
          <div className="p-5">
            {data.charts.attendance_trend.length === 0 ? (
              <EmptyState icon="chart" title="No attendance yet" description="Trends appear once attendance is recorded." />
            ) : (
              <div className="flex items-end gap-1.5 h-44">
                {data.charts.attendance_trend.map((row) => {
                  const total = row.present + row.absent + row.leave
                  const height = Math.max(4, (total / trendMax) * 100)
                  return (
                    <div key={row.date} className="flex-1 group relative flex items-end h-full">
                      <div className="w-full rounded-t-md overflow-hidden" style={{ height: `${height}%` }}>
                        <div className="bg-emerald-500" style={{ height: `${(row.present / Math.max(total, 1)) * 100}%` }} />
                        <div className="bg-amber-400" style={{ height: `${(row.leave / Math.max(total, 1)) * 100}%` }} />
                        <div className="bg-rose-400" style={{ height: `${(row.absent / Math.max(total, 1)) * 100}%` }} />
                      </div>
                      <div className="absolute -top-9 left-1/2 -translate-x-1/2 hidden group-hover:block bg-slate-900 text-white text-[10px] rounded px-2 py-1 whitespace-nowrap z-10">
                        {formatDate(row.date)} · {row.present} present
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <p className="card-title">Headcount by department</p>
            <Link to="/departments" className="text-xs font-semibold text-indigo-600 hover:text-indigo-700">
              Manage
            </Link>
          </div>
          <div className="p-5 space-y-4">
            {data.charts.headcount_by_department.length === 0 ? (
              <EmptyState icon="building" title="No departments yet" />
            ) : (
              data.charts.headcount_by_department.map((row) => (
                <div key={row.department__name || 'unassigned'}>
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-medium text-slate-700">{row.department__name || 'Unassigned'}</span>
                    <span className="text-slate-500">{row.count}</span>
                  </div>
                  <ProgressBar value={(row.count / headcountMax) * 100} />
                </div>
              ))
            )}
          </div>
        </div>
        </>
        )}
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        {!isEmployee && (
        <div className="card">
          <div className="card-header">
            <p className="card-title">Needs attention</p>
          </div>
          <div className="divide-y divide-slate-100">
            {[
              {
                label: 'Leave requests awaiting approval',
                value: data.pending_actions.leave_requests,
                to: '/leaves',
                icon: 'calendar',
                tone: 'amber',
              },
              {
                label: 'Open job positions',
                value: data.pending_actions.open_jobs,
                to: '/recruitment',
                icon: 'briefcase',
                tone: 'indigo',
              },
              {
                label: 'Candidates in pipeline',
                value: data.pending_actions.applications,
                to: '/recruitment',
                icon: 'users',
                tone: 'violet',
              },
              {
                label: 'Attendance not marked today',
                value: data.today.not_marked,
                to: '/attendance',
                icon: 'clock',
                tone: 'rose',
              },
            ].map((item) => (
              <Link key={item.label} to={item.to} className="flex items-center gap-3 px-5 py-3.5 hover:bg-slate-50 transition-colors">
                <span
                  className={`w-9 h-9 rounded-lg flex items-center justify-center ${
                    item.tone === 'amber'
                      ? 'bg-amber-50 text-amber-600'
                      : item.tone === 'rose'
                        ? 'bg-rose-50 text-rose-600'
                        : item.tone === 'violet'
                          ? 'bg-violet-50 text-violet-600'
                          : 'bg-indigo-50 text-indigo-600'
                  }`}
                >
                  <Icon name={item.icon} className="w-4 h-4" />
                </span>
                <span className="flex-1 text-sm text-slate-700">{item.label}</span>
                <span className="text-sm font-bold text-slate-900">{item.value}</span>
                <Icon name="chevronRight" className="w-4 h-4 text-slate-300" />
              </Link>
            ))}
          </div>
        </div>

        )}
        <div className={isEmployee ? 'card xl:col-span-3' : 'card'}>
          <div className="card-header">
            <p className="card-title">Recent activity</p>
            {canManage && (
              <Link to="/audit-logs" className="text-xs font-semibold text-indigo-600 hover:text-indigo-700">
                View all
              </Link>
            )}
          </div>
          <div className="p-5">
            {data.recent_activity.length === 0 ? (
              <EmptyState icon="shield" title="No activity yet" />
            ) : (
              <ol className="space-y-4">
                {data.recent_activity.slice(0, 6).map((entry) => (
                  <li key={entry.id} className="flex gap-3">
                    <div className="w-8 h-8 rounded-full bg-slate-100 text-slate-500 flex items-center justify-center shrink-0">
                      <Icon name="shield" className="w-3.5 h-3.5" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm text-slate-700 leading-snug dark:text-zinc-200">
                        {entry.description || `${entry.actor || entry.user_name || 'Someone'} ${entry.action?.toLowerCase() || ''}`}
                      </p>
                      <p className="text-[11px] text-slate-400 mt-0.5">{relativeTime(entry.created_at)}</p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>

        {!isEmployee && (
        <div className="card">
          <div className="card-header">
            <p className="card-title">Upcoming birthdays</p>
            <Badge tone="violet" dot>
              {data.upcoming_birthdays.length} soon
            </Badge>
          </div>
          <div className="p-5">
            {data.upcoming_birthdays.length === 0 ? (
              <EmptyState icon="sparkles" title="No birthdays in the next 45 days" />
            ) : (
              <ul className="space-y-3.5">
                {data.upcoming_birthdays.map((person) => (
                  <li key={person.id} className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-full bg-gradient-to-br from-indigo-100 to-violet-100 text-indigo-700 flex items-center justify-center text-xs font-bold">
                      {person.name.split(' ').map((part) => part[0]).slice(0, 2).join('')}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-slate-800 truncate">{person.name}</p>
                      <p className="text-[11px] text-slate-500">{formatDate(person.date_of_birth)}</p>
                    </div>
                    <Badge tone={person.days_until <= 7 ? 'amber' : 'slate'}>
                      {person.days_until === 0 ? 'Today 🎉' : `in ${person.days_until}d`}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        {(isEmployee
          ? [
              { to: '/natt-ai', icon: 'sparkles', title: 'Ask Natt AI', text: 'Leave, attendance, payslips and policy — scoped to you.' },
              { to: '/leaves', icon: 'calendar', title: 'My leave', text: 'Request time off and track approvals.' },
              { to: '/meetings', icon: 'calendar', title: 'CredMeet', text: 'Book and manage your meetings.' },
            ]
          : [
              { to: '/employees', icon: 'users', title: 'Employee directory', text: 'Search people, view profiles and org structure.' },
              { to: '/payroll', icon: 'wallet', title: 'Run payroll', text: 'Generate payslips from attendance in one click.' },
              { to: '/reports', icon: 'chart', title: 'People analytics', text: 'Headcount, cost and attendance insights.' },
            ]
        ).map((tile) => (
          <Link key={tile.to} to={tile.to} className="card p-5 hover:border-indigo-200 hover:shadow-md transition-all group">
            <div className="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center mb-3 group-hover:bg-indigo-600 group-hover:text-white transition-colors">
              <Icon name={tile.icon} className="w-5 h-5" />
            </div>
            <p className="font-semibold text-slate-800 flex items-center gap-1">
              {tile.title}
              <Icon name="chevronRight" className="w-4 h-4 text-slate-300 group-hover:text-indigo-500 transition-colors" />
            </p>
            <p className="text-xs text-slate-500 mt-1">{tile.text}</p>
          </Link>
        ))}
      </div>
    </div>
  )
}
