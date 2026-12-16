<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { state, saveEnv, deleteEnv, duplicateEnv, selectEnv, refreshEnvs, currentEnv } from '../store'
import { api } from '../api'
import PageHeader from '../components/PageHeader.vue'
import { fmt } from '../utils/time'

const dialogOpen = ref(false)
const editing = ref(null)
const form = ref({ name: '', baseUrl: '', enabled: true, variables: [], clearKeys: '', dataVars: [], bindings: [] })

const stateOpen = ref(false)
const stateEnv = ref(null)
const capture = ref({ sid: null, running: false, saved: false, closedByUser: false, error: null })
let poll = null
let pollEpoch = 0

const pick = ref({ open: false, row: null, running: false, text: '' })
let pickTimer = null

function resetVar() {
  return { key: '', mode: 'seq', prefix: '', start: 1, step: 1, width: 4, valuesText: '', current: 1 }
}

function toFormVars(list) {
  return (list ?? []).map((v) => ({
    key: v.key ?? '',
    mode: v.mode ?? 'seq',
    prefix: v.prefix ?? '',
    start: Number(v.start ?? 1),
    step: Number(v.step ?? 1),
    width: Number(v.width ?? 4),
    valuesText: (v.values ?? []).join(','),
    current: Number(v.current ?? v.start ?? 1),
  }))
}

function toPayloadVars(list) {
  return (list ?? [])
    .filter((v) => v.key.trim())
    .map((v) => ({
      key: v.key.trim(),
      mode: v.mode,
      prefix: v.prefix ?? '',
      start: Number(v.start ?? 1),
      step: Number(v.step ?? 1),
      width: Number(v.width ?? 4),
      values: (v.valuesText ?? '').split(/[,，]/).map((s) => s.trim()).filter(Boolean),
      current: Number(v.current ?? v.start ?? 1),
    }))
}

function open(row) {
  editing.value = row ?? null
  if (row) {
    form.value = {
      name: row.name,
      baseUrl: row.baseUrl,
      enabled: row.enabled !== false,
      variables: (row.variables ?? []).map((v) => ({ ...v })),
      clearKeys: (row.clearKeys ?? []).join(', '),
      dataVars: toFormVars(row.dataVars),
      bindings: (row.bindings ?? []).map((b) => ({ ...b })),
    }
  } else {
    const cur = currentEnv.value
    form.value = {
      name: '',
      baseUrl: cur?.baseUrl ?? '',
      enabled: true,
      variables: (cur?.variables ?? []).map((v) => ({ ...v })),
      clearKeys: (cur?.clearKeys ?? []).join(', '),
      dataVars: toFormVars(cur?.dataVars).map((v) => ({ ...v, current: v.start })),
      bindings: (cur?.bindings ?? []).map((b) => ({ ...b })),
    }
  }
  dialogOpen.value = true
}

function addVar() {
  form.value.variables.push({ key: '', value: '', secret: false })
}

function addDataVar() {
  form.value.dataVars.push(resetVar())
}

function addBinding() {
  form.value.bindings.push({ varKey: form.value.dataVars[0]?.key ?? '', strategy: '', value: '' })
}

