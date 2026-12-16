<script setup>
import { ref, watch, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { saveCase, SAMPLE_CODE, state, currentEnv } from '../store'
import { api } from '../api'

const props = defineProps({
  visible: Boolean,
  source: { type: Object, default: null },
})
const emit = defineEmits(['update:visible'])

const form = ref({ name: '', module: '', tags: [], envIds: [], code: '', rawActions: [] })
const saving = ref(false)

const rec = ref({ open: false, sid: null, elapsed: 0, count: 0, starting: false })
let tick = null
let poll = null
let pollEpoch = 0

const clearTimers = () => {
  pollEpoch += 1
  clearInterval(tick)
  clearInterval(poll)
  tick = poll = null
}

watch(
  () => props.visible,
  (open) => {
    if (!open) {
      stopRecordingSilently()
      return
    }
    form.value = {
      name: props.source?.name ?? '',
      module: props.source?.module ?? '',
      tags: [...(props.source?.tags ?? [])],
      envIds: props.source ? [...(props.source.envIds ?? [])] : (currentEnv.value ? [currentEnv.value.id] : []),
      code: props.source?.code ?? SAMPLE_CODE,
      rawActions: [...(props.source?.rawActions ?? [])],
    }
    nextTick(() => document.querySelector('#f-code')?.focus())
  }
)

async function stopRecordingSilently() {
  clearTimers()
  rec.value.open = false
  if (rec.value.sid) {
    await api.stopRecording(rec.value.sid).catch(() => {})
    rec.value.sid = null
  }
}

async function submit() {
  if (!form.value.name.trim()) return ElMessage.warning('请填写用例名称')
  saving.value = true
  try {
    await saveCase(
      {
        ...form.value,
        name: form.value.name.trim(),
        envIds: form.value.envIds.length ? form.value.envIds : null,
      },
      props.source?.id
    )
    ElMessage.success(props.source ? '已保存' : '用例已创建')
    emit('update:visible', false)
  } finally {
    saving.value = false
  }
}

async function startRecording() {
  if (rec.value.open) return
  const env = currentEnv.value
  if (!env) return ElMessage.warning('请先配置并选择环境')
  if (env.enabled === false) return ElMessage.warning('当前环境已停用')
  rec.value = { open: true, sid: null, elapsed: 0, count: 0, starting: true }
  try {
    const { sid } = await api.startRecording({ envId: env.id, name: form.value.name })
    rec.value.sid = sid
    rec.value.starting = false
    tick = setInterval(() => (rec.value.elapsed += 1), 1000)
    const my = pollEpoch
    poll = setInterval(() => {
      if (my === pollEpoch) check()
    }, 2000)
  } catch (e) {
    rec.value.open = false
    ElMessage.error(e.message || '录制启动失败')
  }
}

async function check() {
  if (!rec.value.sid) return
  try {
    const r = await api.getRecording(rec.value.sid)
    rec.value.count = r.count ?? rec.value.count
    if (r.expired) {
      clearTimers()
      rec.value.open = false
      ElMessage.warning('录制会话已失效（后端重启过），请重新录制')
      return
    }
    if (r.status === 'finished') apply(r)
  } catch {
    clearTimers()
  }
}

async function finish() {
  if (!rec.value.sid) return
  apply(await api.stopRecording(rec.value.sid))
}

async function discard() {
  if (rec.value.sid) await api.stopRecording(rec.value.sid).catch(() => {})
  clearTimers()
  rec.value.open = false
  ElMessage.info('已放弃本次录制')
}

function apply(res) {
  clearTimers()
  rec.value.open = false
  if (res?.error) {
    ElMessage.error(`录制失败：${String(res.error).split('\n')[0]}`)
    return
  }
  if (!res?.code) return
  form.value.code = res.code
  form.value.rawActions = res.rawActions ?? []
  if (!form.value.name.trim()) ElMessage.success('录制完成，请补填用例名称后保存')
  else ElMessage.success('录制完成，脚本已填入编辑器，请检查后保存')
}

function setAssert(a, kind) {
  if (!kind) {
    delete a.assert
    return
  }
  a.assert = { kind, value: a.assert?.value ?? '' }
}

async function generateFromSteps() {
  if (!form.value.rawActions?.length) return ElMessage.warning('没有原始步骤')
  const envId = form.value.envIds?.length ? form.value.envIds[0] : currentEnv.value?.id
  try {
    const { code } = await api.generateSteps({
      rawActions: form.value.rawActions,
      name: form.value.name || 'preview',
      envId,
    })
    form.value.code = code
    ElMessage.success('已按步骤重新生成脚本（含断言），确认后保存')
  } catch (e) {
    ElMessage.error(e.message || '生成失败')
  }
}

function stepText(a) {
  const sel = a?.selector || {}
  const args = sel.args || {}
  const parts = []
  if (sel.engine) parts.push(`${sel.engine}:${args.value ?? args.name ?? args.role ?? ''}`)
  if (a?.value) parts.push(`= ${a.value}`)
  if (a?.label) parts.push(`= ${a.label}`)
  const pos = a?.position
  if (pos && pos.x != null) parts.push(`@(${pos.x},${pos.y})`)
  if (a?.scope?.kind) parts.push(`[${a.scope.kind}]`)
  return parts.join(' ') || a?.tag || ''
}

onBeforeUnmount(clearTimers)
</script>

<template>
  <el-drawer
    :model-value="visible"
    :title="source ? '编辑用例' : '新建用例'"
    size="620px"
    @update:model-value="emit('update:visible', $event)"
  >
    <el-form label-position="top">
      <el-form-item label="用例名称">
        <el-input v-model="form.name" placeholder="例如：登录-账号密码正常登录" />
      </el-form-item>
      <div class="row2">
        <el-form-item label="模块">
          <el-select v-model="form.module" filterable allow-create default-first-option placeholder="选择或输入模块">
            <el-option v-for="m in state.modules" :key="m.id" :label="m.name" :value="m.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="标签">
          <el-select v-model="form.tags" multiple filterable allow-create default-first-option placeholder="输入后回车">
            <el-option v-for="t in ['smoke', '回归', '核心']" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
      </div>
      <el-form-item label="适用环境（留空表示全部环境）">
        <el-select v-model="form.envIds" multiple placeholder="全部环境" style="width: 100%">
          <el-option v-for="e in state.envs" :key="e.id" :label="e.name" :value="e.id" />
        </el-select>
      </el-form-item>
      <el-form-item>
        <template #label>
          <span>脚本（Python · Playwright）</span>
          <el-button link type="primary" size="small" style="margin-left: 10px" @click="startRecording">
            录制
          </el-button>
        </template>
        <el-input id="f-code" v-model="form.code" type="textarea" :rows="18" class="mono" spellcheck="false" />
      </el-form-item>
      <el-collapse v-if="form.rawActions?.length" class="raw-steps">
        <el-collapse-item :title="`原始步骤（${form.rawActions.length} 步，录制原样留档）`" name="raw">
          <div class="raw-tools">
            <el-button size="small" type="primary" @click="generateFromSteps">用步骤生成脚本</el-button>
            <span class="muted" style="font-size: 12px">删除步骤 = 去噪；配了断言的步骤会生成 expect(...)</span>
          </div>
          <div v-for="(a, i) in form.rawActions" :key="i" class="raw-row">
            <span class="raw-idx">{{ i + 1 }}</span>
            <span class="raw-type">{{ a.type }}</span>
            <span class="loc">{{ stepText(a) }}</span>
            <span class="raw-ops">
              <el-select
                :model-value="a.assert?.kind || ''"
                size="small"
                placeholder="不校验"
                style="width: 92px"
                @update:model-value="setAssert(a, $event)"
              >
                <el-option label="不校验" value="" />
                <el-option label="可见" value="visible" />
                <el-option label="文本" value="text" />
              </el-select>
              <el-input
                v-if="a.assert?.kind === 'text'"
                v-model="a.assert.value"
                size="small"
                placeholder="期望文本"
                style="width: 130px"
              />
              <el-button link type="danger" size="small" @click="form.rawActions.splice(i, 1)">删除</el-button>
            </span>
          </div>
        </el-collapse-item>
      </el-collapse>
    </el-form>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
    </template>

    <el-dialog v-model="rec.open" title="录制中" width="440px" :close-on-click-modal="false">
      <div class="rec-body">
        <el-alert type="info" :closable="false" show-icon>
          浏览器打开后，页面右上角有录制开关：<b>点「开始录制」只录你需要的那一段</b>，点「停止录制」暂停；关闭浏览器窗口即结束并生成脚本。
        </el-alert>
        <div class="rec-status">
          <template v-if="rec.starting">正在启动浏览器…</template>
          <template v-else>
            <span class="dot" /> 已录 {{ rec.count }} 步 · {{ rec.elapsed }} 秒
          </template>
        </div>
        <div class="muted" style="font-size: 12px">
          环境：{{ currentEnv?.name }} · {{ currentEnv?.baseUrl }}
        </div>
      </div>
      <template #footer>
        <el-button @click="discard">放弃</el-button>
        <el-button type="primary" :disabled="rec.starting" @click="finish">结束并填入脚本</el-button>
      </template>
    </el-dialog>
  </el-drawer>
</template>

<style scoped>
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.row2 :deep(.el-select) { width: 100%; }
.mono :deep(textarea) {
  font-family: ui-monospace, Consolas, 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.65;
  background: #fbfbfc;
}
.raw-steps { margin-top: -8px; }
.raw-tools { display: flex; gap: 8px; align-items: center; margin-bottom: 6px; }
.raw-row { display: flex; gap: 8px; align-items: center; font-size: 12px; padding: 2px 0; flex-wrap: wrap; }
.raw-ops { display: flex; gap: 6px; align-items: center; margin-left: auto; }
.raw-idx { color: #9ca3af; min-width: 22px; text-align: right; }
.raw-type {
  font-family: ui-monospace, Consolas, 'Courier New', monospace;
  color: #1677ff; min-width: 46px;
}
.rec-body { display: flex; flex-direction: column; gap: 14px; }
.rec-status { display: flex; align-items: center; gap: 8px; font-size: 14px; }
.dot {
  width: 8px; height: 8px; border-radius: 50%; background: #1677ff;
}
@keyframes blink { 50% { opacity: .2; } }
</style>
