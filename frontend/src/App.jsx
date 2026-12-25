import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import Attendance from './pages/Attendance'
import AuditLogs from './pages/AuditLogs'
import Dashboard from './pages/Dashboard'
import Departments from './pages/Departments'
import Employees from './pages/Employees'
import Leaves from './pages/Leaves'
import ForgotPassword from './pages/ForgotPassword'
import InterviewSuite from './pages/InterviewSuite'
import CandidateInterview from './pages/CandidateInterview'
import Meetings from './pages/Meetings'
import Login from './pages/Login'
import NattAI from './pages/NattAI'
import NotFound from './pages/NotFound'
import Payroll from './pages/Payroll'
import Policies from './pages/Policies'
import Profile from './pages/Profile'
import Analytics from './pages/Analytics'
import Recruitment from './pages/Recruitment'
import RecruitingCopilot from './pages/RecruitingCopilot'
import Register from './pages/Register'
import Reports from './pages/Reports'

const MANAGER_ROLES = ['ADMIN', 'HR', 'MANAGER']
const HR_ROLES = ['ADMIN', 'HR']

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/register" element={<Register />} />
      <Route path="/ai-interview/:token" element={<CandidateInterview />} />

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
          path="recruiting-copilot"
          element={
            <ProtectedRoute roles={HR_ROLES}>
              <RecruitingCopilot />
            </ProtectedRoute>
          }
        />
        <Route
          path="interview-suite"
          element={
            <ProtectedRoute roles={HR_ROLES}>
              <InterviewSuite />
            </ProtectedRoute>
          }
        />
        <Route path="meetings" element={<Meetings />} />
        <Route
          path="analytics"
          element={
            <ProtectedRoute roles={MANAGER_ROLES}>
              <Analytics />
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
          path="policies"
          element={
            <ProtectedRoute roles={HR_ROLES}>
              <Policies />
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
