import { useEffect } from 'react'
import Icon from './Icon'
import { classNames, initials } from '../lib/format'

export function Spinner({ className = 'w-5 h-5' }) {
  return (
    <svg className={classNames('animate-spin text-indigo-600', className)} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-80" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
    </svg>
  )
}

const avatarTones = [
  'bg-indigo-100 text-indigo-700',
  'bg-emerald-100 text-emerald-700',
  'bg-amber-100 text-amber-700',
  'bg-sky-100 text-sky-700',
  'bg-rose-100 text-rose-700',
  'bg-violet-100 text-violet-700',
]

export function Avatar({ name = '', src, size = 'md', className }) {
  const sizes = {
    xs: 'w-7 h-7 text-[10px]',
    sm: 'w-9 h-9 text-xs',
    md: 'w-10 h-10 text-sm',
    lg: 'w-14 h-14 text-base',
    xl: 'w-20 h-20 text-xl',
  }
  const tone = avatarTones[(name.charCodeAt(0) || 0) % avatarTones.length]
  return (
    <div
      className={classNames(
        'shrink-0 rounded-full flex items-center justify-center font-semibold overflow-hidden',
        sizes[size],
        !src && tone,
        className,
      )}
    >
      {src ? <img src={src} alt={name} className="w-full h-full object-cover" /> : initials(name)}
    </div>
  )
}

const tones = {
  slate: 'bg-slate-100 text-slate-700',
  indigo: 'bg-indigo-50 text-indigo-700',
  emerald: 'bg-emerald-50 text-emerald-700',
  amber: 'bg-amber-50 text-amber-700',
  rose: 'bg-rose-50 text-rose-700',
  sky: 'bg-sky-50 text-sky-700',
  violet: 'bg-violet-50 text-violet-700',
}

export function Badge({ tone = 'slate', children, dot = false, className }) {
  return (
    <span className={classNames('badge', tones[tone] || tones.slate, className)}>
      {dot && <span className="w-1.5 h-1.5 rounded-full bg-current opacity-70" />}
      {children}
    </span>
  )
}

export const statusTone = (status = '') => {
  const map = {
    ACTIVE: 'emerald',
    PRESENT: 'emerald',
    PAID: 'emerald',
    APPROVED: 'emerald',
    HIRED: 'emerald',
    PUBLISHED: 'emerald',
    OPEN: 'emerald',
    PROBATION: 'amber',
    LATE: 'amber',
    PENDING: 'amber',
    DRAFT: 'slate',
    ON_HOLD: 'amber',
    ON_LEAVE: 'sky',
    WFH: 'sky',
    INTERVIEW: 'sky',
    SCREENING: 'sky',
    LEAVE: 'sky',
    HALF_DAY: 'amber',
    ABSENT: 'rose',
    REJECTED: 'rose',
    RESIGNED: 'slate',
    TERMINATED: 'rose',
    CLOSED: 'slate',
    CANCELLED: 'slate',
    PROCESSED: 'indigo',
    OFFER: 'violet',
    APPLIED: 'slate',
    NOT_MARKED: 'slate',
  }
  return map[status] || 'slate'
}

export function StatCard({ label, value, hint, icon, tone = 'indigo', loading }) {
  const toneMap = {
    indigo: 'bg-indigo-50 text-indigo-600',
    emerald: 'bg-emerald-50 text-emerald-600',
    amber: 'bg-amber-50 text-amber-600',
    rose: 'bg-rose-50 text-rose-600',
    sky: 'bg-sky-50 text-sky-600',
    violet: 'bg-violet-50 text-violet-600',
  }
  return (
    <div className="card p-5 flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        {loading ? (
          <div className="skeleton h-8 w-24 mt-2" />
        ) : (
          <p className="text-2xl font-bold text-slate-900 mt-1.5 truncate">{value}</p>
        )}
        {hint && <p className="text-xs text-slate-500 mt-1.5">{hint}</p>}
      </div>
      {icon && (
        <div className={classNames('w-11 h-11 rounded-xl flex items-center justify-center shrink-0', toneMap[tone])}>
          <Icon name={icon} className="w-5.5 h-5.5" />
        </div>
      )}
    </div>
  )
}

export function EmptyState({ icon = 'sparkles', title = 'Nothing here yet', description, action }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6">
      <div className="w-12 h-12 rounded-2xl bg-slate-100 text-slate-400 flex items-center justify-center mb-3">
        <Icon name={icon} className="w-6 h-6" />
      </div>
      <p className="font-semibold text-slate-800">{title}</p>
      {description && <p className="text-sm text-slate-500 mt-1 max-w-sm">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Modal({ open, onClose, title, description, children, footer, size = 'md' }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (event) => event.key === 'Escape' && onClose?.()
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [open, onClose])

  if (!open) return null
  const sizes = { sm: 'max-w-md', md: 'max-w-2xl', lg: 'max-w-4xl', xl: 'max-w-6xl' }

  return (
    <div className="fixed inset-0 z-50 flex items-start sm:items-center justify-center p-4 sm:p-6">
      <div className="absolute inset-0 bg-slate-900/50 backdrop-blur-sm" onClick={onClose} />
      <div
        className={classNames(
          'relative w-full bg-white rounded-2xl shadow-2xl max-h-[92vh] flex flex-col',
          sizes[size],
        )}
        role="dialog"
        aria-modal="true"
      >
        <div className="flex items-start justify-between gap-4 px-6 py-4 border-b border-slate-100">
          <div>
            <h2 className="text-base font-semibold text-slate-900">{title}</h2>
            {description && <p className="text-xs text-slate-500 mt-0.5">{description}</p>}
          </div>
          <button type="button" onClick={onClose} className="btn-ghost -mr-2 -mt-1 p-2" aria-label="Close">
            <Icon name="x" className="w-5 h-5" />
          </button>
        </div>
        <div className="px-6 py-5 overflow-y-auto">{children}</div>
        {footer && <div className="px-6 py-4 border-t border-slate-100 flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  )
}

export function ConfirmDialog({ open, onClose, onConfirm, title = 'Are you sure?', message, confirmLabel = 'Confirm', loading, danger = true }) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      size="sm"
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={loading}>
            Cancel
          </button>
          <button
            type="button"
            className={danger ? 'btn-danger' : 'btn-primary'}
            onClick={onConfirm}
            disabled={loading}
          >
            {loading && <Spinner className="w-4 h-4 text-white" />}
            {confirmLabel}
          </button>
        </>
      }
    >
      <p className="text-sm text-slate-600">{message}</p>
    </Modal>
  )
}

