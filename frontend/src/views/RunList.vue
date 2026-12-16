<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { state, statusText, statusType, cancelRun, startRun, deleteRuns } from '../store'
import PageHeader from '../components/PageHeader.vue'
import LogDrawer from '../components/LogDrawer.vue'
import { fmt, fmtMonthDay, dayKey } from '../utils/time'

const router = useRouter()

const logOpen = ref(false)
const currentId = ref(null)
const page = ref(1)
const pageSize = 20
const selected = ref([])
const table = ref(null)

const batches = computed(() => {
  const map = new Map()
  for (const r of state.runs) {
    const key = r.batchId ?? `single-${r.id}`
    if (!map.has(key)) {
      map.set(key, {
        key,
        batchId: r.batchId,
        scenario: r.scenario,
        env: r.env,
        runs: [],
      })
    }
    map.get(key).runs.push(r)
  }
  const list = [...map.values()].map((b) => {
    const runs = [...b.runs].sort((a, c) => {
      const sa = a.seq ?? 0
      const sc = c.seq ?? 0
      if (sa !== sc) return sa - sc
      return String(a.startedAt).localeCompare(String(c.startedAt))
    })
    const running = runs.filter((r) => r.status === 'running').length
    const failed = runs.filter((r) => r.status === 'failed').length
    const canceled = runs.filter((r) => r.status === 'canceled').length
    const passed = runs.filter((r) => r.status === 'passed').length
    const status = running ? 'running' : failed ? 'failed' : canceled ? 'canceled' : 'passed'
    const duration = runs.reduce((s, r) => s + (Number(r.duration) || 0), 0)
    return {
      ...b,
      runs,
      total: runs.length,
      passed,
      failed,
      running,
      canceled,
      status,
      duration: Math.round(duration * 10) / 10,
      startedAt: runs[0]?.startedAt,
      finished: running === 0,
    }
  })

  // 当天的第几次执行（按开始时间升序编号）
  const asc = [...list].sort((a, c) => String(a.startedAt).localeCompare(String(c.startedAt)))
  const perDay = new Map()
  for (const b of asc) {
    const k = dayKey(b.startedAt)
    const n = (perDay.get(k) || 0) + 1
    perDay.set(k, n)
    b.daySeq = n
  }

  return list.sort((a, c) => String(c.startedAt).localeCompare(String(a.startedAt)))
})

const paged = computed(() => batches.value.slice((page.value - 1) * pageSize, page.value * pageSize))

function openLog(row) {
  currentId.value = row.id
  logOpen.value = true
}

async function cancelBatch(batch) {
  const running = batch.runs.filter((r) => r.status === 'running')
  for (const r of running) await cancelRun(r.id)
  ElMessage.success('已取消，后续用例不再执行')
}

async function retryCase(row) {
  const res = await startRun({ caseIds: [row.caseId] })
  if (res) ElMessage.success('已重新提交')
}

async function retryFailed(batch) {
  const ids = batch.runs.filter((r) => r.status === 'failed' || r.status === 'canceled').map((r) => r.caseId)
  const res = await startRun({ caseIds: ids })
  if (res) ElMessage.success(`已重新提交 ${res.count} 条`)
}

async function removeSelected() {
  const ids = selected.value.flatMap((b) => b.runs.map((r) => r.id))
  const n = selected.value.length
  if (selected.value.some((b) => b.running)) return ElMessage.warning('选中项里有运行中的记录，请先取消')
  await ElMessageBox.confirm(`删除选中的 ${n} 次执行记录（含明细日志），不可恢复`, '批量删除', {
    type: 'warning',
    confirmButtonText: '删除',
    confirmButtonClass: 'el-button--danger',
  })
  await deleteRuns(ids)
  selected.value = []
  ElMessage.success(`已删除 ${n} 次执行（${ids.length} 条明细）`)
}

function summary(batch) {
  const parts = [`${batch.total} 条`]
  if (batch.passed) parts.push(`通过 ${batch.passed}`)
  if (batch.failed) parts.push(`失败 ${batch.failed}`)
  if (batch.canceled) parts.push(`取消 ${batch.canceled}`)
  if (batch.running) parts.push(`运行中 ${batch.running}`)
  return parts.join(' · ')
}
</script>

