import { useEffect, useState } from 'react'
import Icon from './Icon'
import { classNames } from '../lib/format'

export function useTheme() {
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem('peopleos_theme')
    if (saved) return saved === 'dark'
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches || false
  })

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    localStorage.setItem('peopleos_theme', dark ? 'dark' : 'light')
  }, [dark])

  return [dark, setDark]
}

export default function ThemeToggle({ dark, onToggle, className }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={dark ? 'Light mode' : 'Dark mode'}
      className={classNames(
        'flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 shadow-sm transition-all duration-200 hover:border-slate-300 hover:text-slate-900 active:scale-[0.98] dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:border-zinc-700 dark:hover:text-white',
        className,
      )}
    >
      <span key={dark ? 'moon' : 'sun'} className="theme-icon-in flex">
        <Icon name={dark ? 'sun' : 'moon'} className="h-[18px] w-[18px]" />
      </span>
    </button>
  )
}
