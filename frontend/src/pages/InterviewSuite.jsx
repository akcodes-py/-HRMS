import { useCallback, useEffect, useRef, useState } from 'react'
import api, { errorMessage } from '../api/axios'
import Icon from '../components/Icon'
import InterviewAvatar from '../components/InterviewAvatar'
import { useToast } from '../components/Toast'
import { Alert, Spinner } from '../components/ui'
import { classNames } from '../lib/format'

const TABS = [
  { id: 'voice', label: 'Stage 1: AI Voice Screen' },
  { id: 'technical', label: 'Stage 2: Technical + Video' },
  { id: 'schedule', label: 'Stage 3: Schedule & Offers' },
  { id: 'onboarding', label: 'Onboarding' },
]

const VISEMES = ['A', 'E', 'I', 'O', 'U', 'B_M_P', 'F_V', 'L', 'S_Z']

function useVisemeCycle(speaking) {
  const [viseme, setViseme] = useState('sil')
  useEffect(() => {
    if (!speaking) {
      setViseme('sil')
      return undefined
    }
    let index = 0
    const timer = window.setInterval(() => {
      setViseme(VISEMES[index % VISEMES.length])
      index += 1
    }, 140)
    return () => window.clearInterval(timer)
  }, [speaking])
  return viseme
}

