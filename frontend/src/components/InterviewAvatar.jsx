import InterviewerAvatar from './interview-avatar/InterviewerAvatar'
import './interview-avatar/avatar.css'
import { classNames } from '../lib/format'

export default function InterviewAvatar({ speaking = false, listening = false, viseme = 'sil', emotion = 'neutral', className }) {
  const state = speaking ? 'speaking' : listening ? 'listening' : 'idle'
  return (
    <div
      className={classNames(
        'relative flex items-center justify-center overflow-hidden rounded-3xl bg-gradient-to-b from-slate-100 to-slate-200 ring-1 ring-slate-200 dark:from-zinc-900 dark:to-zinc-950 dark:ring-zinc-800',
        className,
      )}
    >
      {speaking && (
        <span className="voice-pulse pointer-events-none absolute h-40 w-40 rounded-full bg-indigo-400/25 blur-2xl" aria-hidden="true" />
      )}
      <InterviewerAvatar
        viseme={speaking ? viseme : 'sil'}
        emotion={emotion}
        pose="idle"
        avatarState={state}
        className="h-full w-full"
      />
      <span className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-slate-900/70 px-3 py-1 text-[11px] font-semibold text-white backdrop-blur">
        {speaking ? 'Speaking…' : listening ? 'Listening…' : 'AI Interviewer'}
      </span>
    </div>
  )
}
