<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount } from 'vue'
import { loadRunLogs, statusText, statusType } from '../store'
import { fmt, fmtTime } from '../utils/time'

const props = defineProps({
  visible: Boolean,
  runId: { type: String, default: null },
})
const emit = defineEmits(['update:visible'])

const detail = ref(null)
const box = ref(null)
let timer = null

const tail = () => nextTick(() => box.value && (box.value.scrollTop = box.value.scrollHeight))

async function fetchOnce() {
  if (!props.runId) return
  try {
    detail.value = await loadRunLogs(props.runId)
    tail()
  } catch {
    /* 后端刚重启时该记录可能已不存在 */
  }
}

function stop() {
  clearInterval(timer)
  timer = null
}

watch(
  () => [props.visible, props.runId],
  async ([visible]) => {
    stop()
    if (!visible) return
    detail.value = null
    await fetchOnce()
    if (detail.value?.status === 'running') timer = setInterval(fetchOnce, 1000)
  }
)

watch(
  () => detail.value?.status,
  (s) => s && s !== 'running' && stop()
)

onBeforeUnmount(stop)

const levelClass = (level) => ({ ok: 'ok', err: 'err', warn: 'warn' }[level] || '')
const stepIcon = (s) => ({ passed: '✓', failed: '✗', skipped: '–', running: '…' }[s] || '·')
const stepType = (s) => ({ passed: 'success', failed: 'danger', skipped: 'info', running: 'warning' }[s] || 'info')
</script>

<template>
  <el-drawer :model-value="visible" size="620px" @update:model-value="emit('update:visible', $event)">
    <template #header>
      <div>
        <div style="font-size: 16px; font-weight: 600">执行日志</div>
        <div v-if="detail" class="sub">
          {{ detail.caseName }} ·
          <el-tag :type="statusType(detail.status)" size="small">{{ statusText(detail.status) }}</el-tag>
          · {{ detail.env }} · {{ fmt(detail.startedAt) }}
        </div>
        <el-image
          v-if="detail?.screenshot"
          class="shot"
          :src="`/api/screenshots/${detail.screenshot}`"
          :preview-src-list="[`/api/screenshots/${detail.screenshot}`]"
          preview-teleported
          fit="cover"
        />
      </div>
    </template>

    <div v-if="detail?.steps?.length" class="steps">
      <div v-for="s in detail.steps" :key="s.seq" class="step-row">
        <el-tag :type="stepType(s.status)" size="small" effect="dark" class="badge">{{ stepIcon(s.status) }}</el-tag>
        <span class="idx">{{ s.seq }}</span>
        <span class="loc">{{ s.label || '（未命名步骤）' }}</span>
      </div>
    </div>

    <div ref="box" class="logs">
      <div v-for="(l, i) in detail?.logs" :key="i">
        <span class="t">[{{ fmtTime(l.time) }}]</span>
        <span :class="levelClass(l.level)"> {{ l.msg }}</span>
      </div>
      <div v-if="!detail?.logs?.length" class="t">等待日志输出…</div>
    </div>
  </el-drawer>
</template>
