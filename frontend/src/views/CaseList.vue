<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { state, currentEnv, startRun, saveScenario, deleteCase, deleteCases, duplicateCase, unbindEnv } from '../store'
import { fmt } from '../utils/time'
import PageHeader from '../components/PageHeader.vue'
import CaseEditor from '../components/CaseEditor.vue'

const search = ref('')
const module = ref('')
const tag = ref('')
const envFilter = ref(currentEnv.value?.id ?? '')
const selected = ref([])
const editorOpen = ref(false)
const editing = ref(null)
const scenarioOpen = ref(false)
const scenarioForm = ref({ name: '', module: '' })
const table = ref(null)

const modules = computed(() => state.modules.map((m) => m.name))
const tags = computed(() => [...new Set(state.cases.flatMap((c) => c.tags))])

const rows = computed(() =>
  state.cases.filter(
    (c) =>
      c.name.toLowerCase().includes(search.value.trim().toLowerCase()) &&
      (!module.value || c.module === module.value) &&
      (!tag.value || c.tags.includes(tag.value)) &&
      (!envFilter.value || c.envIds === null || c.envIds.includes(envFilter.value))
  )
)

const envName = (id) => state.envs.find((e) => e.id === id)?.name ?? id
const filteredByEnv = computed(() => !!envFilter.value)

const defaultEnvId = computed(() => currentEnv.value?.id ?? '')
const hasFilter = computed(
  () => !!(search.value || module.value || tag.value || envFilter.value !== defaultEnvId.value)
)

function resetFilters() {
  search.value = ''
  module.value = ''
  tag.value = ''
  envFilter.value = defaultEnvId.value
}

watch([search, module, tag, envFilter], () => nextTick(() => table.value?.clearSelection()))
watch(currentEnv, (e) => {
  envFilter.value = e?.id ?? ''
})

function openEditor(row) {
  editing.value = row ?? null
  editorOpen.value = true
}

async function run(row) {
  const env = currentEnv.value
  if (!env || env.enabled === false) return ElMessage.warning('当前环境已停用，请先在环境配置中启用')
  if (row.envIds !== null && !row.envIds.includes(env.id)) return ElMessage.warning('该用例不适用于当前环境')
  const res = await startRun({ caseIds: [row.id] })
  if (res) ElMessage.success('已开始执行，结果见「执行记录」')
}

async function runAll() {
  const res = await startRun({ caseIds: selected.value.map((r) => r.id) })
  if (!res) return
  ElMessage.success(`已提交 ${res.count} 条${res.skipped ? `，跳过 ${res.skipped} 条（不适用于当前环境）` : ''}`)
}

function openScenario() {
  scenarioForm.value = { name: '', module: '' }
  scenarioOpen.value = true
}

async function saveAsScenario() {
  if (!scenarioForm.value.name.trim()) return ElMessage.warning('请填写场景名称')
  await saveScenario({
    name: scenarioForm.value.name.trim(),
    module: scenarioForm.value.module.trim(),
    caseIds: selected.value.map((r) => r.id),
  })
  ElMessage.success(`已保存为场景（${selected.value.length} 条用例）`)
  scenarioOpen.value = false
}

async function remove(row) {
  if (filteredByEnv.value) {
    if (state.envs.length === 1) return ElMessage.warning('当前只有一个环境，移除后该用例无处执行，请直接删除')
    await ElMessageBox.confirm(
      `将用例「${row.name}」从「${envName(envFilter.value)}」移除？其他环境中的应用会保留`,
      '从环境移除',
      { type: 'warning', confirmButtonText: '移除' }
    )
    await unbindEnv([row.id], envFilter.value)
    ElMessage.success(`已从「${envName(envFilter.value)}」移除`)
    return
  }
  await ElMessageBox.confirm(`删除用例「${row.name}」？场景中的引用会一并移除`, '提示', { type: 'warning' })
  await deleteCase(row.id)
  ElMessage.success('已删除')
}

async function removeSelected() {
  const n = selected.value.length
  const names = selected.value.slice(0, 3).map((r) => r.name).join('、')
  const ids = selected.value.map((r) => r.id)

  if (filteredByEnv.value) {
    if (state.envs.length === 1) return ElMessage.warning('当前只有一个环境，移除后这些用例无处执行，请直接删除')
    await ElMessageBox.confirm(
      `将选中的 ${n} 条用例从「${envName(envFilter.value)}」移除？${n > 3 ? `${names} 等` : names}；其他环境中的应用会保留`,
      '从环境移除',
      { type: 'warning', confirmButtonText: '移除' }
    )
    await unbindEnv(ids, envFilter.value)
    selected.value = []
    ElMessage.success(`已从「${envName(envFilter.value)}」移除 ${n} 条用例`)
    return
  }

  await ElMessageBox.confirm(
    `删除选中的 ${n} 条用例？${n > 3 ? `${names} 等` : names}；场景中的引用会一并移除`,
    '批量删除',
    { type: 'warning', confirmButtonText: '删除', confirmButtonClass: 'el-button--danger' }
  )
  await deleteCases(ids)
  selected.value = []
  ElMessage.success(`已删除 ${n} 条用例`)
}

