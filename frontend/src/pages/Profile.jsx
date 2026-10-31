import { useEffect, useState } from 'react'
import authApi from '../api/authApi'
import employeeApi from '../api/employeeApi'
import { errorMessage } from '../api/axios'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../components/Toast'
import Icon from '../components/Icon'
import { Alert, Avatar, Badge, Field, PageHeader, Spinner, statusTone } from '../components/ui'
import { currency, formatDate, titleCase } from '../lib/format'

export default function Profile() {
  const { user, refreshUser } = useAuth()
  const toast = useToast()
  const [profile, setProfile] = useState({
    first_name: '',
    last_name: '',
    phone: '',
    address: '',
    city: '',
    state: '',
    zip_code: '',
    country: '',
  })
  const [employee, setEmployee] = useState(null)
  const [savingProfile, setSavingProfile] = useState(false)
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '', confirm: '' })
  const [savingPassword, setSavingPassword] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!user) return
    setProfile({
      first_name: user.first_name || '',
      last_name: user.last_name || '',
      phone: user.phone || '',
      address: user.address || '',
      city: user.city || '',
      state: user.state || '',
      zip_code: user.zip_code || '',
      country: user.country || '',
    })
    employeeApi.me().then(setEmployee).catch(() => setEmployee(null))
  }, [user])

  const saveProfile = async (event) => {
    event.preventDefault()
    setSavingProfile(true)
    try {
      await authApi.updateMe(profile)
      await refreshUser()
      toast.success('Profile updated.')
    } catch (err) {
      toast.error(errorMessage(err, 'Could not update your profile.'))
    } finally {
      setSavingProfile(false)
    }
  }

  const changePassword = async (event) => {
    event.preventDefault()
    setError('')
    if (passwords.new_password !== passwords.confirm) {
      setError('New password and confirmation do not match.')
      return
    }
    setSavingPassword(true)
    try {
      await authApi.changePassword({
        current_password: passwords.current_password,
        new_password: passwords.new_password,
      })
      toast.success('Password changed successfully.')
      setPasswords({ current_password: '', new_password: '', confirm: '' })
    } catch (err) {
      setError(errorMessage(err, 'Could not change your password.'))
    } finally {
      setSavingPassword(false)
    }
  }

  return (
    <div>
      <PageHeader title="My profile" description="Manage your personal details and security." />

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-1 space-y-6">
          <div className="card p-6 text-center">
            <Avatar name={user?.full_name || 'User'} size="xl" className="mx-auto" />
            <h2 className="mt-4 text-lg font-bold text-slate-900">{user?.full_name}</h2>
            <p className="text-sm text-slate-500">{user?.email}</p>
            <div className="flex justify-center gap-2 mt-3">
              <Badge tone="indigo">{titleCase(user?.role || '')}</Badge>
              {employee && <Badge tone={statusTone(employee.status)}>{titleCase(employee.status)}</Badge>}
            </div>
            <div className="mt-5 pt-5 border-t border-slate-100 grid grid-cols-2 gap-4 text-left">
              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-400">Employee ID</p>
                <p className="text-sm font-semibold text-slate-800">{employee?.employee_id || '—'}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-400">Joined</p>
                <p className="text-sm font-semibold text-slate-800">{formatDate(employee?.date_of_joining)}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-400">Department</p>
                <p className="text-sm font-semibold text-slate-800">{employee?.department_name || '—'}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-400">Designation</p>
                <p className="text-sm font-semibold text-slate-800">{employee?.designation_title || '—'}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-400">Manager</p>
                <p className="text-sm font-semibold text-slate-800">{employee?.manager_name || '—'}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wide text-slate-400">Base salary</p>
                <p className="text-sm font-semibold text-slate-800">{currency(employee?.base_salary ?? 0)}</p>
              </div>
            </div>
          </div>

          <div className="card p-6">
            <h3 className="text-sm font-semibold text-slate-800 mb-1">Change password</h3>
            <p className="text-xs text-slate-500 mb-4">Use at least 8 characters with a mix of letters and numbers.</p>
            {error && (
              <div className="mb-3">
                <Alert tone="rose" onClose={() => setError('')}>{error}</Alert>
              </div>
            )}
            <form onSubmit={changePassword} className="space-y-3">
              <Field label="Current password" required>
                <input
                  type="password"
                  className="input"
                  required
                  value={passwords.current_password}
                  onChange={(event) => setPasswords({ ...passwords, current_password: event.target.value })}
                />
              </Field>
              <Field label="New password" required>
                <input
                  type="password"
                  className="input"
                  required
                  minLength={8}
                  value={passwords.new_password}
                  onChange={(event) => setPasswords({ ...passwords, new_password: event.target.value })}
                />
              </Field>
              <Field label="Confirm new password" required>
                <input
                  type="password"
                  className="input"
                  required
                  minLength={8}
                  value={passwords.confirm}
                  onChange={(event) => setPasswords({ ...passwords, confirm: event.target.value })}
                />
              </Field>
              <button type="submit" className="btn-primary w-full" disabled={savingPassword}>
                {savingPassword && <Spinner className="w-4 h-4 text-white" />} Update password
              </button>
            </form>
          </div>
        </div>

        <div className="xl:col-span-2 space-y-6">
          <div className="card">
            <div className="card-header">
              <p className="card-title">Personal information</p>
            </div>
            <form onSubmit={saveProfile} className="p-6 grid sm:grid-cols-2 gap-4">
              <Field label="First name" required>
                <input className="input" required value={profile.first_name} onChange={(event) => setProfile({ ...profile, first_name: event.target.value })} />
              </Field>
              <Field label="Last name">
                <input className="input" value={profile.last_name} onChange={(event) => setProfile({ ...profile, last_name: event.target.value })} />
              </Field>
              <Field label="Email" hint="Contact HR to change your login email.">
                <input className="input bg-slate-50" value={user?.email || ''} disabled />
              </Field>
              <Field label="Phone">
                <input className="input" value={profile.phone} onChange={(event) => setProfile({ ...profile, phone: event.target.value })} />
              </Field>
              <Field label="Address" className="sm:col-span-2">
                <input className="input" value={profile.address} onChange={(event) => setProfile({ ...profile, address: event.target.value })} />
              </Field>
              <Field label="City">
                <input className="input" value={profile.city} onChange={(event) => setProfile({ ...profile, city: event.target.value })} />
              </Field>
              <Field label="State">
                <input className="input" value={profile.state} onChange={(event) => setProfile({ ...profile, state: event.target.value })} />
              </Field>
              <Field label="ZIP / PIN">
                <input className="input" value={profile.zip_code} onChange={(event) => setProfile({ ...profile, zip_code: event.target.value })} />
              </Field>
              <Field label="Country">
                <input className="input" value={profile.country} onChange={(event) => setProfile({ ...profile, country: event.target.value })} />
              </Field>
              <div className="sm:col-span-2 flex justify-end">
                <button type="submit" className="btn-primary" disabled={savingProfile}>
                  {savingProfile && <Spinner className="w-4 h-4 text-white" />} Save changes
                </button>
              </div>
            </form>
          </div>

          <div className="card">
            <div className="card-header">
              <p className="card-title">Employment details</p>
              <Badge tone="slate">Read only</Badge>
            </div>
            <div className="p-6 grid sm:grid-cols-2 gap-4">
              {[
                ['Employee ID', employee?.employee_id],
                ['Status', employee ? titleCase(employee.status) : '—'],
                ['Department', employee?.department_name],
                ['Designation', employee?.designation_title],
                ['Employment type', employee ? titleCase(employee.employment_type) : '—'],
                ['Work location', employee?.work_location],
                ['Date of joining', formatDate(employee?.date_of_joining)],
                ['Date of birth', formatDate(employee?.date_of_birth)],
                ['Bank', employee?.bank_name],
                ['IFSC', employee?.ifsc],
                ['Emergency contact', employee?.emergency_contact_name],
                ['Emergency phone', employee?.emergency_contact_phone],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl bg-slate-50 px-4 py-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="text-sm text-slate-800 mt-0.5">{value || '—'}</p>
                </div>
              ))}
            </div>
            {!employee && (
              <div className="px-6 pb-6">
                <Alert tone="amber">
                  No employee profile is linked to your account yet. Ask HR to onboard you.
                </Alert>
              </div>
            )}
          </div>

          <div className="card p-6">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
                <Icon name="shield" className="w-5 h-5" />
              </div>
              <div>
                <p className="text-sm font-semibold text-slate-800">Security & privacy</p>
                <p className="text-xs text-slate-500 mt-1">
                  Your session uses short-lived JWT access tokens with refresh rotation. All
                  write actions are recorded in the audit trail. Contact your administrator for
                  access requests or account deactivation.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
