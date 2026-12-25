import api from './axios'

export const meetingApi = {
  mine: () => api.get('/meetings/mine/').then((res) => res.data),
  all: () => api.get('/meetings/all/').then((res) => res.data),
  book: (payload) => api.post('/meetings/book/', payload).then((res) => res.data),
  cancel: (id) => api.post(`/meetings/${id}/cancel/`, {}).then((res) => res.data),
  googleStatus: () => api.get('/meetings/google/status/').then((res) => res.data),
  googleConnect: () => api.get('/meetings/google/connect/').then((res) => res.data),
  googleDisconnect: () => api.post('/meetings/google/disconnect/', {}).then((res) => res.data),
}

export default meetingApi
