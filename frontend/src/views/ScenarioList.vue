<script setup>
import { ref, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { state, startRun, saveScenario, deleteScenario } from '../store'
import { fmt } from '../utils/time'
import PageHeader from '../components/PageHeader.vue'
import CasePicker from '../components/CasePicker.vue'

const dialogOpen = ref(false)
const editing = ref(null)
const form = ref({ name: '', module: '', caseIds: [], sharedSession: false })
const pickerOpen = ref(false)

const caseOptions = computed(() => state.cases.map((c) => ({ label: c.name, value: c.id })))
const countOf = (s) => s.caseIds.filter((id) => state.cases.some((c) => c.id === id)).length
const namesOf = (s) =>
  s.caseIds
    .map((id) => state.cases.find((c) => c.id === id)?.name)
    .filter(Boolean)
    .join(' → ')
const pickedNames = computed(() =>
  form.value.caseIds.map((id) => state.cases.find((c) => c.id === id)?.name ?? `#${id}`)
)

function open(row) {
  editing.value = row ?? null
  form.value = row
    ? { name: row.name, module: row.module, caseIds: [...row.caseIds], sharedSession: !!row.sharedSession }
    : { name: '', module: '', caseIds: [], sharedSession: false }
  dialogOpen.value = true
}

async function submit() {
  if (!form.value.name.trim()) return ElMessage.warning('请填写场景名称')
  if (!form.value.caseIds.length) return ElMessage.warning('请至少选择一条用例')
  await saveScenario(
    {
      name: form.value.name.trim(),
      module: form.value.module.trim(),
      caseIds: form.value.caseIds,
      sharedSession: form.value.sharedSession,
    },
    editing.value?.id
  )
  ElMessage.success('已保存')
  dialogOpen.value = false
}

async function run(row) {
  const ids = row.caseIds.filter((id) => state.cases.some((c) => c.id === id))
  if (!ids.length) return ElMessage.warning('场景内没有可执行的用例')
  const res = await startRun({ scenarioId: row.id })
  if (!res) return
  ElMessage.success(
    `场景「${row.name}」已提交，串行执行 ${res.count} 条${res.skipped ? `，跳过 ${res.skipped} 条（不适用于当前环境）` : ''}`
  )
}

async function remove(row) {
  await ElMessageBox.confirm(`删除场景「${row.name}」？用例不会被删除`, '提示', { type: 'warning' })
  await deleteScenario(row.id)
  ElMessage.success('已删除')
}
</script>

<template>
  <div v-loading="state.loading">
    <PageHeader title="场景管理" sub="把多条用例组合成业务场景，按顺序串行执行">
      <el-button type="primary" @click="open(null)">+ 新建场景</el-button>
    </PageHeader>

    <el-table :data="state.scenarios" empty-text="还没有场景，可在用例管理勾选用例后「保存为场景」">
      <el-table-column prop="name" label="场景名称" min-width="200">
        <template #default="{ row }">
          <b>{{ row.name }}</b>
          <el-tag v-if="row.sharedSession" size="small" type="warning" style="margin-left: 8px">共享会话</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="module" label="模块" width="110">
        <template #default="{ row }">{{ row.module || '-' }}</template>
      </el-table-column>
      <el-table-column label="用例数" width="90">
        <template #default="{ row }">{{ countOf(row) }}</template>
      </el-table-column>
      <el-table-column label="用例顺序" min-width="300">
        <template #default="{ row }"><span class="muted">{{ namesOf(row) || '-' }}</span></template>
      </el-table-column>
      <el-table-column label="更新时间" width="170">
        <template #default="{ row }">{{ fmt(row.updatedAt) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="170">
        <template #default="{ row }">
          <el-button link type="primary" @click="run(row)">运行</el-button>
          <el-button link type="primary" @click="open(row)">编辑</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogOpen" :title="editing ? '编辑场景' : '新建场景'" width="620px">
      <el-form label-position="top">
        <div class="row2">
          <el-form-item label="场景名称">
            <el-input v-model="form.name" placeholder="例如：登录成功并创建订单" />
          </el-form-item>
          <el-form-item label="模块">
            <el-select v-model="form.module" filterable allow-create clearable placeholder="选择或输入模块" style="width: 100%">
              <el-option v-for="m in state.modules" :key="m.id" :label="m.name" :value="m.name" />
            </el-select>
          </el-form-item>
        </div>
        <el-form-item label="包含用例（按点击顺序串行执行）">
          <div class="picker-row">
            <el-button @click="pickerOpen = true">
              选择用例（{{ form.caseIds.length }} 条）
            </el-button>
            <span class="muted">支持搜索、按模块筛选、批量加入、调整顺序</span>
          </div>
          <div v-if="pickedNames.length" class="picked">
            <div v-for="(n, i) in pickedNames" :key="i" class="picked-item">
              <span class="idx">{{ i + 1 }}</span>
              <span class="name" :title="n">{{ n }}</span>
            </div>
          </div>
        </el-form-item>
        <el-form-item label="共享浏览器会话">
          <el-switch v-model="form.sharedSession" />
          <span class="muted" style="margin-left: 8px; font-size: 12px">
            开启后整个场景共用一个页面，第 2 条起跳过初始 goto，承接上一步的页面与状态
          </span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <CasePicker v-model:visible="pickerOpen" :ids="form.caseIds" @update:ids="form.caseIds = $event" />
  </div>
</template>

<style scoped>
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.picker-row { display: flex; align-items: center; gap: 10px; }
.picked {
  margin-top: 8px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  max-height: 180px;
  overflow: auto;
  width: 100%;
}
.picked-item { display: flex; gap: 8px; padding: 5px 10px; font-size: 13px; border-bottom: 1px solid #f1f2f4; }
.picked-item:last-child { border-bottom: 0; }
.picked-item .idx { color: #9ca3af; width: 20px; flex: 0 0 20px; text-align: right; }
.picked-item .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
