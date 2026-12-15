import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { errorMessage } from '../api/axios'
import Icon from '../components/Icon'
import { Alert, Spinner } from '../components/ui'

const DEMO_ACCOUNTS = [
  { label: 'Snapdeal HR', email: 'priya.nair@snapdeal.demo', password: 'Hr@12345' },
  { label: 'Unicommerce HR', email: 'kavita.rao@unicommerce.demo', password: 'Hr@12345' },
  { label: 'Stellaro HR', email: 'meera.joshi@stellaro.demo', password: 'Hr@12345' },
  { label: 'Employee', email: 'arjun.mehta@snapdeal.demo', password: 'Employee@12345' },
]

export default function Login() {
  const { login, user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  useEffect(() => {
    if (user) navigate(location.state?.from || '/dashboard', { replace: true })
  }, [user, navigate, location.state])

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(form)
      navigate(location.state?.from || '/dashboard', { replace: true })
    } catch (err) {
      setError(errorMessage(err, 'Unable to sign in with those credentials.'))
    } finally {
      setLoading(false)
    }
  }

  const fillDemo = (account) => {
    setForm({ email: account.email, password: account.password })
    setError('')
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between bg-slate-900 text-white p-12 relative overflow-hidden">
        <div className="absolute -top-24 -right-24 w-96 h-96 rounded-full bg-indigo-600/20 blur-3xl" />
        <div className="absolute bottom-0 -left-24 w-96 h-96 rounded-full bg-violet-600/20 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <img src="/logo.svg" alt="HRMS" className="w-10 h-10" />
          <div>
            <p className="font-semibold">PeopleOS</p>
            <p className="text-xs text-slate-400">HRMS suite</p>
          </div>
        </div>

        <div className="relative max-w-md">
          <h1 className="text-4xl font-bold leading-tight">
            Everything your people team needs, in one place.
          </h1>
          <p className="mt-4 text-slate-300">
            Employees, attendance, leave, payroll and hiring — connected, audited and
            ready on day one.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-slate-300">
            {[
              'Employee directory with org chart & documents',
              'Attendance with check-in, overtime and leave sync',
              'One-click payroll runs and downloadable payslips',
              'Recruitment pipeline plus a full audit trail',
            ].map((item) => (
              <li key={item} className="flex items-start gap-3">
                <span className="mt-0.5 w-5 h-5 rounded-full bg-emerald-500/15 text-emerald-400 flex items-center justify-center shrink-0">
                  <Icon name="check" className="w-3 h-3" />
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-slate-500">
          © {new Date().getFullYear()} Acme Corp. Demo environment.
        </p>
      </div>

      <div className="flex items-center justify-center p-6 sm:p-12 bg-slate-50">
        <div className="w-full max-w-md">
          <div className="lg:hidden flex items-center gap-3 mb-8">
            <img src="/logo.svg" alt="HRMS" className="w-10 h-10" />
            <div>
              <p className="font-semibold text-slate-900">PeopleOS</p>
              <p className="text-xs text-slate-500">HRMS suite</p>
            </div>
          </div>

          <h2 className="text-2xl font-bold text-slate-900">Welcome back</h2>
          <p className="text-sm text-slate-500 mt-1">Sign in to your workspace to continue.</p>

          {error && (
            <div className="mt-5">
              <Alert tone="rose" onClose={() => setError('')}>
                {error}
              </Alert>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="label" htmlFor="email">
                Work email
              </label>
              <div className="relative">
                <Icon name="mail" className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  className="input pl-9"
                  placeholder="you@company.com"
                  value={form.email}
                  onChange={(event) => setForm({ ...form, email: event.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="label" htmlFor="password">
                Password
              </label>
              <div className="relative">
                <Icon name="shield" className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  autoComplete="current-password"
                  className="input pl-9 pr-10"
                  placeholder="••••••••"
                  value={form.password}
                  onChange={(event) => setForm({ ...form, password: event.target.value })}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-slate-500 hover:text-slate-700"
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </div>

            <div className="flex justify-end">
              <Link to="/forgot-password" className="text-xs font-semibold text-indigo-600 hover:text-indigo-700">
                Forgot password?
              </Link>
            </div>

            <button type="submit" className="btn-primary w-full py-2.5" disabled={loading}>
              {loading && <Spinner className="w-4 h-4 text-white" />}
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          <div className="mt-6">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 mb-2">
              Demo accounts
            </p>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  onClick={() => fillDemo(account)}
                  className="btn-secondary btn-sm justify-start"
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-indigo-500" />
                  {account.label}
                </button>
              ))}
            </div>
          </div>

          <p className="text-xs text-slate-500 mt-6 text-center">
            New to the company?{' '}
            <Link to="/register" className="font-semibold text-indigo-600 hover:text-indigo-700">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  )
}
