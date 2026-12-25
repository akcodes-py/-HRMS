import api from './axios'

export const auditApi = {
  list: (params) => api.get('/audit-logs/', { params }).then((res) => res.data),
  summary: () => api.get('/audit-logs/summary/').then((res) => res.data),
}

export default auditApi
