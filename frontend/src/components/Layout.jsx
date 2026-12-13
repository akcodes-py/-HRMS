import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import Icon from './Icon'
import { Avatar, Badge } from './ui'
import { classNames, formatDate, titleCase } from '../lib/format'

const NAV_GROUPS = [
  {
    label: 'Workspace',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
      { to: '/natt-ai', label: 'Natt AI', icon: 'sparkles' },
      { to: '/employees', label: 'Employees', icon: 'users' },
      { to: '/attendance', label: 'Attendance', icon: 'clock' },
      { to: '/leaves', label: 'Leave', icon: 'calendar' },
      { to: '/payroll', label: 'Payroll', icon: 'wallet' },
    ],
  },
  {
    label: 'People',
    items: [
      { to: '/recruitment', label: 'Recruitment', icon: 'briefcase', roles: ['ADMIN', 'HR', 'MANAGER'] },
      { to: '/departments', label: 'Departments', icon: 'building', roles: ['ADMIN', 'HR'] },
      { to: '/reports', label: 'Reports', icon: 'chart', roles: ['ADMIN', 'HR', 'MANAGER'] },
      { to: '/audit-logs', label: 'Audit Trail', icon: 'shield', roles: ['ADMIN', 'HR'] },
    ],
  },
]

const PAGE_TITLES = {
  '/dashboard': 'Dashboard',
  '/natt-ai': 'Natt AI',
  '/employees': 'Employees',
  '/attendance': 'Attendance',
  '/leaves': 'Leave management',
  '/payroll': 'Payroll',
  '/recruitment': 'Recruitment',
  '/departments': 'Departments',
  '/reports': 'Reports',
  '/audit-logs': 'Audit trail',
  '/profile': 'My profile',
}

export default function Layout() {
  const { user, logout } = useAuth()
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

  const visibleGroups = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => !item.roles || item.roles.includes(user?.role)),
  })).filter((group) => group.items.length)

  const sidebar = (
    <div className="flex h-full flex-col bg-slate-900 text-slate-300">
      <div className="flex items-center gap-3 px-5 h-16 shrink-0 border-b border-white/5">
        <img src="/logo.svg" alt="HRMS" className="w-9 h-9" />
        <div className="leading-tight">
          <p className="text-white font-semibold text-sm">PeopleHub</p>
          <p className="text-[11px] text-slate-400">HRMS suite</p>
        </div>
      </div>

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
              {PAGE_TITLES[location.pathname] || 'PeopleHub'}
            </p>
            <p className="text-[11px] text-slate-400 hidden sm:block">
              {formatDate(new Date())} · Welcome back, {user?.first_name || user?.username}
            </p>
          </div>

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
          <Outlet />
        </main>
      </div>
    </div>
  )
}
