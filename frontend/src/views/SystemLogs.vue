<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import PageHeader from '../components/PageHeader.vue'
import { fmt } from '../utils/time'

const filters = reactive({ level: '', category: '', action: '', q: '' })
const page = ref(1)
const pageSize = 50
const data = ref({ total: 0, items: [] })
const loading = ref(false)

const levelType = (lv) => ({ info: 'info', warn: 'warning', error: 'danger' }[lv] || 'info')
const cats = [
  { value: 'http', label: 'http 请求' },
  { value: 'action', label: 'action 业务操作' },
  { value: 'error', label: 'error 异常' },
  { value: 'system', label: 'system 系统事件' },
]
const actions = [
  'http.request', 'system.start', 'system.restart', 'system.launcher',
  'env.', 'case.', 'scenario.', 'run.', 'recording.', 'pick.', 'login.', 'logs.clear',
]

async function load() {
  loading.value = true
  try {
    data.value = await api.listLogs({
      level: filters.level,
      category: filters.category,
      action: filters.action,
      q: filters.q,
      page: page.value,
      pageSize,
    })
  } catch (e) {
    ElMessage.error(e.message || '日志加载失败')
  } finally {
    loading.value = false
  }
}

function search() {
  page.value = 1
  load()
}

function reset() {
  filters.level = ''
  filters.category = ''
  filters.action = ''
  filters.q = ''
  search()
}

async function clearAll() {
  await ElMessageBox.confirm('清空全部平台运行日志？不可恢复', '清空日志', {
    type: 'warning',
    confirmButtonText: '清空',
    confirmButtonClass: 'el-button--danger',
  })
  await api.clearLogs()
  ElMessage.success('已清空')
  page.value = 1
  load()
}

function detailText(d) {
  if (d === null || d === undefined) return ''
  try {
    return JSON.stringify(d, null, 2)
  } catch {
    return String(d)
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <PageHeader title="系统日志" sub="平台自身的运行与操作日志（与用例执行脚本日志无关），保留 30 天 / 最多 5 万条" />

    <div class="toolbar">
      <el-select v-model="filters.level" placeholder="级别" clearable style="width: 110px" @change="search">
        <el-option label="info" value="info" />
        <el-option label="warn" value="warn" />
        <el-option label="error" value="error" />
      </el-select>
      <el-select v-model="filters.category" placeholder="类别" clearable style="width: 160px" @change="search">
        <el-option v-for="c in cats" :key="c.value" :label="c.label" :value="c.value" />
      </el-select>
      <el-select v-model="filters.action" placeholder="动作（前缀）" clearable filterable allow-create default-first-option style="width: 190px" @change="search">
        <el-option v-for="a in actions" :key="a" :label="a" :value="a" />
      </el-select>
      <el-input v-model="filters.q" placeholder="关键字（概要 / 动作 / detail）" clearable style="width: 260px" @keyup.enter="search" @clear="search" />
      <el-button @click="search">查询</el-button>
      <el-button @click="reset">重置</el-button>
      <span class="grow" />
      <el-button @click="load">刷新</el-button>
      <el-button type="danger" plain @click="clearAll">清空</el-button>
    </div>

    <el-table :data="data.items" row-key="id" empty-text="暂无日志">
      <el-table-column type="expand" width="36">
        <template #default="{ row }">
          <pre v-if="row.detail" class="detail">{{ detailText(row.detail) }}</pre>
          <div v-else class="muted" style="padding: 4px 16px">（无详情）</div>
        </template>
      </el-table-column>
      <el-table-column label="时间" width="170">
        <template #default="{ row }">{{ fmt(row.ts) }}</template>
      </el-table-column>
      <el-table-column label="级别" width="80">
        <template #default="{ row }">
          <el-tag :type="levelType(row.level)" size="small">{{ row.level }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="category" label="类别" width="90" />
      <el-table-column prop="action" label="动作" width="170">
        <template #default="{ row }"><span class="mono">{{ row.action }}</span></template>
      </el-table-column>
      <el-table-column prop="message" label="概要" min-width="320">
        <template #default="{ row }"><span :class="{ err: row.level === 'error' }">{{ row.message }}</span></template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="70" />
      <el-table-column label="耗时" width="80">
        <template #default="{ row }">{{ row.durationMs != null ? row.durationMs + 'ms' : '-' }}</template>
      </el-table-column>
    </el-table>

    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="data.total"
        layout="total, prev, pager, next"
        @current-change="load"
      />
    </div>
  </div>
</template>

<style scoped>
.toolbar { display: flex; gap: 10px; align-items: center; margin-bottom: 12px; flex-wrap: wrap; }
.toolbar .grow { flex: 1; }
.pager { display: flex; justify-content: flex-end; margin-top: 12px; }
.mono { font-family: ui-monospace, Consolas, 'Courier New', monospace; font-size: 12px; }
.err { color: #dc2626; }
.detail {
  margin: 0 16px;
  padding: 10px 12px;
  background: #0f172a;
  color: #cbd5e1;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.6;
  max-height: 300px;
  overflow: auto;
  white-space: pre-wrap;
}
</style>
