import api from './axios'

export const authApi = {
  login: (payload) => api.post('/auth/login/', payload),
  register: (payload) => api.post('/auth/register/', payload),
  me: () => api.get('/auth/me/'),
  updateMe: (payload) => api.patch('/auth/me/', payload),
  changePassword: (payload) => api.post('/auth/change-password/', payload),
  refresh: (refresh) => api.post('/auth/refresh/', { refresh }),
}

export default authApi
