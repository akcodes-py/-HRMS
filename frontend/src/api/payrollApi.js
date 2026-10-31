import api, { asList } from './axios'

export const payrollApi = {
  runs: (params) => api.get('/payroll-runs/', { params }).then((res) => res.data),
  run: (id) => api.get(`/payroll-runs/${id}/`).then((res) => res.data),
  createRun: (payload) => api.post('/payroll-runs/', payload).then((res) => res.data),
  generate: (id, payload = {}) => api.post(`/payroll-runs/${id}/generate/`, payload).then((res) => res.data),
  publish: (id) => api.post(`/payroll-runs/${id}/publish/`).then((res) => res.data),
  runPayslips: (id) => api.get(`/payroll-runs/${id}/payslips/`).then((res) => asList(res.data)),
  latest: () => api.get('/payroll-runs/latest/').then((res) => res.data),
  removeRun: (id) => api.delete(`/payroll-runs/${id}/`),

  payslips: (params) => api.get('/payslips/', { params }).then((res) => res.data),
  myPayslips: () => api.get('/payslips/mine/').then((res) => asList(res.data)),
  payslipStats: (params) => api.get('/payslips/stats/', { params }).then((res) => res.data),
  markPaid: (id) => api.post(`/payslips/${id}/mark_paid/`).then((res) => res.data),

  structures: (params) => api.get('/salary-structures/', { params }).then((res) => res.data),
  createStructure: (payload) => api.post('/salary-structures/', payload).then((res) => res.data),
  updateStructure: (id, payload) => api.patch(`/salary-structures/${id}/`, payload).then((res) => res.data),
  bulkCreateStructures: () => api.post('/salary-structures/bulk_create_default/').then((res) => res.data),
}

export default payrollApi
