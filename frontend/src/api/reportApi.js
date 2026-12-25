import api from './axios'

export const reportApi = {
  dashboard: () => api.get('/reports/dashboard/').then((res) => res.data),
  headcount: () => api.get('/reports/headcount/').then((res) => res.data),
  attendanceTrend: (params) => api.get('/reports/attendance-trend/', { params }).then((res) => res.data),
  payrollTrend: () => api.get('/reports/payroll-trend/').then((res) => res.data),
  departmentCost: () => api.get('/reports/department-cost/').then((res) => res.data),
  analyticsOverview: () => api.get('/analytics/overview/').then((res) => res.data),
  evals: () => api.get('/analytics/evals/').then((res) => res.data),
}

export default reportApi
