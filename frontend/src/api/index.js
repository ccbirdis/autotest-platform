const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    let msg = res.statusText
    try {
      msg = (await res.json()).detail || msg
    } catch {
      /* 非 JSON 错误体 */
    }
    throw new Error(msg)
  }
  return res.status === 204 ? null : res.json()
}

const post = (path, body) => request(path, { method: 'POST', body: JSON.stringify(body ?? {}) })
const put = (path, body) => request(path, { method: 'PUT', body: JSON.stringify(body) })
const del = (path) => request(path, { method: 'DELETE' })

export const api = {
  listCases: () => request('/cases'),
  saveCase: (payload, id) => (id ? put(`/cases/${id}`, payload) : post('/cases', payload)),
  duplicateCase: (id) => post(`/cases/${id}/duplicate`),
  deleteCase: (id) => del(`/cases/${id}`),
  deleteCases: (ids) => post('/cases/batch-delete', { ids }),
  unbindEnv: (ids, envId) => post('/cases/unbind-env', { ids, envId }),

  listEnvs: () => request('/envs'),
  saveEnv: (payload, id) => (id ? put(`/envs/${id}`, payload) : post('/envs', payload)),
  duplicateEnv: (id) => post(`/envs/${id}/duplicate`),
  deleteEnv: (id) => del(`/envs/${id}`),
  captureLoginState: (id) => post(`/envs/${id}/login-state`),
  getLoginState: (sid) => request(`/login-state/${sid}`),
  saveLoginState: (sid) => post(`/login-state/${sid}/save`),
  abortLoginState: (sid) => del(`/login-state/${sid}`),
  clearLoginState: (id) => del(`/envs/${id}/login-state`),
  pickElement: (id) => post(`/envs/${id}/pick-element`),
  getPickElement: (sid) => request(`/element-pick/${sid}`),
  cancelPickElement: (sid) => post(`/element-pick/${sid}/cancel`),
  generateSteps: (payload) => post('/generate', payload),

  listScenarios: () => request('/scenarios'),
  saveScenario: (payload, id) => (id ? put(`/scenarios/${id}`, payload) : post('/scenarios', payload)),
  deleteScenario: (id) => del(`/scenarios/${id}`),

  listModules: () => request('/modules'),
  createModule: (name) => post('/modules', { name }),
  ensureModule: (name) => post('/modules/ensure', { name }),
  renameModule: (id, name) => put(`/modules/${id}`, { name }),
  deleteModule: (id) => del(`/modules/${id}`),

  listRuns: () => request('/runs'),
  getRun: (id) => request(`/runs/${id}`),
  getReport: (batchId) => request(`/reports/${batchId}`),
  startRun: (payload) => post('/runs', payload),
  cancelRun: (id) => post(`/runs/${id}/cancel`),
  deleteRuns: (ids) => post('/runs/batch-delete', { ids }),

  startRecording: (payload) => post('/recording/start', payload),
  getRecording: (sid) => request(`/recording/${sid}`),
  stopRecording: (sid) => post(`/recording/${sid}/stop`),

  listLogs: (params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v)
    })
    const tail = qs.toString()
    return request('/logs' + (tail ? '?' + tail : ''))
  },
  clearLogs: () => request('/logs', { method: 'DELETE' }),
}
