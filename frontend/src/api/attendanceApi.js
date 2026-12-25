import api, { asList } from './axios'

export const attendanceApi = {
  list: (params) => api.get('/attendance/', { params }).then((res) => res.data),
  create: (payload) => api.post('/attendance/', payload).then((res) => res.data),
  update: (id, payload) => api.patch(`/attendance/${id}/`, payload).then((res) => res.data),
  remove: (id) => api.delete(`/attendance/${id}/`),
  today: () => api.get('/attendance/today/').then((res) => res.data),
  checkIn: () => api.post('/attendance/check_in/').then((res) => res.data),
  checkOut: () => api.post('/attendance/check_out/').then((res) => res.data),
  summary: (params) => api.get('/attendance/summary/', { params }).then((res) => res.data),
  bulkMark: (payload) => api.post('/attendance/bulk_mark/', payload).then((res) => res.data),
}

export const leaveApi = {
  list: (params) => api.get('/leaves/', { params }).then((res) => res.data),
  create: (payload) => api.post('/leaves/', payload).then((res) => res.data),
  decide: (id, payload) => api.post(`/leaves/${id}/decide/`, payload).then((res) => res.data),
  cancel: (id) => api.post(`/leaves/${id}/cancel/`, {}).then((res) => res.data),
  balance: (params) => api.get('/leaves/balance/', { params }).then((res) => res.data),
  remove: (id) => api.delete(`/leaves/${id}/`),
  types: () => asList([]),
}

export default attendanceApi
