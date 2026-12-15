import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import api, { errorMessage } from '../api/axios'
import Icon from '../components/Icon'
import ThemeToggle, { useTheme } from '../components/ThemeToggle'
import { Alert, Spinner } from '../components/ui'
import { useToast } from '../components/Toast'
import { classNames } from '../lib/format'

function strengthOf(password) {
  let score = 0
  if (password.length >= 8) score += 1
  if (password.length >= 12) score += 1
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1
  if (/\d/.test(password)) score += 1
  if (/[^A-Za-z0-9]/.test(password)) score += 1
  return score
}

const STRENGTH_LABELS = ['Too weak', 'Weak', 'Fair', 'Good', 'Strong', 'Excellent']
const STRENGTH_BARS = ['bg-rose-500', 'bg-rose-400', 'bg-amber-400', 'bg-lime-500', 'bg-emerald-500', 'bg-emerald-600']

export default function ForgotPassword() {
  const navigate = useNavigate()
  const toast = useToast()
  const [dark, setDark] = useTheme()
  const [step, setStep] = useState(1)
  const [email, setEmail] = useState('')
  const [otpDigits, setOtpDigits] = useState(['', '', '', '', '', ''])
  const [resetToken, setResetToken] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [countdown, setCountdown] = useState(0)
  const otpRefs = useRef([])

  useEffect(() => {
    if (countdown <= 0) return undefined
    const timer = window.setInterval(() => setCountdown((v) => Math.max(0, v - 1)), 1000)
    return () => window.clearInterval(timer)
  }, [countdown])

  const requestOtp = async (event) => {
    event?.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.post('/auth/forgot-password/request-otp/', { email })
      setStep(2)
      setCountdown(60)
      toast.success('OTP sent — check your email.')
    } catch (err) {
      setError(errorMessage(err, 'Could not send the code. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  const onOtpChange = (index, value) => {
    const digits = value.replace(/\D/g, '')
    if (!digits) {
      const next = [...otpDigits]
      next[index] = ''
      setOtpDigits(next)
      return
    }
    const next = [...otpDigits]
    let cursor = index
    for (const digit of digits.slice(0, 6 - index)) {
      next[cursor] = digit
      cursor += 1
    }
    setOtpDigits(next)
    const focusIndex = Math.min(5, index + digits.length)
    otpRefs.current[focusIndex]?.focus()
  }

  const onOtpKeyDown = (index, event) => {
    if (event.key === 'Backspace' && !otpDigits[index] && index > 0) {
      otpRefs.current[index - 1]?.focus()
    }
  }

  const verifyOtp = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/auth/forgot-password/verify-otp/', {
        email,
        otp: otpDigits.join(''),
      })
      setResetToken(data.reset_token)
      setStep(3)
      toast.success('Code verified.')
    } catch (err) {
      setError(errorMessage(err, 'Incorrect code. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  const resetPassword = async (event) => {
    event.preventDefault()
    if (password !== confirm) {
      setError('Passwords do not match.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/auth/forgot-password/reset-password/', {
        email,
        reset_token: resetToken,
        new_password: password,
      })
      toast.success('Password updated. Please sign in.')
      navigate('/login')
    } catch (err) {
      setError(errorMessage(err, 'Could not reset your password.'))
    } finally {
      setBusy(false)
    }
  }

  const strength = strengthOf(password)

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10 dark:bg-zinc-950">
      <div className="absolute right-4 top-4">
        <ThemeToggle dark={dark} onToggle={() => setDark((v) => !v)} />
      </div>
      <div className="pointer-events-none absolute left-1/2 top-1/2 h-96 w-96 -translate-x-1/2 -translate-y-1/2 rounded-full bg-indigo-400/20 blur-3xl" aria-hidden="true" />
      <div className="card no-lift modal-in relative w-full max-w-md p-7">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-lg shadow-indigo-500/25">
            <Icon name="shield" className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-bold text-slate-900 dark:text-white">Reset your password</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-zinc-400">
            {step === 1 && 'Enter your work email and we will send a 6-digit code.'}
            {step === 2 && `Enter the code sent to ${email}.`}
            {step === 3 && 'Choose a new password.'}
          </p>
        </div>

        <div className="mb-6 flex items-center gap-2" aria-hidden="true">
          {[1, 2, 3].map((item) => (
            <span
              key={item}
              className={classNames(
                'h-1.5 flex-1 rounded-full transition-colors duration-300',
                step >= item ? 'bg-indigo-500' : 'bg-slate-200 dark:bg-zinc-800',
              )}
            />
          ))}
        </div>

        {error && (
          <div className="mb-4">
            <Alert tone="rose">{error}</Alert>
          </div>
        )}

        {step === 1 && (
          <form onSubmit={requestOtp} className="space-y-4">
            <div>
              <label className="label" htmlFor="fp-email">Work email</label>
              <input
                id="fp-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="input"
                autoComplete="email"
              />
            </div>
            <button type="submit" disabled={busy} className="btn-primary w-full py-2.5 disabled:opacity-50">
              {busy && <Spinner className="h-4 w-4 text-white" />}
              {busy ? 'Sending…' : 'Send OTP'}
            </button>
          </form>
        )}

        {step === 2 && (
          <form onSubmit={verifyOtp} className="space-y-4">
            <div className="flex justify-center gap-2">
              {otpDigits.map((digit, index) => (
                <input
                  key={index}
                  ref={(el) => { otpRefs.current[index] = el }}
                  value={digit}
                  onChange={(e) => onOtpChange(index, e.target.value)}
                  onKeyDown={(e) => onOtpKeyDown(index, e)}
                  onPaste={(e) => {
                    e.preventDefault()
                    onOtpChange(0, e.clipboardData.getData('text'))
                  }}
                  inputMode="numeric"
                  autoComplete={index === 0 ? 'one-time-code' : 'off'}
                  aria-label={`Digit ${index + 1}`}
                  className="input h-14 w-12 text-center text-xl font-bold tabular-nums"
                  maxLength={6}
                />
              ))}
            </div>
            <button type="submit" disabled={busy || otpDigits.some((d) => !d)} className="btn-primary w-full py-2.5 disabled:opacity-50">
              {busy && <Spinner className="h-4 w-4 text-white" />}
              {busy ? 'Verifying…' : 'Verify code'}
            </button>
            <p className="text-center text-xs text-slate-500 dark:text-zinc-400">
              Didn&apos;t get it?{' '}
              {countdown > 0 ? (
                <span className="font-semibold tabular-nums">Resend in {countdown}s</span>
              ) : (
                <button type="button" onClick={() => requestOtp()} className="font-semibold text-indigo-600 hover:text-indigo-700">
                  Resend OTP
                </button>
              )}
            </p>
          </form>
        )}

        {step === 3 && (
          <form onSubmit={resetPassword} className="space-y-4">
            <div>
              <label className="label" htmlFor="fp-new">New password</label>
              <input
                id="fp-new"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="input"
                autoComplete="new-password"
              />
              <div className="mt-2 flex items-center gap-2">
                <div className="flex flex-1 gap-1">
                  {[0, 1, 2, 3, 4].map((bar) => (
                    <span
                      key={bar}
                      className={classNames(
                        'h-1.5 flex-1 rounded-full transition-colors',
                        bar < strength ? STRENGTH_BARS[strength] : 'bg-slate-200 dark:bg-zinc-800',
                      )}
                    />
                  ))}
                </div>
                <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">{STRENGTH_LABELS[strength]}</span>
              </div>
            </div>
            <div>
              <label className="label" htmlFor="fp-confirm">Confirm new password</label>
              <input
                id="fp-confirm"
                type="password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder="Repeat the new password"
                className="input"
                autoComplete="new-password"
              />
            </div>
            <button type="submit" disabled={busy} className="btn-primary w-full py-2.5 disabled:opacity-50">
              {busy && <Spinner className="h-4 w-4 text-white" />}
              {busy ? 'Updating…' : 'Reset password'}
            </button>
          </form>
        )}

        <p className="mt-6 text-center text-xs text-slate-400 dark:text-zinc-500">
          <Link to="/login" className="font-semibold text-indigo-600 hover:text-indigo-700">Back to sign in</Link>
          {' · '}Snapdeal, Unicommerce &amp; Stellaro data shown is fictional demo data.
        </p>
      </div>
    </div>
  )
}
