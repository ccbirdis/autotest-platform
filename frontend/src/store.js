import { reactive, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from './api'

export const state = reactive({
  cases: [],
  runs: [],
  envs: [],
  scenarios: [],
  modules: [],
  currentEnvId: null,
  loading: false,
  starting: false,
  visual: localStorage.getItem('uia.visual') === '1',
  slowmo: Number(localStorage.getItem('uia.slowmo') || 300),
})

export function setVisual(v) {
  state.visual = !!v
  localStorage.setItem('uia.visual', v ? '1' : '0')
}

export function setSlowmo(v) {
  state.slowmo = Number(v)
  localStorage.setItem('uia.slowmo', String(v))
}

export const currentEnv = computed(
  () => state.envs.find((e) => e.id === state.currentEnvId) || state.envs[0] || null
)
export const runningCount = computed(() => state.runs.filter((r) => r.status === 'running').length)

let pollTimer = null

async function call(fn) {
  try {
    return await fn()
  } catch (e) {
    ElMessage.error(e?.message || '操作失败')
    return null
  }
}

async function apply(fn, key) {
  const res = await call(fn)
  if (res != null) state[key] = res
  return res
}

export async function refreshRuns() {
  state.runs = await api.listRuns()
}

function startPolling() {
  if (pollTimer) return
  pollTimer = setInterval(async () => {
    try {
      await refreshRuns()
    } catch {
      clearInterval(pollTimer)
      pollTimer = null
      return
    }
    if (!runningCount.value) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }, 1000)
}

export async function loadAll() {
  state.loading = true
  try {
    const [cases, envs, scenarios, modules] = await Promise.all([
      api.listCases(),
      api.listEnvs(),
      api.listScenarios(),
      api.listModules(),
    ])
    Object.assign(state, { cases, envs, scenarios, modules })
    const saved = Number(localStorage.getItem('uia.env'))
    state.currentEnvId = envs.some((e) => e.id === saved) ? saved : envs[0]?.id ?? null
    await refreshRuns()
    if (runningCount.value) startPolling()
  } catch (e) {
    ElMessage.error(`加载数据失败：${e.message}，请确认后端已启动`)
  } finally {
    state.loading = false
  }
}

export function selectEnv(id) {
  state.currentEnvId = id
  localStorage.setItem('uia.env', String(id))
}

export const saveCase = async (data, id) => {
  const res = await apply(() => api.saveCase(data, id), 'cases')
  if (res) await ensureModule(data.module)
  return res
}
export const duplicateCase = async (id) => apply(() => api.duplicateCase(id), 'cases')
export const deleteCase = async (id) => {
  const res = await apply(() => api.deleteCase(id), 'cases')
  if (res) state.scenarios = await api.listScenarios()
  return res
}
export const deleteCases = async (ids) => {
  const res = await apply(() => api.deleteCases(ids), 'cases')
  if (res) state.scenarios = await api.listScenarios()
  return res
}
export const unbindEnv = async (ids, envId) => apply(() => api.unbindEnv(ids, envId), 'cases')

export const saveScenario = async (data, id) => {
  const res = await apply(() => api.saveScenario(data, id), 'scenarios')
  if (res) await ensureModule(data.module)
  return res
}

export const refreshModules = async () => {
  state.modules = await api.listModules()
}

export const ensureModule = async (name) => {
  if (!name) return
  if (state.modules.some((m) => m.name === name)) return
  state.modules = await api.ensureModule(name)
}

export const createModule = async (name) => apply(() => api.createModule(name), 'modules')

export const renameModule = async (id, name) => {
  const res = await apply(() => api.renameModule(id, name), 'modules')
  if (res) {
    const [cases, scenarios] = await Promise.all([api.listCases(), api.listScenarios()])
    state.cases = cases
    state.scenarios = scenarios
  }
  return res
}

export const deleteModule = async (id) => apply(() => api.deleteModule(id), 'modules')
export const deleteScenario = async (id) => apply(() => api.deleteScenario(id), 'scenarios')

export const saveEnv = async (data, id) => apply(() => api.saveEnv(data, id), 'envs')
export const deleteEnv = async (id) => {
  const res = await apply(() => api.deleteEnv(id), 'envs')
  if (res && state.currentEnvId === id) selectEnv(state.envs[0]?.id ?? null)
  return res
}
export const duplicateEnv = async (id) => apply(() => api.duplicateEnv(id), 'envs')
export const refreshEnvs = async () => {
  state.envs = await api.listEnvs()
}

export async function startRun({ caseIds = [], scenarioId = null }) {
  state.starting = true
  try {
    const res = await call(() =>
      api.startRun({ caseIds, scenarioId, envId: state.currentEnvId, visual: state.visual, slowmo: state.slowmo })
    )
    if (!res) return null
    await refreshRuns()
    startPolling()
    return res
  } finally {
    state.starting = false
  }
}

export async function cancelRun(runId) {
  const res = await call(() => api.cancelRun(runId))
  if (res) await refreshRuns()
  startPolling()
}

export async function deleteRuns(ids) {
  const res = await call(() => api.deleteRuns(ids))
  if (res) await refreshRuns()
  return res
}

export const loadRunLogs = (runId) => api.getRun(runId)

export const statusText = (s) =>
  ({ running: '运行中', passed: '通过', failed: '失败', canceled: '已取消', pending: '排队中' }[s] || s)
export const statusType = (s) =>
  ({ running: 'primary', passed: 'success', failed: 'danger', canceled: 'info', pending: 'info' }[s] || 'info')
export const shortBatch = (b) => (b ? `#${String(b).slice(-4)}` : '-')
export { SAMPLE_CODE } from './constants'
