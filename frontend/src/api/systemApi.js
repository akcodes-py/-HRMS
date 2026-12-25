import api from './axios'

export const systemApi = {
  emailLogs: (params) => api.get('/system/email-logs/', { params }).then((res) => res.data),
  testEmail: () => api.post('/system/test-email/', {}).then((res) => res.data),
}

export default systemApi
