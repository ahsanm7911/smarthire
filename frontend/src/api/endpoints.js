import api from './client'

export const authApi = {
  register: (data) => api.post('/auth/register', data).then((r) => r.data),
  login: (data) => api.post('/auth/login', data).then((r) => r.data),
  logout: () => api.post('/auth/logout'),
}

export const userApi = {
  me: () => api.get('/users/me').then((r) => r.data),
  update: (data) => api.patch('/users/me', data).then((r) => r.data),
  changePassword: (data) => api.post('/users/me/password', data),
  candidateProfile: () => api.get('/users/me/candidate-profile').then((r) => r.data),
}

export const resumeApi = {
  list: () => api.get('/resumes').then((r) => r.data),
  upload: (file, onProgress) => {
    const form = new FormData()
    form.append('file', file)
    return api
      .post('/resumes', form, {
        onUploadProgress: (e) => e.total && onProgress?.(Math.round((e.loaded * 100) / e.total)),
      })
      .then((r) => r.data)
  },
  download: async (resume) => {
    const res = await api.get(`/resumes/${resume.id}/file`, { responseType: 'blob' })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = resume.original_filename
    a.click()
    URL.revokeObjectURL(url)
  },
  remove: (id) => api.delete(`/resumes/${id}`),
  getProfile: (id) => api.get(`/resumes/${id}/profile`).then((r) => r.data),
  updateProfile: (id, profile) => api.put(`/resumes/${id}/profile`, profile).then((r) => r.data),
  reparse: (id, reset = false) =>
    api.post(`/resumes/${id}/reparse`, null, { params: { reset } }).then((r) => r.data),
  skillsTaxonomy: () => api.get('/resumes/skills-taxonomy').then((r) => r.data),
}

export const interviewApi = {
  start: (config) => api.post('/interviews', config).then((r) => r.data),
  list: () => api.get('/interviews').then((r) => r.data),
  active: () => api.get('/interviews/active').then((r) => r.data),
  get: (id) => api.get(`/interviews/${id}`).then((r) => r.data),
  answer: (id, body) => api.post(`/interviews/${id}/answers`, body).then((r) => r.data),
  end: (id) => api.post(`/interviews/${id}/end`).then((r) => r.data),
  remove: (id) => api.delete(`/interviews/${id}`),
  speechConfig: () => api.get('/interviews/speech-config').then((r) => r.data),
  // Upload a recorded answer for the current question → { take_id, transcript, duration_s, takes_left }
  recordAnswer: (id, questionIdx, blob, filename) => {
    const form = new FormData()
    form.append('audio', blob, filename)
    return api.post(`/interviews/${id}/questions/${questionIdx}/speech`, form).then((r) => r.data)
  },
  // Server voice (ElevenLabs) for browsers without a voice for the interview language → audio/mpeg Blob
  questionAudio: (id, questionIdx) =>
    api.get(`/interviews/${id}/questions/${questionIdx}/tts`, { responseType: 'blob' }).then((r) => r.data),
  ttsSample: (language) =>
    api.get('/interviews/tts-sample', { params: { language }, responseType: 'blob' }).then((r) => r.data),
  // ~2 s of webcam metrics + face crops for the current question (facial analysis)
  visionWindow: (id, questionIdx, body) =>
    api.post(`/interviews/${id}/questions/${questionIdx}/vision`, body).then((r) => r.data),
  answerAudio: (id, questionIdx) =>
    api.get(`/interviews/${id}/questions/${questionIdx}/audio`, { responseType: 'blob' }).then((r) => r.data),
}
