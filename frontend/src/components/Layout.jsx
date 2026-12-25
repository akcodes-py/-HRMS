import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { tenantApi } from '../api/tenantApi'
import { useAuth } from '../context/AuthContext'
import ThemeToggle, { useTheme } from './ThemeToggle'
import Icon from './Icon'
import { Avatar, Badge } from './ui'
import { classNames, formatDate, titleCase } from '../lib/format'
import { readCache, writeCache } from '../lib/bootCache'

const NAV_GROUPS = [
  {
    label: 'Workspace',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
      { to: '/natt-ai', label: 'Natt AI', icon: 'sparkles' },
      { to: '/meetings', label: 'CredMeet', icon: 'calendar' },
      { to: '/employees', label: 'Employees', icon: 'users' },
      { to: '/attendance', label: 'Attendance', icon: 'clock' },
      { to: '/leaves', label: 'Leave', icon: 'calendar' },
      { to: '/payroll', label: 'Payroll', icon: 'wallet', roles: ['ADMIN', 'HR', 'MANAGER'] },
    ],
  },
  {
    label: 'People',
    items: [
      { to: '/recruitment', label: 'Recruitment', icon: 'briefcase', roles: ['ADMIN', 'HR', 'MANAGER'] },
      { to: '/recruiting-copilot', label: 'Recruiting Copilot', icon: 'sparkles', roles: ['ADMIN', 'HR'] },
      { to: '/interview-suite', label: 'Interview Suite', icon: 'mic', roles: ['ADMIN', 'HR'] },
      { to: '/departments', label: 'Departments', icon: 'building', roles: ['ADMIN', 'HR'] },
      { to: '/policies', label: 'Policies', icon: 'file', roles: ['ADMIN', 'HR'] },
      { to: '/reports', label: 'Reports', icon: 'chart', roles: ['ADMIN', 'HR', 'MANAGER'] },
      { to: '/analytics', label: 'People Analytics', icon: 'chart', roles: ['ADMIN', 'HR', 'MANAGER'] },
      { to: '/audit-logs', label: 'Audit Trail', icon: 'shield', roles: ['ADMIN', 'HR'] },
    ],
  },
]

const PAGE_TITLES = {
  '/dashboard': 'Dashboard',
  '/natt-ai': 'Natt AI',
  '/meetings': 'CredMeet',
  '/employees': 'Employees',
  '/attendance': 'Attendance',
  '/leaves': 'Leave management',
  '/payroll': 'Payroll',
  '/recruitment': 'Recruitment',
  '/recruiting-copilot': 'Recruiting Copilot',
  '/interview-suite': 'Interview Suite',
  '/analytics': 'People Analytics',
  '/departments': 'Departments',
  '/policies': 'Policies',
  '/reports': 'Reports',
  '/audit-logs': 'Audit trail',
  '/profile': 'My profile',
}

const TENANT_DOT = {
  rose: 'bg-rose-400',
  sky: 'bg-sky-400',
  amber: 'bg-amber-400',
  indigo: 'bg-indigo-400',
}