async function submit() {
  if (!form.value.name.trim()) return ElMessage.warning('请填写环境名称')
  if (!/^https?:\/\//.test(form.value.baseUrl)) return ElMessage.warning('基础地址需以 http:// 或 https:// 开头')
  await saveEnv(
    {
      name: form.value.name.trim(),
      baseUrl: form.value.baseUrl.trim().replace(/\/$/, ''),
      enabled: form.value.enabled,
      variables: form.value.variables.filter((v) => v.key.trim()),
      clearKeys: form.value.clearKeys.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
      dataVars: toPayloadVars(form.value.dataVars),
      bindings: form.value.bindings.filter((b) => b.varKey && b.strategy && b.value),
    },
    editing.value?.id
  )
  ElMessage.success('已保存')
  dialogOpen.value = false
}

async function remove(row) {
  if (state.envs.length === 1) return ElMessage.warning('至少保留一个环境')
  await ElMessageBox.confirm(`删除环境「${row.name}」？`, '提示', { type: 'warning' })
  await deleteEnv(row.id)
  ElMessage.success('已删除')
}

async function copy(row) {
  await duplicateEnv(row.id)
  ElMessage.success('已复制（数据变量游标已重置为起始值）')
}

function stopPoll() {
  pollEpoch += 1
  clearInterval(poll)
  poll = null
}

function startPoll() {
  stopPoll()
  const my = pollEpoch
  poll = setInterval(() => {
    if (my === pollEpoch) check()
  }, 1500)
}

function openState(row) {
  stateEnv.value = row
  capture.value = { sid: null, running: false, saved: false, closedByUser: false, error: null }
  stateOpen.value = true
}

watch(stateOpen, (open) => {
  if (!open) stopPoll()
})

async function startCapture() {
  if (capture.value.running) return
  capture.value = { sid: null, running: true, saved: false, closedByUser: false, error: null }
  try {
    const { sid } = await api.captureLoginState(stateEnv.value.id)
    capture.value.sid = sid
    startPoll()
  } catch (e) {
    capture.value.running = false
    ElMessage.error(e.message || '打开浏览器失败')
  }
}

async function check() {
  if (!capture.value.sid) return
  try {
    const r = await api.getLoginState(capture.value.sid)
    if (r.expired) {
      stopPoll()
      capture.value.running = false
      capture.value.error = '捕获会话已失效（后端重启过），请重新打开浏览器'
      return
    }
    if (r.saved || r.status === 'finished') {
      stopPoll()
      capture.value.running = false
      capture.value.saved = r.saved
      capture.value.closedByUser = r.closedByUser
      capture.value.error = r.error
      if (r.saved) {
        await refreshEnvs()
        ElMessage.success(`登录态已保存（cookie ${r.cookieCount} 条）`)
      } else if (r.error) {
        ElMessage.error(`捕获失败：${r.error.split('\n')[0]}`)
      }
    }
  } catch {
    stopPoll()
    capture.value.running = false
  }
}

async function saveNow() {
  if (!capture.value.sid) return
  stopPoll()
  const r = await api.saveLoginState(capture.value.sid)
  capture.value.running = false
  capture.value.saved = r.saved
  if (r.saved) {
    await refreshEnvs()
    ElMessage.success(`登录态已保存（cookie ${r.cookieCount} 条）`)
  } else if (r.error) {
    ElMessage.error(`保存失败：${r.error.split('\n')[0]}`)
  }
}

async function abandonCapture() {
  if (capture.value.sid) await api.abortLoginState(capture.value.sid).catch(() => {})
  stopPoll()
  capture.value = { sid: null, running: false, saved: false, closedByUser: false, error: null }
  ElMessage.info('已放弃本次捕获')
}

async function clearState() {
  await ElMessageBox.confirm(`清除环境「${stateEnv.value.name}」的登录态？之后运行的用例需要自行登录`, '提示', {
    type: 'warning',
  })
  await api.clearLoginState(stateEnv.value.id)
  await refreshEnvs()
  ElMessage.success('已清除')
  stateOpen.value = false
}

function stopPick() {
  clearInterval(pickTimer)
  pickTimer = null
}

function bindingOf(key) {
  if (!key) return null
  return (form.bindings || []).find((b) => b.varKey === key && b.strategy) || null
}

async function pickForVar(i) {
  const v = form.dataVars[i]
  if (!v || !v.key) return ElMessage.warning('先填变量名')
  if (!form.bindings) form.bindings = []
  let row = form.bindings.find((b) => b.varKey === v.key) || null
  if (!row) {
    row = { varKey: v.key, strategy: '', value: '' }
    form.bindings.push(row)
  }
  await startPick(row)
}

async function startPick(row) {
  if (!editing.value) return ElMessage.warning('请先保存环境后再捕获元素')
  pick.value = { open: true, row, running: true, text: '浏览器已打开，点击要绑定的元素' }
  try {
    const { sid } = await api.pickElement(editing.value.id)
    stopPick()
    pickTimer = setInterval(async () => {
      try {
        const r = await api.getPickElement(sid)
        if (!r.done) return
        stopPick()
        pick.value.running = false
        if (r.cancelled) {
          pick.value.open = false
          return
        }
        const best = (r.candidates || [])[0]
        if (!best) {
          pick.value.open = false
          return ElMessage.warning(r.error || '没有获取到可用的定位')
        }
        row.strategy = best.strategy
        row.value = best.value
        pick.value.open = false
        ElMessage.success(`已捕获：${best.strategy} = ${best.value}`)
      } catch {
        stopPick()
        pick.value.running = false
      }
    }, 1000)
  } catch (e) {
    pick.value.open = false
    ElMessage.error(e.message || '打开浏览器失败')
  }
}

onBeforeUnmount(() => {
  stopPoll()
  stopPick()
})
</script>

<template>
  <div v-loading="state.loading">
    <PageHeader title="环境配置" sub="每个甲方环境可有各自的地址、账号与差异化变量；可保存登录态免验证码">
      <el-button type="primary" @click="open(null)">+ 新建环境</el-button>
    </PageHeader>

    <el-table :data="state.envs">
      <el-table-column prop="name" label="环境 / 甲方" width="200">
        <template #default="{ row }">
          <b>{{ row.name }}</b>
          <el-tag v-if="row.id === state.currentEnvId" size="small" style="margin-left: 8px">当前</el-tag>
          <el-tag v-if="row.enabled === false" type="info" size="small" style="margin-left: 8px">已停用</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="baseUrl" label="基础地址" min-width="180" />
      <el-table-column label="变量" width="70">
        <template #default="{ row }">{{ (row.variables ?? []).length }}</template>
      </el-table-column>
      <el-table-column label="数据变量" width="90">
        <template #default="{ row }">{{ (row.dataVars ?? []).length }}</template>
      </el-table-column>
      <el-table-column label="绑定" width="70">
        <template #default="{ row }">{{ (row.bindings ?? []).length }}</template>
      </el-table-column>
      <el-table-column label="登录态" width="180">
        <template #default="{ row }">
          <el-tag v-if="row.hasState" type="success" size="small">已保存</el-tag>
          <el-tag v-else type="info" size="small">未设置</el-tag>
          <span v-if="row.storageAt" class="muted" style="margin-left: 6px">{{ fmt(row.storageAt) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="250">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="row.id === state.currentEnvId || row.enabled === false" @click="selectEnv(row.id)">
            设为当前
          </el-button>
          <el-button link type="primary" @click="openState(row)">登录态</el-button>
          <el-button link type="primary" @click="open(row)">编辑</el-button>
          <el-button link type="primary" @click="copy(row)">复制</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogOpen" :title="editing ? '编辑环境' : '新建环境'" width="760px" :close-on-click-modal="false">
      <div v-if="!editing && currentEnv" class="muted" style="font-size: 12px; margin-bottom: 10px">
        已带入当前环境「{{ currentEnv.name }}」的地址、变量、数据变量与元素绑定，游标重置为起始值
      </div>
      <el-form label-position="top">
        <div class="row2">
          <el-form-item label="环境名称（建议带甲方）">
            <el-input v-model="form.name" placeholder="例如：甲方A-测试" />
          </el-form-item>
          <el-form-item label="允许执行">
            <el-switch v-model="form.enabled" active-text="启用" inactive-text="停用" />
          </el-form-item>
        </div>
        <el-form-item label="基础地址">
          <el-input v-model="form.baseUrl" placeholder="https://a-test.example.com" />
        </el-form-item>

        <el-form-item label="环境变量（账号等，敏感项日志脱敏）">
          <div v-for="(v, i) in form.variables" :key="i" class="var-row">
            <el-input v-model="v.key" placeholder="key，如 login.path" />
            <el-input v-model="v.value" :type="v.secret ? 'password' : 'text'" :show-password="v.secret" placeholder="value" />
            <el-checkbox v-model="v.secret">敏感</el-checkbox>
            <el-button link type="danger" @click="form.variables.splice(i, 1)">删除</el-button>
          </div>
          <el-button link type="primary" @click="addVar">+ 添加变量</el-button>
        </el-form-item>

        <el-form-item label="执行前忽略的 localStorage 键（逗号分隔）">
          <el-input v-model="form.clearKeys" placeholder="例如：menu" />
        </el-form-item>

        <el-divider content-position="left">数据变量（每次执行按规则取值，适合不能重复的业务数据）</el-divider>
        <div v-for="(v, i) in form.dataVars" :key="'d' + i" class="var-block">
          <div class="var-row">
            <el-input v-model="v.key" placeholder="变量名，如 site_name" style="width: 150px" />
            <el-select v-model="v.mode" style="width: 100px">
              <el-option value="seq" label="递增" />
              <el-option value="list" label="列表轮换" />
              <el-option value="rand" label="随机" />
            </el-select>
            <el-input v-model="v.prefix" placeholder="前缀，如 AutoTest_" style="width: 150px" />
            <template v-if="v.mode === 'seq'">
              <el-input-number v-model="v.start" :min="0" :controls="false" placeholder="起始" style="width: 76px" />
              <el-input-number v-model="v.step" :min="1" :controls="false" placeholder="步长" style="width: 70px" />
              <el-input-number v-model="v.width" :min="0" :controls="false" placeholder="补零" style="width: 70px" />
            </template>
            <el-input v-if="v.mode === 'list'" v-model="v.valuesText" placeholder="值列表，逗号分隔" style="width: 200px" />
            <span class="muted" style="font-size: 12px">当前 {{ v.current }}</span>
            <el-button link type="primary" :disabled="!v.key" @click="pickForVar(i)">
              {{ bindingOf(v.key) ? '重新捕获' : '捕获元素' }}
            </el-button>
            <span v-if="bindingOf(v.key)" class="loc">{{ bindingOf(v.key).strategy }} = {{ bindingOf(v.key).value }}</span>
            <el-button link type="danger" @click="form.dataVars.splice(i, 1)">删除</el-button>
          </div>
        </div>
        <el-button link type="primary" @click="addDataVar">+ 添加数据变量</el-button>

        <el-divider content-position="left">元素绑定（点上方变量行的「捕获元素」，在打开的网页里点一下该字段；录制命中后自动写成 <span v-pre>{{ 变量名 }}</span>）</el-divider>
        <div v-for="(b, i) in form.bindings" :key="'b' + i" class="var-row">
          <el-select v-model="b.varKey" placeholder="变量" style="width: 150px">
            <el-option v-for="v in form.dataVars.filter((x) => x.key)" :key="v.key" :label="v.key" :value="v.key" />
          </el-select>
          <span class="loc">{{ b.strategy ? `${b.strategy} = ${b.value}` : '（未捕获）' }}</span>
          <el-button link type="primary" @click="startPick(b)">捕获</el-button>
          <el-button link type="danger" @click="form.bindings.splice(i, 1)">删除</el-button>
        </div>
        <el-button link type="primary" @click="addBinding">+ 添加绑定</el-button>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="stateOpen"
      title="登录态"
      width="520px"
      :close-on-click-modal="false"
      :close-on-press-escape="!capture.running"
      :show-close="!capture.running"
    >
      <div class="state-body">
        <el-alert type="info" :closable="false" show-icon>
          点「打开浏览器」后在窗口里人工登录（含验证码），登录完成点「保存」或直接关闭浏览器，状态会保存到该环境；之后所有执行与录制都直接以已登录状态启动。
        </el-alert>
        <div v-if="stateEnv" class="muted" style="font-size: 12px">
          环境：{{ stateEnv.name }} · {{ stateEnv.baseUrl }}
        </div>
        <div v-if="capture.running" class="state-hint"><span class="dot" /> 浏览器已打开，登录完成后点「保存登录态」</div>
        <el-alert v-if="capture.error" type="error" :closable="false" :title="capture.error.split('\n')[0]" />
        <div v-else-if="capture.saved" class="state-ok">已保存登录态，后续执行无需再登录</div>
      </div>
      <template #footer>
        <el-button v-if="stateEnv?.hasState && !capture.running" @click="clearState">清除登录态</el-button>
        <el-button v-if="capture.running" @click="abandonCapture">放弃</el-button>
        <el-button v-if="!capture.running" @click="startCapture">
          {{ stateEnv?.hasState ? '重新捕获' : '打开浏览器' }}
        </el-button>
        <el-button type="primary" :disabled="!capture.running" @click="saveNow">保存登录态</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="pick.open" title="捕获元素" width="420px" :close-on-click-modal="false">
      <div class="state-hint"><span class="dot" /> {{ pick.text }}</div>
      <div class="muted" style="font-size: 12px; margin-top: 6px">在打开的浏览器里点一下目标输入框，捕获后自动填回绑定</div>
    </el-dialog>
  </div>
</template>

<style scoped>
.row2 { display: grid; grid-template-columns: 1fr 200px; gap: 14px; }
.var-row { display: flex; gap: 8px; margin-bottom: 8px; align-items: center; flex-wrap: wrap; }
.var-block { border: 1px dashed #e5e7eb; border-radius: 6px; padding: 8px 10px 0; margin-bottom: 8px; }
.loc { font-size: 12px; color: #4b5563; font-family: ui-monospace, Consolas, monospace; }
.state-body { display: flex; flex-direction: column; gap: 12px; }
.state-hint { display: flex; align-items: center; gap: 8px; font-size: 14px; }
.state-ok { color: #16a34a; font-size: 14px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #1677ff; animation: blink 1s infinite; }
@keyframes blink { 50% { opacity: 0.2; } }
</style>
