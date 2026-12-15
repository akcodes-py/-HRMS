import { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from '../api/axios'
import Icon from '../components/Icon'
import { useToast } from '../components/Toast'
import { useAuth } from '../context/AuthContext'
import { Alert, PageHeader, Spinner } from '../components/ui'
import { classNames } from '../lib/format'

export default function Meetings() {
  const { user } = useAuth()
  const toast = useToast()
  const [tab, setTab] = useState('mine')
  const [mine, setMine] = useState([])
  const [all, setAll] = useState([])
  const [slots, setSlots] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [candidateName, setCandidateName] = useState('')
  const [candidateEmail, setCandidateEmail] = useState('')
  const [meetingTitle, setMeetingTitle] = useState('')
  const [google, setGoogle] = useState(null)
  const [googleBusy, setGoogleBusy] = useState(false)
  const isHrAdmin = user?.role === 'HR' || user?.role === 'ADMIN'

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [mineRes, slotsRes, googleRes] = await Promise.all([
        api.get('/meetings/mine/'),
        api.get('/recruiting/slots/'),
        api.get('/meetings/google/status/').catch(() => ({ data: null })),
      ])
      setMine(Array.isArray(mineRes.data) ? mineRes.data : mineRes.data.results || [])
      setSlots(Array.isArray(slotsRes.data) ? slotsRes.data : slotsRes.data.results || [])
      setGoogle(googleRes.data || null)
      if (isHrAdmin) {
        const allRes = await api.get('/meetings/all/').catch(() => ({ data: [] }))
        setAll(Array.isArray(allRes.data) ? allRes.data : allRes.data.results || [])
      }
    } catch (err) {
      setError(errorMessage(err, 'Unable to load meetings.'))
    } finally {
      setLoading(false)
    }
  }, [isHrAdmin])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    if (params.get('google') === 'connected') {
      toast.success('Google Calendar connected.')
      window.history.replaceState({}, '', window.location.pathname)
    }
  }, [toast])

  const connectGoogle = async () => {
    setGoogleBusy(true)
    setError('')
    try {
      const { data } = await api.get('/meetings/google/connect/')
      window.location.href = data.auth_url
    } catch (err) {
      setError(errorMessage(err, 'Google Calendar OAuth is not configured yet.'))
    } finally {
      setGoogleBusy(false)
    }
  }

  const disconnectGoogle = async () => {
    setGoogleBusy(true)
    setError('')
    try {
      await api.post('/meetings/google/disconnect/', {})
      toast.success('Google Calendar disconnected.')
      load()
    } catch (err) {
      setError(errorMessage(err, 'Could not disconnect Google Calendar.'))
    } finally {
      setGoogleBusy(false)
    }
  }

  const book = async (slot) => {
    setBusy(true)
    setError('')
    try {
      await api.post('/meetings/book/', {
        slot_id: slot.id,
        title: meetingTitle || 'Workspace meeting',
        candidate_name: candidateName || user?.full_name || '',
        candidate_email: candidateEmail || user?.email || '',
      })
      toast.success('Meeting booked — slot locked.')
      load()
    } catch (err) {
      setError(errorMessage(err, 'That slot was just taken. Please pick another.'))
    } finally {
      setBusy(false)
    }
  }

  const cancel = async (booking) => {
    setBusy(true)
    setError('')
    try {
      await api.post(`/meetings/${booking.id}/cancel/`, {})
      toast.success('Meeting cancelled — slot reopened.')
      load()
    } catch (err) {
      setError(errorMessage(err, 'Could not cancel that meeting.'))
    } finally {
      setBusy(false)
    }
  }

  const renderBooking = (booking) => (
    <div key={booking.id} className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-md dark:border-zinc-800 dark:bg-zinc-900">
      <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300">
        <Icon name="calendar" className="h-5 w-5" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-bold text-slate-900 dark:text-white">
          {booking.title || 'Workspace meeting'} · {booking.interviewer_name || 'Host'}
        </p>
        <p className="text-xs text-slate-500 dark:text-zinc-400">
          {new Date(booking.starts_at).toLocaleString()} — {new Date(booking.ends_at).toLocaleTimeString()}
        </p>
        {booking.meeting_link && (
          <a href={booking.meeting_link} target="_blank" rel="noreferrer" className="mt-0.5 block truncate font-mono text-[11px] text-indigo-600 hover:underline dark:text-indigo-300">
            {booking.meeting_link}
          </a>
        )}
      </div>
      <button type="button" onClick={() => cancel(booking)} disabled={busy} className="btn-danger btn-sm disabled:opacity-50">
        Cancel
      </button>
    </div>
  )

  return (
    <div className="space-y-4">
      <PageHeader
        title="CredMeet"
        description="Workspace meetings for everyone. Book a slot, cancel it, or connect Google Calendar. HR and Admin also see all tenant bookings."
        actions={
          <button type="button" className="btn-secondary" onClick={load}>
            <Icon name="refresh" className="w-4 h-4" /> Refresh
          </button>
        }
      />

      {error && <Alert tone="rose">{error}</Alert>}

      <section className="card no-lift flex flex-wrap items-center gap-3 p-4">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300">
          <Icon name="calendar" className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-bold text-slate-900 dark:text-white">Google Calendar</p>
          <p className="text-xs text-slate-500 dark:text-zinc-400">
            {google?.connected
              ? `Connected as ${google.connected_email || 'your Google account'} — bookings sync to your calendar.`
              : google?.configured
                ? 'Not connected. Connect to sync your CredMeet bookings to Google Calendar.'
                : 'OAuth not configured yet. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in the backend environment.'}
          </p>
        </div>
        {google?.connected ? (
          <button
            type="button"
            onClick={disconnectGoogle}
            disabled={googleBusy}
            className="btn-secondary btn-sm disabled:opacity-50"
          >
            Disconnect
          </button>
        ) : (
          <button
            type="button"
            onClick={connectGoogle}
            disabled={googleBusy || !google?.configured}
            className="btn-primary btn-sm disabled:opacity-50"
          >
            {googleBusy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="calendar" className="h-4 w-4" />}
            Connect Google Calendar
          </button>
        )}
      </section>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Meeting views">
        {[
          { id: 'mine', label: 'My Meetings' },
          { id: 'book', label: 'Book a Slot' },
          ...(isHrAdmin ? [{ id: 'all', label: 'All Tenant Meetings' }] : []),
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
            className={classNames(
              'rounded-full px-3.5 py-2 text-sm font-semibold ring-1 transition-all duration-200 active:scale-[0.98]',
              tab === item.id
                ? 'bg-slate-900 text-white ring-slate-900 dark:bg-white dark:text-zinc-900 dark:ring-white'
                : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-800 dark:hover:bg-zinc-800',
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="card flex h-[40vh] items-center justify-center">
          <div className="flex items-center gap-3 text-sm text-slate-500">
            <Spinner /> Loading meetings…
          </div>
        </div>
      ) : tab === 'mine' ? (
        <div className="space-y-2.5">
          {mine.length === 0 && (
            <section className="card no-lift p-8 text-center text-sm text-slate-400">
              No meetings yet. Book a slot to get started.
            </section>
          )}
          {mine.map(renderBooking)}
        </div>
      ) : tab === 'book' ? (
        <div className="space-y-4">
          <section className="card no-lift grid gap-3 p-5 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="label" htmlFor="meet-title">Meeting title</label>
              <input
                id="meet-title"
                value={meetingTitle}
                onChange={(e) => setMeetingTitle(e.target.value)}
                placeholder="e.g. Sprint planning"
                className="input"
              />
            </div>
            <div>
              <label className="label" htmlFor="meet-name">Your name</label>
              <input
                id="meet-name"
                value={candidateName}
                onChange={(e) => setCandidateName(e.target.value)}
                placeholder={user?.full_name || 'Your name'}
                className="input"
              />
            </div>
            <div>
              <label className="label" htmlFor="meet-email">Email for confirmation</label>
              <input
                id="meet-email"
                type="email"
                value={candidateEmail}
                onChange={(e) => setCandidateEmail(e.target.value)}
                placeholder={user?.email || 'you@company.com'}
                className="input"
              />
            </div>
          </section>
          <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
            {slots.length === 0 && (
              <p className="text-sm text-slate-400">No open slots for this tenant yet. HR can add slots from the Interview Suite seed.</p>
            )}
            {slots.map((slot) => (
              <button
                key={slot.id}
                type="button"
                onClick={() => book(slot)}
                disabled={busy}
                className="rounded-2xl border border-slate-200 bg-white p-3.5 text-left shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900"
              >
                <p className="text-sm font-bold text-slate-900 dark:text-white">{new Date(slot.starts_at).toLocaleString()}</p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">{slot.interviewer_name || 'Hiring panel'} · Open</p>
                <span className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 dark:text-indigo-300">
                  <Icon name="calendar" className="h-3.5 w-3.5" /> Book this slot
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-2.5">
          {all.length === 0 && (
            <section className="card no-lift p-8 text-center text-sm text-slate-400">
              No tenant bookings yet.
            </section>
          )}
          {all.map(renderBooking)}
        </div>
      )}
    </div>
  )
}