function TenantSwitcher() {
  const cached = readCache('tenants')
  const [tenants, setTenants] = useState(() => cached?.results || [])
  const [open, setOpen] = useState(false)
  const [activeSlug, setActiveSlug] = useState(
    () => cached?.active_slug || localStorage.getItem('hrms_tenant') || '',
  )
  const ref = useRef(null)

  const loadTenants = useCallback(() => {
    tenantApi
      .list()
      .then((data) => {
        const list = data?.results || []
        const slug = data?.active_slug || localStorage.getItem('hrms_tenant') || list[0]?.slug || ''
        writeCache('tenants', { results: list, active_slug: slug })
        setTenants(list)
        if (slug) {
          setActiveSlug(slug)
          localStorage.setItem('hrms_tenant', slug)
        }
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (!readCache('tenants')) loadTenants()
  }, [loadTenants])

  useEffect(() => {
    const onFocus = () => loadTenants()
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [loadTenants])

  useEffect(() => {
    const onClick = (event) => {
      if (ref.current && !ref.current.contains(event.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const active = tenants.find((t) => t.slug === activeSlug) || tenants[0]
  if (!active) return null

  const switchTenant = (slug) => {
    localStorage.setItem('hrms_tenant', slug)
    setActiveSlug(slug)
    setOpen(false)
    window.location.reload()
  }

  return (
    <div className="relative px-3 pt-3" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-2.5 rounded-xl bg-white/5 px-3 py-2.5 text-left ring-1 ring-white/10 transition hover:bg-white/10"
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className={classNames('h-2.5 w-2.5 shrink-0 rounded-full', TENANT_DOT[active.accent_color] || TENANT_DOT.indigo)} />
        <span className="min-w-0 flex-1 leading-tight">
          <span className="block truncate text-sm font-semibold text-white">{active.name}</span>
          <span className="block truncate text-[11px] text-slate-400">{active.business_unit || active.slug}</span>
        </span>
        <Icon name="chevronDown" className="h-4 w-4 shrink-0 text-slate-400" />
      </button>
      {open && (
        <div className="absolute left-3 right-3 top-full z-30 mt-1.5 overflow-hidden rounded-xl bg-slate-800 shadow-2xl ring-1 ring-white/10" role="listbox">
          {tenants.map((tenant) => (
            <button
              key={tenant.slug}
              type="button"
              role="option"
              aria-selected={tenant.slug === activeSlug}
              onClick={() => switchTenant(tenant.slug)}
              className="flex w-full items-center gap-2.5 px-3 py-2.5 text-left transition hover:bg-white/10"
            >
              <span className={classNames('h-2.5 w-2.5 shrink-0 rounded-full', TENANT_DOT[tenant.accent_color] || TENANT_DOT.indigo)} />
              <span className="min-w-0 flex-1 leading-tight">
                <span className="block truncate text-sm font-medium text-white">{tenant.name}</span>
                <span className="block truncate text-[11px] text-slate-400">{tenant.business_unit || tenant.slug}</span>
              </span>
              {tenant.slug === activeSlug && <Icon name="check" className="h-4 w-4 text-emerald-400" strokeWidth={2.4} />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const [dark, setDark] = useTheme()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef(null)
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    setMobileOpen(false)
    setMenuOpen(false)
  }, [location.pathname])

  useEffect(() => {
    const onClick = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) setMenuOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  const isEmployee = user?.role === 'EMPLOYEE'

  useEffect(() => {
    if (isEmployee && user?.tenant_slug && localStorage.getItem('hrms_tenant') !== user.tenant_slug) {
      localStorage.setItem('hrms_tenant', user.tenant_slug)
      window.location.reload()
    }
  }, [isEmployee, user?.tenant_slug])

  const visibleGroups = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => !item.roles || item.roles.includes(user?.role)),
  })).filter((group) => group.items.length)

  const sidebar = (
    <div className="flex h-full flex-col bg-slate-900 text-slate-300">
      <div className="flex items-center gap-3 px-5 h-16 shrink-0 border-b border-white/5">
        <img src="/logo.svg" alt="HRMS" className="w-9 h-9" />
        <div className="leading-tight">
          <p className="text-white font-semibold text-sm">PeopleOS</p>
          <p className="text-[11px] text-slate-400">HRMS suite</p>
        </div>
      </div>
      {!isEmployee && <TenantSwitcher />}

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
        {visibleGroups.map((group) => (
          <div key={group.label}>
            <p className="px-3 mb-2 text-[10px] font-bold uppercase tracking-widest text-slate-500">
              {group.label}
            </p>
            <div className="space-y-1">
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    classNames(
                      'flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors',
                      isActive
                        ? 'bg-indigo-500/15 text-white ring-1 ring-inset ring-indigo-400/20'
                        : 'text-slate-400 hover:text-white hover:bg-white/5',
                    )
                  }
                >
                  <Icon name={item.icon} className="w-[18px] h-[18px]" />
                  {item.label}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-white/5">
        <div className="mb-2 flex items-center justify-between rounded-xl bg-white/5 px-3 py-2">
          <span className="text-xs font-medium text-slate-300">{dark ? 'Dark mode' : 'Light mode'}</span>
          <ThemeToggle dark={dark} onToggle={() => setDark((v) => !v)} className="border-white/10 bg-white/5 text-slate-300 hover:text-white" />
        </div>
        <Link
          to="/profile"
          className="flex items-center gap-3 rounded-xl px-2 py-2 hover:bg-white/5 transition-colors"
        >
          <Avatar name={user?.full_name || user?.username} size="sm" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-white truncate">{user?.full_name}</p>
            <p className="text-[11px] text-slate-400">{titleCase(user?.role || '')}</p>
          </div>
          <Icon name="chevronRight" className="w-4 h-4 text-slate-500" />
        </Link>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:w-64 lg:block">{sidebar}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/60" onClick={() => setMobileOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72">{sidebar}</div>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 h-16 bg-white/85 backdrop-blur border-b border-slate-200 flex items-center gap-3 px-4 sm:px-6">
          <button
            type="button"
            className="btn-ghost p-2 lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
          >
            <Icon name="menu" className="w-5 h-5" />
          </button>

          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-slate-800 truncate">
              {PAGE_TITLES[location.pathname] || 'PeopleOS'}
            </p>
            <p className="text-[11px] text-slate-400 hidden sm:block">
              {formatDate(new Date())} · Welcome back, {user?.first_name || user?.username}
            </p>
          </div>

          <ThemeToggle dark={dark} onToggle={() => setDark((v) => !v)} />

          <Badge tone={user?.role === 'ADMIN' ? 'violet' : user?.role === 'HR' ? 'indigo' : 'slate'}>
            {titleCase(user?.role || '')}
          </Badge>

          <div className="relative" ref={menuRef}>
            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              className="flex items-center gap-2 rounded-full p-1 pr-2 hover:bg-slate-100 transition-colors"
            >
              <Avatar name={user?.full_name || 'User'} size="sm" />
              <Icon name="chevronDown" className="w-3.5 h-3.5 text-slate-400" />
            </button>
            {menuOpen && (
              <div className="absolute right-0 mt-2 w-56 card p-1.5 shadow-xl">
                <div className="px-3 py-2 border-b border-slate-100 mb-1">
                  <p className="text-sm font-semibold text-slate-800 truncate">{user?.full_name}</p>
                  <p className="text-xs text-slate-500 truncate">{user?.email}</p>
                </div>
                <Link to="/profile" className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-slate-600 hover:bg-slate-50">
                  <Icon name="user" className="w-4 h-4" /> My profile
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-rose-600 hover:bg-rose-50"
                >
                  <Icon name="logout" className="w-4 h-4" /> Sign out
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="px-4 sm:px-6 py-6 max-w-[1400px] mx-auto">
          <div key={location.pathname} className="animate-page">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
