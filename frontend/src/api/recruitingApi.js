import api from './axios'

export const recruitingApi = {
  screenList: () => api.get('/recruiting/screen/').then((res) => res.data),
  screenCreate: (payload, config) => api.post('/recruiting/screen/', payload, config).then((res) => res.data),
  slots: () => api.get('/recruiting/slots/').then((res) => res.data),
  bookSlot: (payload) => api.post('/recruiting/slots/', payload).then((res) => res.data),
  voiceSessions: (params) => api.get('/recruiting/voice/sessions/', { params }).then((res) => res.data),
  voiceStart: (payload) => api.post('/recruiting/voice/start/', payload).then((res) => res.data),
  voiceAnswer: (payload) => api.post('/recruiting/voice/answer/', payload).then((res) => res.data),
  technicalSessions: (params) => api.get('/recruiting/technical/sessions/', { params }).then((res) => res.data),
  technicalStart: (payload) => api.post('/recruiting/technical/start/', payload).then((res) => res.data),
  technicalSubmit: (payload) => api.post('/recruiting/technical/submit/', payload).then((res) => res.data),
  integrity: (payload) => api.post('/recruiting/integrity/', payload).then((res) => res.data),
  offer: (payload) => api.post('/recruiting/offer/', payload).then((res) => res.data),
  aiInterviewLink: (payload) => api.post('/recruiting/ai-interview-link/', payload).then((res) => res.data),
  onboardingPlans: () => api.get('/onboarding/plans/').then((res) => res.data),
  createOnboardingPlan: (payload) => api.post('/onboarding/plans/', payload).then((res) => res.data),
  onboardingQuiz: (payload) => api.post('/onboarding/quiz/', payload).then((res) => res.data),
  candidateInterviewGet: (token) => api.get(`/candidate/interview/${token}/`).then((res) => res.data),
  candidateInterviewStart: (token, payload) =>
    api.post(`/candidate/interview/${token}/start/`, payload).then((res) => res.data),
  candidateInterviewAnswer: (token, payload) =>
    api.post(`/candidate/interview/${token}/answer/`, payload).then((res) => res.data),
}

export default recruitingApi