export function Pagination({ page = 1, pages = 1, count = 0, onChange, pageSize }) {
  if (!count) return null
  const start = (page - 1) * (pageSize || 20) + 1
  const end = Math.min(page * (pageSize || 20), count)
  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-3 px-4 py-3 border-t border-slate-100">
      <p className="text-xs text-slate-500">
        Showing <span className="font-semibold text-slate-700">{start}-{end}</span> of{' '}
        <span className="font-semibold text-slate-700">{count}</span>
      </p>
      <div className="flex items-center gap-1.5">
        <button type="button" className="btn-secondary btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          <Icon name="chevronLeft" className="w-4 h-4" /> Prev
        </button>
        <span className="text-xs text-slate-500 px-2">
          Page {page} / {Math.max(1, pages)}
        </span>
        <button type="button" className="btn-secondary btn-sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Next <Icon name="chevronRight" className="w-4 h-4" />
        </button>
      </div>
    </div>
  )
}

export function PageHeader({ title, description, actions, breadcrumb }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between mb-6">
      <div>
        {breadcrumb && <p className="text-xs font-medium text-slate-400 mb-1">{breadcrumb}</p>}
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">{title}</h1>
        {description && <p className="text-sm text-slate-500 mt-1">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Tabs({ tabs, active, onChange }) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-slate-200 mb-5">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          type="button"
          onClick={() => onChange(tab.value)}
          className={classNames(
            'px-4 py-2.5 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors',
            active === tab.value
              ? 'border-indigo-600 text-indigo-700'
              : 'border-transparent text-slate-500 hover:text-slate-700',
          )}
        >
          {tab.label}
          {tab.count !== undefined && (
            <span className="ml-1.5 text-xs text-slate-400">({tab.count})</span>
          )}
        </button>
      ))}
    </div>
  )
}

export function ProgressBar({ value = 0, tone = 'indigo', className }) {
  const toneMap = {
    indigo: 'bg-indigo-500',
    emerald: 'bg-emerald-500',
    amber: 'bg-amber-500',
    rose: 'bg-rose-500',
    sky: 'bg-sky-500',
  }
  return (
    <div className={classNames('h-2 w-full rounded-full bg-slate-100 overflow-hidden', className)}>
      <div
        className={classNames('h-full rounded-full transition-all', toneMap[tone])}
        style={{ width: `${Math.min(100, Math.max(0, value))}%` }}
      />
    </div>
  )
}

export function Alert({ tone = 'rose', title, children, onClose }) {
  const map = {
    rose: 'bg-rose-50 border-rose-200 text-rose-800',
    amber: 'bg-amber-50 border-amber-200 text-amber-800',
    emerald: 'bg-emerald-50 border-emerald-200 text-emerald-800',
    indigo: 'bg-indigo-50 border-indigo-200 text-indigo-800',
  }
  return (
    <div className={classNames('rounded-xl border px-4 py-3 text-sm flex items-start gap-2', map[tone])}>
      <div className="flex-1">
        {title && <p className="font-semibold">{title}</p>}
        <div>{children}</div>
      </div>
      {onClose && (
        <button type="button" onClick={onClose} className="opacity-60 hover:opacity-100">
          <Icon name="x" className="w-4 h-4" />
        </button>
      )}
    </div>
  )
}

export function LoadingRows({ rows = 6, cols = 5 }) {
  return (
    <div className="p-4 space-y-3">
      {Array.from({ length: rows }).map((_, rowIndex) => (
        <div key={rowIndex} className="grid gap-3" style={{ gridTemplateColumns: `repeat(${cols}, 1fr)` }}>
          {Array.from({ length: cols }).map((__, colIndex) => (
            <div key={colIndex} className="skeleton h-5" />
          ))}
        </div>
      ))}
    </div>
  )
}

export function Field({ label, error, hint, required, children, className }) {
  return (
    <div className={className}>
      {label && (
        <label className="label">
          {label} {required && <span className="text-rose-500">*</span>}
        </label>
      )}
      {children}
      {hint && !error && <p className="text-[11px] text-slate-400 mt-1">{hint}</p>}
      {error && <p className="text-[11px] text-rose-600 mt-1">{error}</p>}
    </div>
  )
}
