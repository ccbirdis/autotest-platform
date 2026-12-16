<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { statusText, statusType } from '../store'
import { fmt } from '../utils/time'
import LogDrawer from '../components/LogDrawer.vue'

const route = useRoute()
const router = useRouter()

const data = ref(null)
const loading = ref(true)
const logOpen = ref(false)
const logRunId = ref(null)
const errorDetail = ref(null)
const errorOpen = ref(false)

let timer = null

async function load() {
  try {
    data.value = await api.getReport(route.params.batchId)
    if (data.value && !data.value.complete) startPoll()
    else stopPoll()
  } catch (e) {
    data.value = null
    ElMessage.error(e.message || '报告加载失败')
  } finally {
    loading.value = false
  }
}

function startPoll() {
  stopPoll()
  timer = setInterval(load, 3000)
}

function stopPoll() {
  clearInterval(timer)
  timer = null
}

const stepIcon = (s) => ({ passed: '✓', failed: '✗', skipped: '–', running: '…' }[s] || '·')
const stepType = (s) => ({ passed: 'success', failed: 'danger', skipped: 'info', running: 'warning' }[s] || 'info')

const firstLine = (text) => (text || '').split('\n').find((l) => l.trim()) || ''

function openError(row) {
  errorDetail.value = row
  errorOpen.value = true
}

function openLog(row) {
  logRunId.value = row.id
  logOpen.value = true
}

const rateColor = computed(() => {
  const r = data.value?.passRate ?? 0
  if (r >= 100) return '#16a34a'
  if (r >= 80) return '#d97706'
  return '#dc2626'
})

onMounted(load)
onBeforeUnmount(stopPoll)
</script>

<template>
  <div v-loading="loading">
    <div class="head">
      <div>
        <div class="title">
          执行报告
          <span class="muted" v-if="data">· {{ data.scenario || '#' + String(data.batchId).slice(-4) }}</span>
        </div>
        <div class="sub" v-if="data">
          环境 {{ data.env }} · 开始 {{ fmt(data.startedAt) }}
          <template v-if="data.finishedAt"> · 结束 {{ fmt(data.finishedAt) }}</template>
          · 总耗时 {{ data.totalDuration }}s
        </div>
      </div>
      <div class="actions">
        <el-button @click="router.push('/runs')">返回执行记录</el-button>
        <el-button @click="load">刷新</el-button>
      </div>
    </div>

    <el-empty v-if="!loading && !data" description="该批次没有执行记录" />

    <template v-if="data">
      <el-alert v-if="!data.complete" type="info" :closable="false" show-icon title="执行尚未结束，报告会在全部用例完成后生成（每 3 秒自动刷新）" style="margin-bottom: 14px" />

      <div class="stats">
        <div class="stat">
          <div class="num">{{ data.total }}</div>
          <div class="label">用例总数</div>
        </div>
        <div class="stat">
          <div class="num" style="color: #16a34a">{{ data.counts.passed || 0 }}</div>
          <div class="label">通过</div>
        </div>
        <div class="stat">
          <div class="num" style="color: #dc2626">{{ data.counts.failed || 0 }}</div>
          <div class="label">失败</div>
        </div>
        <div class="stat">
          <div class="num" style="color: #6b7280">{{ data.counts.canceled || 0 }}</div>
          <div class="label">取消</div>
        </div>
        <div class="stat rate">
          <div class="num" :style="{ color: rateColor }">{{ data.passRate }}%</div>
          <div class="label">通过率</div>
        </div>
      </div>

      <el-table :data="data.cases" row-key="id" empty-text="没有用例明细">
        <el-table-column type="expand" width="36">
          <template #default="{ row }">
            <div v-if="row.steps?.length" class="steps">
              <div v-for="s in row.steps" :key="s.seq" class="step-row">
                <el-tag :type="stepType(s.status)" size="small" effect="dark" class="badge">{{ stepIcon(s.status) }}</el-tag>
                <span class="idx">{{ s.seq }}</span>
                <span class="loc">{{ s.label || '（未命名步骤）' }}</span>
              </div>
            </div>
            <span v-else class="muted" style="font-size: 12px">该用例没有步骤数据（旧记录或录制脚本无步骤）</span>
          </template>
        </el-table-column>
        <el-table-column prop="caseName" label="用例" min-width="240">
          <template #default="{ row }"><b>{{ row.caseName }}</b></template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ statusText(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="90">
          <template #default="{ row }">{{ row.duration ? row.duration + 's' : '-' }}</template>
        </el-table-column>
        <el-table-column label="失败原因" min-width="260">
          <template #default="{ row }">
            <span v-if="row.error" class="err-line" :title="row.error" @click="openError(row)">
              {{ firstLine(row.error) }}
            </span>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="截图" width="80">
          <template #default="{ row }">
            <el-image
              v-if="row.screenshot"
              :src="`/api/screenshots/${row.screenshot}`"
              :preview-src-list="[`/api/screenshots/${row.screenshot}`]"
              preview-teleported
              fit="cover"
              class="shot"
            />
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button link type="primary" @click="openLog(row)">日志</el-button>
          </template>
        </el-table-column>
      </el-table>
    </template>

    <LogDrawer v-model:visible="logOpen" :run-id="logRunId" />

    <el-dialog v-model="errorOpen" title="失败原因" width="720px">
      <pre class="err-detail">{{ errorDetail?.error }}</pre>
    </el-dialog>
  </div>
</template>

<style scoped>
.head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: 16px; }
.title { font-size: 20px; font-weight: 600; }
.sub { color: #6b7280; font-size: 13px; margin-top: 4px; }
.stats { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 16px; }
.stat { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px 16px; }
.stat .num { font-size: 24px; font-weight: 600; line-height: 1.2; }
.stat .label { color: #6b7280; font-size: 12px; margin-top: 4px; }
.stat.rate { background: #fafcff; }
.err-line {
  color: #dc2626;
  cursor: pointer;
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
}
.err-line:hover { text-decoration: underline; }
.err-detail {
  background: #0f172a;
  color: #cbd5e1;
  border-radius: 6px;
  padding: 12px 14px;
  font-size: 12.5px;
  line-height: 1.7;
  max-height: 50vh;
  overflow: auto;
  white-space: pre-wrap;
  margin: 0;
}
.shot { width: 56px; height: 36px; border-radius: 4px; cursor: pointer; border: 1px solid #e5e7eb; }
.steps { padding: 6px 16px 8px 28px; background: #fafbfc; }
.step-row { display: flex; gap: 8px; align-items: center; font-size: 12px; padding: 2px 0; }
.step-row .idx { color: #9ca3af; min-width: 18px; text-align: right; }
.step-row .loc { font-family: ui-monospace, Consolas, monospace; color: #374151; }
.badge { min-width: 22px; justify-content: center; }
</style>
