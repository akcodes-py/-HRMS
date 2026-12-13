import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import Attendance from './pages/Attendance'
import AuditLogs from './pages/AuditLogs'
import Dashboard from './pages/Dashboard'
import Departments from './pages/Departments'
import Employees from './pages/Employees'
import Leaves from './pages/Leaves'
import Login from './pages/Login'
import NattAI from './pages/NattAI'
import NotFound from './pages/NotFound'
import Payroll from './pages/Payroll'
import Profile from './pages/Profile'
import Recruitment from './pages/Recruitment'
import Register from './pages/Register'
import Reports from './pages/Reports'

const MANAGER_ROLES = ['ADMIN', 'HR', 'MANAGER']
const HR_ROLES = ['ADMIN', 'HR']

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />

      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="natt-ai" element={<NattAI />} />
        <Route path="employees" element={<Employees />} />
        <Route path="attendance" element={<Attendance />} />
        <Route path="leaves" element={<Leaves />} />
        <Route path="payroll" element={<Payroll />} />
        <Route
          path="recruitment"
          element={
            <ProtectedRoute roles={MANAGER_ROLES}>
              <Recruitment />
            </ProtectedRoute>
          }
        />
        <Route
          path="departments"
          element={
            <ProtectedRoute roles={HR_ROLES}>
              <Departments />
            </ProtectedRoute>
          }
        />
        <Route
          path="reports"
          element={
            <ProtectedRoute roles={MANAGER_ROLES}>
              <Reports />
            </ProtectedRoute>
          }
        />
        <Route
          path="audit-logs"
          element={
            <ProtectedRoute roles={HR_ROLES}>
              <AuditLogs />
            </ProtectedRoute>
          }
        />
        <Route path="profile" element={<Profile />} />
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
