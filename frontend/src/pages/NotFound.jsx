import { Link } from 'react-router-dom'
import Icon from '../components/Icon'

export default function NotFound() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-slate-50 p-6 text-center">
      <div className="w-16 h-16 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mb-5">
        <Icon name="search" className="w-8 h-8" />
      </div>
      <p className="text-5xl font-bold text-slate-900">404</p>
      <h1 className="mt-2 text-lg font-semibold text-slate-700">This page took a leave day</h1>
      <p className="mt-1 text-sm text-slate-500 max-w-sm">
        The page you are looking for does not exist or you may not have access to it.
      </p>
      <Link to="/dashboard" className="btn-primary mt-6">
        <Icon name="dashboard" className="w-4 h-4" /> Back to dashboard
      </Link>
    </div>
  )
}
