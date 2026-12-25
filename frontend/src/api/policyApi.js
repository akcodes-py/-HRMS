import api from './axios'

export const policyApi = {
  list: () => api.get('/policies/').then((res) => res.data),
  upload: (payload) =>
    payload instanceof FormData
      ? api
          .post('/policies/upload/', payload, {
            headers: { 'Content-Type': 'multipart/form-data' },
          })
          .then((res) => res.data)
      : api.post('/policies/upload/', payload).then((res) => res.data),
  remove: (id) => api.delete(`/policies/${id}/`),
  reindex: (id) => api.post(`/policies/${id}/`, {}).then((res) => res.data),
}

export default policyApi