export default function InterviewSuite() {
  const toast = useToast()
  const [tab, setTab] = useState('voice')
  const [screenings, setScreenings] = useState([])
  const [screeningId, setScreeningId] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const [voiceSession, setVoiceSession] = useState(null)
  const [draftAnswer, setDraftAnswer] = useState('')
  const [speaking, setSpeaking] = useState(false)
  const [listening, setListening] = useState(false)
  const [flags, setFlags] = useState([])
  const viseme = useVisemeCycle(speaking)
  const recognitionRef = useRef(null)

  const [techSession, setTechSession] = useState(null)
  const [code, setCode] = useState('')
  const [videoUrl, setVideoUrl] = useState('')
  const [recording, setRecording] = useState(false)
  const mediaRef = useRef(null)
  const chunksRef = useRef([])
  const videoRef = useRef(null)

  const [slots, setSlots] = useState([])
  const [booking, setBooking] = useState(null)
  const [offerOpen, setOfferOpen] = useState(false)
  const [offerEmail, setOfferEmail] = useState('')

  const [plans, setPlans] = useState([])
  const [pastVoice, setPastVoice] = useState([])
  const [pastTech, setPastTech] = useState([])
  const [showPast, setShowPast] = useState(false)
  const [quizAnswers, setQuizAnswers] = useState({})
  const [quizResult, setQuizResult] = useState(null)
  const [checkedItems, setCheckedItems] = useState({})

  const loadScreenings = useCallback(async () => {
    try {
      const { data } = await api.get('/recruiting/screen/')
      const list = Array.isArray(data) ? data : data.results || []
      setScreenings(list)
      if (list.length && !screeningId) setScreeningId(String(list[0].id))
    } catch {
      setScreenings([])
    }
  }, [screeningId])

  const loadSlots = useCallback(async () => {
    try {
      const { data } = await api.get('/recruiting/slots/')
      setSlots(Array.isArray(data) ? data : data.results || [])
    } catch {
      setSlots([])
    }
  }, [])

  const loadPlans = useCallback(async () => {
    try {
      const { data } = await api.get('/onboarding/plans/')
      setPlans(Array.isArray(data) ? data : data.results || [])
    } catch {
      setPlans([])
    }
  }, [])

  useEffect(() => {
    loadScreenings()
    loadSlots()
    loadPlans()
  }, [loadScreenings, loadSlots, loadPlans])

  useEffect(() => {
    if (!screeningId) return
    let cancelled = false
    Promise.all([
      api.get('/recruiting/voice/sessions/', { params: { screening_id: screeningId } }).catch(() => ({ data: [] })),
      api.get('/recruiting/technical/sessions/', { params: { screening_id: screeningId } }).catch(() => ({ data: [] })),
    ]).then(([voiceRes, techRes]) => {
      if (cancelled) return
      setPastVoice(Array.isArray(voiceRes.data) ? voiceRes.data : [])
      setPastTech(Array.isArray(techRes.data) ? techRes.data : [])
    })
    return () => {
      cancelled = true
    }
  }, [screeningId])

  const selectedScreening = screenings.find((s) => String(s.id) === String(screeningId))

  const logIntegrity = useCallback(
    async (event, detail) => {
      const flag = { event, detail, at: new Date().toISOString() }
      setFlags((current) => [...current, flag])
      try {
        await api.post('/recruiting/integrity/', {
          event,
          detail,
          session_label: tab === 'technical' ? 'TechnicalVideoSession' : 'ScreeningSession',
        })
      } catch {
        /* flag kept locally even if the log call fails */
      }
    },
    [tab],
  )

  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden) logIntegrity('tab_switch', 'Tab hidden during interview')
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [logIntegrity])

  const speak = (text) => {
    if (!('speechSynthesis' in window)) return
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.onstart = () => setSpeaking(true)
    utterance.onend = () => setSpeaking(false)
    utterance.onerror = () => setSpeaking(false)
    window.speechSynthesis.speak(utterance)
  }

  const startListening = () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Recognition) {
      toast.error('Speech recognition is not available in this browser — type your answer instead.')
      return
    }
    const recognition = new Recognition()
    recognition.lang = 'en-US'
    recognition.interimResults = true
    recognition.onresult = (event) => {
      const text = Array.from(event.results)
        .map((result) => result[0].transcript)
        .join('')
      setDraftAnswer(text)
    }
    recognition.onstart = () => setListening(true)
    recognition.onend = () => setListening(false)
    recognition.onerror = () => setListening(false)
    recognitionRef.current = recognition
    recognition.start()
  }

  const launchVoice = async () => {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/recruiting/voice/start/', { screening_id: screeningId })
      setVoiceSession(data)
      setFlags([])
      const first = data.questions?.[0]?.text
      if (first) speak(first)
      toast.success('AI voice screen started.')
    } catch (err) {
      setError(errorMessage(err, 'Could not start the voice screen.'))
    } finally {
      setBusy(false)
    }
  }

  const submitAnswer = async () => {
    if (!voiceSession) return
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/recruiting/voice/answer/', {
        session_id: voiceSession.id,
        answer: draftAnswer,
      })
      setVoiceSession(data)
      setDraftAnswer('')
      if (data.followup) {
        speak(data.followup)
      } else if (data.status === 'COMPLETED') {
        toast.success('Voice screen completed — scorecard ready.')
        window.speechSynthesis?.cancel()
        setSpeaking(false)
      } else {
        const next = data.questions?.[data.current_index]?.text
        if (next) speak(next)
      }
    } catch (err) {
      setError(errorMessage(err, 'Could not submit that answer.'))
    } finally {
      setBusy(false)
    }
  }

  const launchTechnical = async () => {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/recruiting/technical/start/', { screening_id: screeningId })
      setTechSession(data)
      toast.success('Technical round started.')
    } catch (err) {
      setError(errorMessage(err, 'Could not start the technical round.'))
    } finally {
      setBusy(false)
    }
  }

  const toggleRecording = async () => {
    if (recording) {
      mediaRef.current?.stop()
      setRecording(false)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true })
      chunksRef.current = []
      const recorder = new MediaRecorder(stream)
      recorder.ondataavailable = (event) => chunksRef.current.push(event.data)
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop())
        const blob = new Blob(chunksRef.current, { type: 'video/webm' })
        setVideoUrl(URL.createObjectURL(blob))
      }
      mediaRef.current = recorder
      recorder.start()
      setRecording(true)
      if (videoRef.current) videoRef.current.srcObject = stream
    } catch {
      toast.error('Camera/mic unavailable — you can still submit the code answer.')
    }
  }

  const submitTechnical = async () => {
    if (!techSession) return
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/recruiting/technical/submit/', {
        session_id: techSession.id,
        code_answer: code,
        video_path: videoUrl ? `media/interviews/candidate-${techSession.id}.webm` : '',
        integrity_flags: flags,
      })
      setTechSession({ ...techSession, ...data })
      toast.success('Technical round submitted.')
    } catch (err) {
      setError(errorMessage(err, 'Could not submit the technical round.'))
    } finally {
      setBusy(false)
    }
  }

  const bookSlot = async (slot) => {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/recruiting/slots/', {
        slot_id: slot.id,
        screening_id: screeningId,
        candidate_name: selectedScreening?.candidate_name || '',
        candidate_email: '',
      })
      setBooking(data)
      loadSlots()
      toast.success('Slot locked — interview scheduled.')
    } catch (err) {
      setError(errorMessage(err, 'That slot was just taken. Please pick another.'))
    } finally {
      setBusy(false)
    }
  }

  const sendOffer = async () => {
    if (!offerEmail.trim()) {
      setError('Enter the candidate email to send the offer letter.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/recruiting/offer/', {
        screening_id: screeningId,
        candidate_email: offerEmail.trim(),
      })
      toast.success(`Offer letter sent to ${offerEmail.trim()}.`)
      await createOnboarding()
    } catch (err) {
      setError(errorMessage(err, 'Could not send the offer letter.'))
    } finally {
      setBusy(false)
    }
  }

  const createOnboarding = async () => {
    setBusy(true)
    setError('')
    try {
      await api.post('/onboarding/plans/', {
        screening_id: screeningId,
        candidate_email: offerEmail.trim() || undefined,
      })
      loadPlans()
      setOfferOpen(false)
      setTab('onboarding')
      toast.success('Onboarding plan created.')
    } catch (err) {
      setError(errorMessage(err, 'Could not create the onboarding plan.'))
    } finally {
      setBusy(false)
    }
  }

  const submitQuiz = async (plan) => {
    setBusy(true)
    setError('')
    try {
      const answers = (plan.quiz || []).map((_, index) => quizAnswers[`${plan.id}-${index}`] ?? -1)
      const { data } = await api.post('/onboarding/quiz/', { plan_id: plan.id, answers })
      setQuizResult({ planId: plan.id, ...data })
      toast.success(`Quiz graded: ${data.quiz_score}/${data.quiz_total}`)
      loadPlans()
    } catch (err) {
      setError(errorMessage(err, 'Could not grade the quiz.'))
    } finally {
      setBusy(false)
    }
  }

  const currentQuestion = voiceSession?.questions?.[voiceSession.current_index]

  return (
    <div className="space-y-4">
      <div>
        <h1 className="flex items-center gap-2.5 text-xl font-bold text-slate-900 dark:text-white">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow-md shadow-indigo-500/25">
            <Icon name="briefcase" className="h-5 w-5" />
          </span>
          Interview Suite
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-zinc-400">
          Three-stage AI hiring pipeline — voice screen, technical + video round, scheduling and onboarding.
        </p>
      </div>

      {error && <Alert tone="rose">{error}</Alert>}

      <div className="flex flex-wrap items-center gap-3">
        <label className="text-sm font-medium text-slate-600 dark:text-zinc-300" htmlFor="suite-candidate">
          Candidate
        </label>
        <select
          id="suite-candidate"
          value={screeningId}
          onChange={(e) => setScreeningId(e.target.value)}
          className="select max-w-xs"
        >
          {screenings.length === 0 && <option value="">No screened candidates yet</option>}
          {screenings.map((item) => (
            <option key={item.id} value={item.id}>
              {item.candidate_name || 'Candidate'} · fit {item.fit_score}
            </option>
          ))}
        </select>
        {flags.length > 0 && (
          <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-bold text-amber-700 ring-1 ring-amber-200">
            {flags.length} integrity flag{flags.length > 1 ? 's' : ''}
          </span>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Interview stages">
        {TABS.map((item) => (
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

      {(pastVoice.length > 0 || pastTech.length > 0) && (
        <div className="card no-lift p-4">
          <button
            type="button"
            onClick={() => setShowPast((v) => !v)}
            className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-zinc-100"
            aria-expanded={showPast}
          >
            <Icon name={showPast ? 'chevronDown' : 'chevronRight'} className="h-4 w-4 text-indigo-500" />
            Completed sessions for this candidate ({pastVoice.length + pastTech.length})
          </button>
          {showPast && (
            <div className="mt-3 space-y-4">
              {pastVoice.map((session) => (
                <div key={`v-${session.id}`} className="rounded-xl bg-slate-50 p-4 dark:bg-zinc-800">
                  <p className="text-sm font-bold text-slate-900 dark:text-white">
                    Voice screen · Technical {session.technical_score} · Clarity {session.clarity_score} · {session.recommendation?.replaceAll('_', ' ')}
                  </p>
                  <div className="mt-2 max-h-44 space-y-1 overflow-y-auto">
                    {(session.transcript || []).map((line, index) => (
                      <p key={index} className="text-sm text-slate-600 dark:text-zinc-300">
                        <span className="font-semibold">{line.speaker === 'interviewer' ? 'AI: ' : 'Candidate: '}</span>
                        {line.text}
                      </p>
                    ))}
                  </div>
                </div>
              ))}
              {pastTech.map((session) => (
                <div key={`t-${session.id}`} className="rounded-xl bg-slate-50 p-4 dark:bg-zinc-800">
                  <p className="text-sm font-bold text-slate-900 dark:text-white">
                    Technical · Score {session.technical_score} · Communication {session.communication_score} · {session.recommendation?.replaceAll('_', ' ')}
                  </p>
                  {session.code_answer && (
                    <pre className="mt-2 max-h-36 overflow-auto rounded-lg bg-slate-900 p-3 font-mono text-xs text-emerald-200">{session.code_answer}</pre>
                  )}
                  {(session.integrity_flags || []).length > 0 && (
                    <p className="mt-2 text-xs font-semibold text-amber-600">
                      Integrity flags: {session.integrity_flags.map((f) => (typeof f === 'string' ? f : f.event)).join(', ')}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'voice' && (
        <div className="grid gap-4 xl:grid-cols-2">
          <InterviewAvatar speaking={speaking} listening={listening} viseme={viseme} className="min-h-[420px]" />
          <section className="card no-lift p-5">
            {!voiceSession ? (
              <div className="flex h-full flex-col items-start justify-center gap-3">
                <h2 className="text-base font-bold text-slate-900 dark:text-white">Stage 1 — AI voice screen</h2>
                <p className="text-sm leading-relaxed text-slate-500 dark:text-zinc-400">
                  Five deterministic questions (technical gaps from the resume screen + behavioral), spoken by the AI interviewer.
                  Answers are transcribed live; short answers get one follow-up.
                </p>
                <button type="button" onClick={launchVoice} disabled={busy || !screeningId} className="btn-primary disabled:opacity-50">
                  {busy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="sparkles" className="h-4 w-4" />}
                  Launch AI Screen
                </button>
              </div>
            ) : voiceSession.status === 'COMPLETED' ? (
              <div className="space-y-3">
                <h2 className="text-base font-bold text-slate-900 dark:text-white">Scorecard — {voiceSession.candidate_name}</h2>
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-slate-50 p-3 dark:bg-zinc-800">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Technical</p>
                    <p className="text-2xl font-extrabold tabular-nums text-slate-900 dark:text-white">{voiceSession.technical_score}</p>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3 dark:bg-zinc-800">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Clarity</p>
                    <p className="text-2xl font-extrabold tabular-nums text-slate-900 dark:text-white">{voiceSession.clarity_score}</p>
                  </div>
                </div>
                <span className="inline-flex rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700 ring-1 ring-indigo-200">
                  {voiceSession.recommendation?.replaceAll('_', ' ')}
                </span>
                {(voiceSession.evidence_quotes || []).map((quote) => (
                  <p key={quote} className="rounded-lg bg-slate-50 px-3 py-2 text-sm italic text-slate-600 dark:bg-zinc-800 dark:text-zinc-300">“{quote}”</p>
                ))}
                <button type="button" onClick={() => setTab('technical')} className="btn-primary">
                  Continue to Stage 2 <Icon name="chevronRight" className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Question {(voiceSession.current_index || 0) + 1} of {(voiceSession.questions || []).length}
                </p>
                <p className="text-base font-semibold leading-relaxed text-slate-900 dark:text-white">{currentQuestion?.text}</p>
                <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-xl bg-slate-50 p-3 dark:bg-zinc-800">
                  {(voiceSession.transcript || []).map((line, index) => (
                    <p key={index} className="text-sm text-slate-600 dark:text-zinc-300">
                      <span className="font-semibold">{line.speaker === 'interviewer' ? 'AI: ' : 'Candidate: '}</span>
                      {line.text}
                    </p>
                  ))}
                </div>
                <textarea
                  value={draftAnswer}
                  onChange={(e) => setDraftAnswer(e.target.value)}
                  rows={4}
                  placeholder="Type your answer, or use the microphone…"
                  className="input resize-y"
                  aria-label="Your answer"
                />
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={submitAnswer} disabled={busy || !draftAnswer.trim()} className="btn-primary disabled:opacity-50">
                    {busy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="send" className="h-4 w-4" />}
                    Submit answer
                  </button>
                  <button type="button" onClick={startListening} className="btn-secondary">
                    <Icon name="mic" className="h-4 w-4" /> Speak answer
                  </button>
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {tab === 'technical' && (
        <div className="grid gap-4 xl:grid-cols-2">
          <section className="card no-lift p-5">
            {!techSession ? (
              <div className="flex h-full flex-col items-start justify-center gap-3">
                <h2 className="text-base font-bold text-slate-900 dark:text-white">Stage 2 — Technical + video</h2>
                <p className="text-sm leading-relaxed text-slate-500 dark:text-zinc-400">
                  Timed coding task on the left, a 60–90 second video explanation on the right. Tab switches and large pastes are flagged.
                </p>
                <button type="button" onClick={launchTechnical} disabled={busy || !screeningId} className="btn-primary disabled:opacity-50">
                  Start technical round
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="rounded-xl bg-indigo-50 px-3 py-2.5 text-sm leading-relaxed text-indigo-900 dark:bg-indigo-500/10 dark:text-indigo-200">
                  {techSession.task_prompt}
                </p>
                <textarea
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  onPaste={(e) => {
                    const text = e.clipboardData.getData('text')
                    if (text.length > 400) logIntegrity('large_paste', `${text.length} chars pasted`)
                  }}
                  rows={14}
                  spellCheck={false}
                  placeholder="Write your solution here…"
                  className="input resize-y font-mono text-[13px]"
                  aria-label="Code answer"
                />
                {techSession.status === 'COMPLETED' ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700 ring-1 ring-emerald-200">
                      Technical {techSession.technical_score} · Communication {techSession.communication_score} · {techSession.recommendation?.replaceAll('_', ' ')}
                    </span>
                    <button type="button" onClick={() => setOfferOpen(true)} className="btn-primary">
                      Draft offer letter
                    </button>
                  </div>
                ) : (
                  <button type="button" onClick={submitTechnical} disabled={busy} className="btn-primary disabled:opacity-50">
                    {busy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="check" className="h-4 w-4" />}
                    Submit technical round
                  </button>
                )}
              </div>
            )}
          </section>
          <section className="card no-lift p-5">
            <h2 className="mb-3 text-sm font-semibold text-slate-800 dark:text-zinc-100">Video explanation</h2>
            {videoUrl && !recording ? (
              <video src={videoUrl} controls className="w-full rounded-xl bg-black" />
            ) : (
              <video ref={videoRef} autoPlay muted playsInline className="aspect-video w-full rounded-xl bg-black" />
            )}
            <div className="mt-3 flex items-center gap-2">
              <button type="button" onClick={toggleRecording} className={recording ? 'btn-danger' : 'btn-secondary'}>
                <Icon name="mic" className="h-4 w-4" /> {recording ? 'Stop recording' : 'Record 60–90s clip'}
              </button>
              {recording && <span className="flex items-center gap-1.5 text-xs font-semibold text-rose-600"><span className="h-2 w-2 animate-pulse rounded-full bg-rose-500" /> Recording…</span>}
            </div>
            <p className="mt-2 text-xs text-slate-400">The clip is previewed locally and referenced on submission. Integrity flags: {flags.length}</p>
          </section>
        </div>
      )}

      {tab === 'schedule' && (
        <section className="card no-lift p-5">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">Stage 3 — Schedule final interview</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-zinc-400">
            Slots lock atomically — the first booking wins and a calendar-ready meeting link is generated.
          </p>
          {booking && (
            <div className="modal-in mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
              <p className="font-semibold">Interview locked for {booking.candidate_name || 'candidate'}</p>
              <p className="mt-1 font-mono text-xs">{booking.meeting_link}</p>
              <p className="mt-1 text-xs">{new Date(booking.starts_at).toLocaleString()}</p>
            </div>
          )}
          <div className="mt-4 grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
            {slots.length === 0 && <p className="text-sm text-slate-400">No open slots for this tenant yet.</p>}
            {slots.map((slot) => (
              <button
                key={slot.id}
                type="button"
                onClick={() => bookSlot(slot)}
                disabled={busy}
                className="rounded-2xl border border-slate-200 bg-white p-3.5 text-left shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900"
              >
                <p className="text-sm font-bold text-slate-900 dark:text-white">{new Date(slot.starts_at).toLocaleString()}</p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">{slot.interviewer_name || 'Hiring panel'} · {slot.status}</p>
              </button>
            ))}
          </div>
        </section>
      )}

      {tab === 'onboarding' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={createOnboarding} disabled={busy || !screeningId} className="btn-primary disabled:opacity-50">
              <Icon name="check" className="h-4 w-4" /> Hire &amp; Onboard selected candidate
            </button>
            <button type="button" onClick={loadPlans} className="btn-secondary">
              <Icon name="refresh" className="h-4 w-4" /> Refresh plans
            </button>
          </div>
          {plans.length === 0 && (
            <section className="card no-lift p-8 text-center text-sm text-slate-400">
              No onboarding plans yet. Hire a finalist to generate the 30-day checklist, policy quiz and learning tasks.
            </section>
          )}
          {plans.map((plan) => (
            <section key={plan.id} className="card no-lift p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-slate-900 dark:text-white">{plan.candidate_name || 'New hire'} — 30-day onboarding</h2>
                <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 ring-1 ring-indigo-200">
                  Quiz {plan.quiz_score}/{plan.quiz_total}
                </span>
              </div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-zinc-800">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-500"
                  style={{ width: `${plan.checklist?.length ? (Object.values(checkedItems).filter(Boolean).length / plan.checklist.length) * 100 : 0}%` }}
                />
              </div>
              <ul className="mt-4 space-y-1.5">
                {(plan.checklist || []).map((item, index) => {
                  const key = `${plan.id}-${index}`
                  const done = checkedItems[key] || item.done
                  return (
                    <li key={key}>
                      <label className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm text-slate-700 transition hover:bg-slate-50 dark:text-zinc-200 dark:hover:bg-zinc-800">
                        <input
                          type="checkbox"
                          checked={!!done}
                          onChange={(e) => setCheckedItems((current) => ({ ...current, [key]: e.target.checked }))}
                          className="h-4 w-4 accent-indigo-600"
                        />
                        <span className={done ? 'text-slate-400 line-through' : ''}>{item.label}</span>
                      </label>
                    </li>
                  )
                })}
              </ul>
              {(plan.learning_tasks || []).length > 0 && (
                <div className="mt-4">
                  <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">Skill-gap learning tasks</p>
                  <div className="flex flex-wrap gap-1.5">
                    {plan.learning_tasks.map((task) => (
                      <span key={task.skill} className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700 ring-1 ring-amber-200" title={task.reason}>
                        {task.module}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {(plan.quiz || []).length > 0 && (
                <div className="mt-5 space-y-4 border-t border-slate-100 pt-4 dark:border-zinc-800">
                  <p className="text-sm font-semibold text-slate-800 dark:text-zinc-100">Day-1 policy micro-quiz</p>
                  {plan.quiz.map((question, qIndex) => {
                    const result = quizResult?.planId === plan.id ? quizResult.results?.[qIndex] : null
                    return (
                      <div key={qIndex}>
                        <p className="text-sm font-medium text-slate-800 dark:text-zinc-100">{question.question}</p>
                        <div className="mt-1.5 flex flex-wrap gap-1.5">
                          {(question.options || []).map((option, oIndex) => {
                            const chosen = quizAnswers[`${plan.id}-${qIndex}`] === oIndex
                            const isCorrect = result && result.correct_index === oIndex
                            const isWrong = result && chosen && !result.correct
                            return (
                              <button
                                key={oIndex}
                                type="button"
                                onClick={() => setQuizAnswers((current) => ({ ...current, [`${plan.id}-${qIndex}`]: oIndex }))}
                                className={classNames(
                                  'rounded-full px-3 py-1.5 text-xs font-medium ring-1 transition-all duration-200 hover:scale-[1.03]',
                                  isCorrect
                                    ? 'bg-emerald-50 text-emerald-700 ring-emerald-300'
                                    : isWrong
                                      ? 'bg-rose-50 text-rose-700 ring-rose-300'
                                      : chosen
                                        ? 'bg-indigo-50 text-indigo-700 ring-indigo-300'
                                        : 'bg-white text-slate-600 ring-slate-200 hover:bg-slate-50 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-700',
                                )}
                              >
                                {option}
                              </button>
                            )
                          })}
                        </div>
                        {question.citation && <p className="mt-1 font-mono text-[11px] text-slate-400">{question.citation}</p>}
                      </div>
                    )
                  })}
                  <button type="button" onClick={() => submitQuiz(plan)} disabled={busy} className="btn-primary disabled:opacity-50">
                    Grade quiz
                  </button>
                </div>
              )}
            </section>
          ))}
        </div>
      )}

      {offerOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Draft offer letter">
          <div className="absolute inset-0 bg-slate-900/60 backdrop-blur-sm" onClick={() => setOfferOpen(false)} />
          <div className="card no-lift modal-in relative w-full max-w-lg p-6">
            <h2 className="text-base font-bold text-slate-900 dark:text-white">Draft offer letter (HITL)</h2>
            <p className="mt-3 whitespace-pre-line rounded-xl bg-slate-50 p-4 text-sm leading-relaxed text-slate-700 dark:bg-zinc-800 dark:text-zinc-200">
              {`Dear ${selectedScreening?.candidate_name || 'Candidate'},\n\nWe are delighted to offer you the role based on your interview performance. Our HR team will share the detailed compensation letter and onboarding schedule shortly.\n\nWelcome aboard,\nPeopleOS HR`}
            </p>
            <div className="mt-4">
              <label className="label" htmlFor="offer-email">Candidate email</label>
              <input
                id="offer-email"
                type="email"
                value={offerEmail}
                onChange={(e) => setOfferEmail(e.target.value)}
                placeholder="candidate@example.com"
                className="input"
              />
            </div>
            <div className="mt-4 flex gap-2">
              <button type="button" onClick={sendOffer} disabled={busy} className="btn-primary disabled:opacity-50">
                {busy ? <Spinner className="h-4 w-4 text-white" /> : <Icon name="send" className="h-4 w-4" />}
                Confirm &amp; Send Offer
              </button>
              <button type="button" onClick={() => setOfferOpen(false)} className="btn-secondary">
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
