import api, { asList } from './axios'

export const employeeApi = {
  list: (params) => api.get('/employees/', { params }).then((res) => res.data),
  get: (id) => api.get(`/employees/${id}/`).then((res) => res.data),
  create: (payload) => api.post('/employees/', payload).then((res) => res.data),
  update: (id, payload) => api.patch(`/employees/${id}/`, payload).then((res) => res.data),
  remove: (id) => api.delete(`/employees/${id}/`),
  stats: () => api.get('/employees/stats/').then((res) => res.data),
  me: () => api.get('/employees/me/').then((res) => res.data),
  orgChart: () => api.get('/employees/org_chart/').then((res) => res.data),
  managers: () => api.get('/employees/managers/').then((res) => asList(res.data)),
  exportCsv: () => api.get('/employees/export/', { responseType: 'blob' }),
}

export const departmentApi = {
  list: (params) => api.get('/departments/', { params }).then((res) => asList(res.data)),
  create: (payload) => api.post('/departments/', payload).then((res) => res.data),
  update: (id, payload) => api.patch(`/departments/${id}/`, payload).then((res) => res.data),
  remove: (id) => api.delete(`/departments/${id}/`),
}

export const designationApi = {
  list: (params) => api.get('/designations/', { params }).then((res) => asList(res.data)),
  create: (payload) => api.post('/designations/', payload).then((res) => res.data),
  update: (id, payload) => api.patch(`/designations/${id}/`, payload).then((res) => res.data),
  remove: (id) => api.delete(`/designations/${id}/`),
}

export default employeeApi