<template>
  <div>
    <PageHeader title="执行记录" sub="一次执行一条记录，点左侧箭头展开查看每条用例的明细与日志" />

    <div class="toolbar">
      <el-button type="danger" plain :disabled="!selected.length" @click="removeSelected">
        批量删除{{ selected.length ? ` (${selected.length})` : '' }}
      </el-button>
      <span class="grow" />
      <span class="muted">共 {{ batches.length }} 次执行</span>
    </div>

    <el-table
      ref="table"
      :data="paged"
      row-key="key"
      empty-text="还没有执行记录，去用例管理或场景管理发起执行"
      @selection-change="selected = $event"
    >
      <el-table-column type="selection" width="46" />
      <el-table-column type="expand">
        <template #default="{ row }">
          <div class="expand">
            <el-table :data="row.runs" size="small">
              <el-table-column prop="caseName" label="用例名称" min-width="240" />
              <el-table-column label="状态" width="100">
                <template #default="{ row: r }">
                  <el-tag :type="statusType(r.status)" size="small">{{ statusText(r.status) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="耗时" width="80">
                <template #default="{ row: r }">{{ r.duration ? r.duration + 's' : '-' }}</template>
              </el-table-column>
              <el-table-column label="开始时间" width="170">
                <template #default="{ row: r }">{{ fmt(r.startedAt) }}</template>
              </el-table-column>
              <el-table-column label="截图" width="80">
                <template #default="{ row: r }">
                  <el-image
                    v-if="r.screenshot"
                    :src="`/api/screenshots/${r.screenshot}`"
                    :preview-src-list="[`/api/screenshots/${r.screenshot}`]"
                    preview-teleported
                    fit="cover"
                    class="shot"
                  />
                  <span v-else class="muted">-</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="130">
                <template #default="{ row: r }">
                  <el-button link type="primary" @click="openLog(r)">日志</el-button>
                  <el-button v-if="r.status === 'failed'" link type="primary" @click="retryCase(r)">重跑</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="来源" min-width="200">
        <template #default="{ row }">
          <span
            :title="`${row.scenario ? '场景' : '用例'}：${row.scenario || '临时执行'}\n当天第 ${row.daySeq} 次\n批次：${row.batchId ?? '-'}\n开始：${fmt(row.startedAt)}`"
          >
            {{ row.scenario || '用例' }}[{{ fmtMonthDay(row.startedAt) }}-{{ row.daySeq }}]
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="env" label="环境" width="130" />
      <el-table-column label="结果" min-width="180">
        <template #default="{ row }">
          <span class="muted">{{ summary(row) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">{{ statusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="耗时" width="90">
        <template #default="{ row }">{{ row.duration ? row.duration + 's' : '-' }}</template>
      </el-table-column>
      <el-table-column label="开始时间" width="170">
        <template #default="{ row }">{{ fmt(row.startedAt) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="210">
        <template #default="{ row }">
          <el-button link type="primary" @click="router.push(`/reports/${row.batchId}`)">报告</el-button>
          <el-button v-if="row.running" link type="warning" @click="cancelBatch(row)">取消</el-button>
          <el-button v-else-if="row.failed || row.canceled" link type="primary" @click="retryFailed(row)">
            重跑失败
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="batches.length > pageSize" style="display: flex; justify-content: flex-end; margin-top: 14px">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="batches.length"
        layout="total, prev, pager, next"
      />
    </div>

    <LogDrawer v-model:visible="logOpen" :run-id="currentId" />
  </div>
</template>

<style scoped>
.expand { padding: 8px 16px 12px 48px; background: #fafbfc; }
.shot { width: 56px; height: 36px; border-radius: 4px; cursor: pointer; border: 1px solid #e5e7eb; }
.toolbar { display: flex; gap: 10px; align-items: center; margin-bottom: 12px; }
.toolbar .grow { flex: 1; }
</style>
