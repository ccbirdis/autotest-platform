<script setup>
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { state, createModule, renameModule, deleteModule } from '../store'
import PageHeader from '../components/PageHeader.vue'

const newName = ref('')
const busy = ref(false)

async function add() {
  const name = newName.value.trim()
  if (!name) return ElMessage.warning('请输入模块名')
  busy.value = true
  try {
    const res = await createModule(name)
    if (res) {
      newName.value = ''
      ElMessage.success('已添加')
    }
  } finally {
    busy.value = false
  }
}

async function rename(row) {
  const { value } = await ElMessageBox.prompt('新的模块名（用例和场景会同步更新）', '重命名模块', {
    inputValue: row.name,
    inputPattern: /\S+/,
    inputErrorMessage: '模块名不能为空',
  })
  const res = await renameModule(row.id, value.trim())
  if (res) ElMessage.success('已重命名，用例和场景已同步')
}

async function remove(row) {
  await ElMessageBox.confirm(
    row.cases || row.scenarios
      ? `模块「${row.name}」下还有 ${row.cases} 条用例、${row.scenarios} 个场景，删除前需要先把它们改到其他模块`
      : `删除模块「${row.name}」？`,
    '删除模块',
    { type: 'warning' }
  )
  const res = await deleteModule(row.id)
  if (res) ElMessage.success('已删除')
}
</script>

<template>
  <div v-loading="state.loading">
    <PageHeader title="模块管理" sub="用例和场景共用这份模块列表，重命名会同步更新所有用例、场景" />

    <div class="add-row">
      <el-input v-model="newName" placeholder="新模块名称，例如：登录" style="width: 260px" @keyup.enter="add" />
      <el-button type="primary" :loading="busy" @click="add">添加模块</el-button>
    </div>

    <el-table :data="state.modules" empty-text="还没有模块">
      <el-table-column prop="name" label="模块" min-width="200">
        <template #default="{ row }"><b>{{ row.name }}</b></template>
      </el-table-column>
      <el-table-column label="用例数" width="100">
        <template #default="{ row }">{{ row.cases }}</template>
      </el-table-column>
      <el-table-column label="场景数" width="100">
        <template #default="{ row }">{{ row.scenarios }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150">
        <template #default="{ row }">
          <el-button link type="primary" @click="rename(row)">重命名</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.add-row { display: flex; gap: 10px; margin-bottom: 14px; }
</style>
