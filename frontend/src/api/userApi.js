import api from './axios'

export const userApi = {
  list: (params) => api.get('/users/', { params }).then((res) => res.data),
  create: (payload) => api.post('/users/', payload).then((res) => res.data),
  update: (id, payload) => api.patch(`/users/${id}/`, payload).then((res) => res.data),
  stats: () => api.get('/users/stats/').then((res) => res.data),
  toggleActive: (id) => api.post(`/users/${id}/toggle_active/`).then((res) => res.data),
}

export default userApi
