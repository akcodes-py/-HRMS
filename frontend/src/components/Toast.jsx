import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import Icon from './Icon'
import { classNames } from '../lib/format'

const ToastContext = createContext(null)

let nextId = 1

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
  }, [])

  const notify = useCallback(
    (message, type = 'success') => {
      const id = nextId++
      setToasts((current) => [...current, { id, message, type }])
      window.setTimeout(() => dismiss(id), 4200)
    },
    [dismiss],
  )

  const value = useMemo(
    () => ({
      notify,
      success: (message) => notify(message, 'success'),
      error: (message) => notify(message, 'error'),
      info: (message) => notify(message, 'info'),
    }),
    [notify],
  )

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-5 right-5 z-[60] flex flex-col gap-2 w-[min(360px,calc(100vw-2.5rem))]">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={classNames(
              'toast-in flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg bg-white dark:bg-zinc-900 dark:text-zinc-100',
              toast.type === 'error' && 'border-rose-200',
              toast.type === 'success' && 'border-emerald-200',
              toast.type === 'info' && 'border-indigo-200',
            )}
            role="status"
          >
            <span
              className={classNames(
                'mt-0.5 w-6 h-6 rounded-full flex items-center justify-center shrink-0',
                toast.type === 'error' && 'bg-rose-100 text-rose-600',
                toast.type === 'success' && 'bg-emerald-100 text-emerald-600',
                toast.type === 'info' && 'bg-indigo-100 text-indigo-600',
              )}
            >
              <Icon name={toast.type === 'error' ? 'x' : 'check'} className="w-3.5 h-3.5" />
            </span>
            <p className="text-sm text-slate-700 flex-1">{toast.message}</p>
            <button type="button" onClick={() => dismiss(toast.id)} className="text-slate-400 hover:text-slate-600">
              <Icon name="x" className="w-4 h-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToast must be used within a ToastProvider')
  return context
}
