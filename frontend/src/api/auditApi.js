import api, { asList } from './axios'

export const auditApi = {
  list: (params) => api.get('/audit-logs/', { params }).then((res) => res.data),
  summary: () => api.get('/audit-logs/summary/').then((res) => res.data),
}

export const jobApi = {
  list: (params) => api.get('/jobs/', { params }).then((res) => res.data),
  public: () => api.get('/jobs/public/').then((res) => asList(res.data)),
  create: (payload) => api.post('/jobs/', payload).then((res) => res.data),
  update: (id, payload) => api.patch(`/jobs/${id}/`, payload).then((res) => res.data),
  remove: (id) => api.delete(`/jobs/${id}/`),
  applicationsFor: (id) => api.get(`/jobs/${id}/applications/`).then((res) => asList(res.data)),
  stats: () => api.get('/jobs/stats/').then((res) => res.data),

  applications: (params) => api.get('/applications/', { params }).then((res) => res.data),
  createApplication: (payload) => api.post('/applications/', payload).then((res) => res.data),
  updateApplication: (id, payload) => api.patch(`/applications/${id}/`, payload).then((res) => res.data),
  moveStage: (id, payload) => api.post(`/applications/${id}/move_stage/`, payload).then((res) => res.data),
  scheduleInterview: (id, payload) => api.post(`/applications/${id}/schedule_interview/`, payload).then((res) => res.data),
  pipeline: () => api.get('/applications/pipeline/').then((res) => res.data),
}

export default auditApi
