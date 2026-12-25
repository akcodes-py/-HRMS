import api from './axios'

export const authApi = {
  login: (payload) => api.post('/auth/login/', payload),
  register: (payload) => api.post('/auth/register/', payload),
  me: () => api.get('/auth/me/'),
  updateMe: (payload) => api.patch('/auth/me/', payload),
  changePassword: (payload) => api.post('/auth/change-password/', payload),
  refresh: (refresh) => api.post('/auth/refresh/', { refresh }),
  logout: (refresh) => api.post('/auth/logout/', { refresh }),
  forgotPasswordRequestOtp: (payload) =>
    api.post('/auth/forgot-password/request-otp/', payload).then((res) => res.data),
  forgotPasswordVerifyOtp: (payload) =>
    api.post('/auth/forgot-password/verify-otp/', payload).then((res) => res.data),
  forgotPasswordResetPassword: (payload) =>
    api.post('/auth/forgot-password/reset-password/', payload).then((res) => res.data),
}

export default authApi