async function copy(row) {
  await duplicateCase(row.id)
  ElMessage.success('已复制')
}
</script>

<template>
  <div v-loading="state.loading">
    <PageHeader title="用例管理" sub="维护 UI 自动化用例脚本，可单条或批量运行">
      <el-button type="primary" @click="openEditor(null)">+ 新建用例</el-button>
    </PageHeader>

    <div class="toolbar">
      <el-input v-model="search" placeholder="搜索用例名称" clearable style="width: 220px" />
      <el-select v-model="module" placeholder="全部模块" clearable style="width: 130px">
        <el-option v-for="m in modules" :key="m" :label="m" :value="m" />
      </el-select>
      <el-select v-model="tag" placeholder="全部标签" clearable style="width: 130px">
        <el-option v-for="t in tags" :key="t" :label="t" :value="t" />
      </el-select>
      <el-select v-model="envFilter" placeholder="全部环境" clearable style="width: 150px">
        <el-option label="全部环境" value="" />
        <el-divider style="margin: 4px 0" />
        <el-option v-for="e in state.envs" :key="e.id" :label="e.name" :value="e.id" />
      </el-select>
      <el-button v-if="hasFilter" link type="primary" @click="resetFilters">重置</el-button>
      <el-button :disabled="!selected.length || state.starting" @click="runAll">
        批量运行{{ selected.length ? ` (${selected.length})` : '' }}
      </el-button>
      <el-button :disabled="!selected.length" type="primary" plain @click="openScenario">
        保存为场景{{ selected.length ? ` (${selected.length})` : '' }}
      </el-button>
      <el-button :disabled="!selected.length" type="danger" plain @click="removeSelected">
        {{ filteredByEnv ? '从环境移除' : '批量删除' }}{{ selected.length ? ` (${selected.length})` : '' }}
      </el-button>
      <span class="grow" />
      <span class="muted">共 {{ state.cases.length }} 条用例<template v-if="rows.length !== state.cases.length">，匹配 {{ rows.length }} 条</template></span>
    </div>

    <el-table
      ref="table"
      :data="rows"
      row-key="id"
      empty-text="没有匹配的用例"
      @selection-change="selected = $event"
    >
      <el-table-column type="selection" width="46" />
      <el-table-column prop="name" label="用例名称" min-width="240">
        <template #default="{ row }"><b>{{ row.name }}</b></template>
      </el-table-column>
      <el-table-column prop="module" label="模块" width="110">
        <template #default="{ row }">{{ row.module || '-' }}</template>
      </el-table-column>
      <el-table-column label="标签" min-width="150">
        <template #default="{ row }">
          <el-tag v-for="t in row.tags" :key="t" type="info" size="small" style="margin-right: 6px">{{ t }}</el-tag>
          <span v-if="!row.tags.length" class="muted">-</span>
        </template>
      </el-table-column>
      <el-table-column label="更新时间" width="170">
        <template #default="{ row }">{{ fmt(row.updatedAt) }}</template>
      </el-table-column>
      <el-table-column label="适用环境" width="130">
        <template #default="{ row }">
          <el-tag v-if="row.envIds === null" size="small" type="info">全部</el-tag>
          <el-tag v-else-if="!row.envIds.length" size="small" type="warning">无</el-tag>
          <el-tag v-else size="small">{{ row.envIds.length }} 个</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="210">
        <template #default="{ row }">
          <el-button link type="primary" @click="run(row)">运行</el-button>
          <el-button link type="primary" @click="openEditor(row)">编辑</el-button>
          <el-button link type="primary" @click="copy(row)">复制</el-button>
          <el-button :class="filteredByEnv ? '' : 'danger'" :type="filteredByEnv ? 'warning' : 'danger'" link @click="remove(row)">
            {{ filteredByEnv ? '移除' : '删除' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <CaseEditor v-model:visible="editorOpen" :source="editing" />

    <el-dialog v-model="scenarioOpen" title="保存为场景" width="520px">
      <el-form label-position="top">
        <el-form-item label="场景名称">
          <el-input v-model="scenarioForm.name" placeholder="例如：登录成功并创建订单" />
        </el-form-item>
        <el-form-item label="模块">
          <el-input v-model="scenarioForm.module" placeholder="订单" />
        </el-form-item>
        <el-form-item :label="`包含用例（${selected.length} 条，按当前勾选顺序执行）`">
          <div>
            <el-tag v-for="(row, i) in selected" :key="row.id" type="info" size="small" style="margin: 0 6px 6px 0">
              {{ i + 1 }}. {{ row.name }}
            </el-tag>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="scenarioOpen = false">取消</el-button>
        <el-button type="primary" @click="saveAsScenario">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
