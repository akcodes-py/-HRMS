import api, { asList } from './axios'

export const assistantApi = {
  status: () => api.get('/assistant/status/').then((res) => res.data),
  conversations: () => api.get('/assistant/conversations/').then((res) => asList(res.data)),
  messages: (id) => api.get(`/assistant/conversations/${id}/messages/`).then((res) => res.data),
  create: () => api.post('/assistant/conversations/').then((res) => res.data),
  remove: (id) => api.delete(`/assistant/conversations/${id}/`),
  chat: (payload) => api.post('/assistant/chat/', payload).then((res) => res.data),
  pendingAction: (id, action) =>
    api.post(`/assistant/pending-actions/${id}/${action}/`).then((res) => res.data),
}

export default assistantApi
