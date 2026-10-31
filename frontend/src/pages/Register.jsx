import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import authApi from '../api/authApi'
import { errorMessage } from '../api/axios'
import { Alert, Spinner } from '../components/ui'
import Icon from '../components/Icon'

export default function Register() {
  const navigate = useNavigate()
  const [form, setForm] = useState({
    first_name: '',
    last_name: '',
    email: '',
    username: '',
    password: '',
    password_confirm: '',
  })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const update = (key) => (event) => setForm({ ...form, [key]: event.target.value })

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      await authApi.register({
        ...form,
        username: form.username || form.email.split('@')[0],
      })
      navigate('/login', { replace: true, state: { registered: true } })
    } catch (err) {
      setError(errorMessage(err, 'Could not create your account.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-lg">
        <div className="flex items-center gap-3 mb-6">
          <img src="/logo.svg" alt="HRMS" className="w-10 h-10" />
          <div>
            <p className="font-semibold text-slate-900">PeopleHub</p>
            <p className="text-xs text-slate-500">Create your employee account</p>
          </div>
        </div>

        <div className="card p-6">
          <h1 className="text-xl font-bold text-slate-900">Create an account</h1>
          <p className="text-sm text-slate-500 mt-1">
            Your HR administrator will assign your department and salary details.
          </p>

          {error && (
            <div className="mt-4">
              <Alert tone="rose" onClose={() => setError('')}>
                {error}
              </Alert>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">First name</label>
              <input className="input" required value={form.first_name} onChange={update('first_name')} />
            </div>
            <div>
              <label className="label">Last name</label>
              <input className="input" value={form.last_name} onChange={update('last_name')} />
            </div>
            <div className="sm:col-span-2">
              <label className="label">Work email</label>
              <div className="relative">
                <Icon name="mail" className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input type="email" className="input pl-9" required value={form.email} onChange={update('email')} />
              </div>
            </div>
            <div>
              <label className="label">Password</label>
              <input type="password" className="input" required minLength={8} value={form.password} onChange={update('password')} />
            </div>
            <div>
              <label className="label">Confirm password</label>
              <input
                type="password"
                className="input"
                required
                minLength={8}
                value={form.password_confirm}
                onChange={update('password_confirm')}
              />
            </div>
            <div className="sm:col-span-2">
              <button type="submit" className="btn-primary w-full py-2.5" disabled={loading}>
                {loading && <Spinner className="w-4 h-4 text-white" />}
                {loading ? 'Creating account…' : 'Create account'}
              </button>
            </div>
          </form>

          <p className="text-xs text-slate-500 mt-4 text-center">
            Already registered?{' '}
            <Link to="/login" className="font-semibold text-indigo-600 hover:text-indigo-700">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  )
}
