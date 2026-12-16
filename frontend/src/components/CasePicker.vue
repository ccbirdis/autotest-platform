<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import Sortable from 'sortablejs'
import { state } from '../store'

const props = defineProps({
  visible: Boolean,
  ids: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:visible', 'update:ids'])

const search = ref('')
const module = ref('')
const envFilter = ref('')
const picked = ref([])
const leftSelected = ref([])
const leftTable = ref(null)
const rightTable = ref(null)
let sortable = null

const byId = computed(() => Object.fromEntries(state.cases.map((c) => [c.id, c])))
const modules = computed(() => [...new Set(state.cases.map((c) => c.module).filter(Boolean))])

const candidates = computed(() =>
  state.cases.filter(
    (c) =>
      !picked.value.includes(c.id) &&
      c.name.toLowerCase().includes(search.value.trim().toLowerCase()) &&
      (!module.value || c.module === module.value) &&
      (!envFilter.value || c.envIds === null || c.envIds.includes(envFilter.value))
  )
)

const pickedRows = computed(() =>
  picked.value.map((id, i) => ({ ...(byId.value[id] ?? { name: `#${id}`, module: '' }), id, order: i + 1 }))
)

function initSortable() {
  destroySortable()
  const tbody = rightTable.value?.$el?.querySelector('.el-table__body-wrapper tbody')
  if (!tbody) return
  sortable = Sortable.create(tbody, {
    animation: 150,
    handle: '.drag-handle',
    ghostClass: 'drag-ghost',
    onEnd: ({ oldIndex, newIndex }) => {
      if (oldIndex === newIndex) return
      const next = [...picked.value]
      const [moved] = next.splice(oldIndex, 1)
      next.splice(newIndex, 0, moved)
      picked.value = next
    },
  })
}

function destroySortable() {
  sortable?.destroy()
  sortable = null
}

watch(
  () => props.visible,
  async (open) => {
    if (!open) {
      destroySortable()
      return
    }
    picked.value = [...props.ids]
    search.value = ''
    module.value = ''
    envFilter.value = ''
    leftSelected.value = []
    await nextTick()
    setTimeout(initSortable, 50)
  }
)

onBeforeUnmount(destroySortable)

function add() {
  if (!leftSelected.value.length) return ElMessage.warning('请先在左侧勾选用例')
  picked.value.push(...leftSelected.value.map((c) => c.id))
  leftSelected.value = []
  leftTable.value?.clearSelection()
}

function addAll() {
  if (!candidates.value.length) return
  picked.value.push(...candidates.value.map((c) => c.id))
  leftSelected.value = []
  leftTable.value?.clearSelection()
}

function move() {}

function remove(id) {
  picked.value = picked.value.filter((x) => x !== id)
}

function clearAll() {
  picked.value = []
}

function confirm() {
  emit('update:ids', [...picked.value])
  emit('update:visible', false)
}
</script>

<template>
  <el-dialog
    :model-value="visible"
    title="选择用例"
    width="960px"
    @update:model-value="emit('update:visible', $event)"
  >
    <div class="picker">
      <div class="panel">
        <div class="panel-head">
          <el-input v-model="search" placeholder="搜索用例名称" clearable size="small" style="width: 130px" />
          <el-select v-model="module" placeholder="全部模块" clearable size="small" style="width: 105px">
            <el-option v-for="m in modules" :key="m" :label="m" :value="m" />
          </el-select>
          <el-select v-model="envFilter" placeholder="全部环境" clearable size="small" style="width: 120px">
            <el-option v-for="e in state.envs" :key="e.id" :label="e.name" :value="e.id" />
          </el-select>
          <span class="grow" />
          <el-button size="small" :disabled="!leftSelected.length" type="primary" plain @click="add">加入 →</el-button>
        </div>
        <el-table
          ref="leftTable"
          :data="candidates"
          size="small"
          height="360"
          row-key="id"
          empty-text="没有可添加的用例"
          @selection-change="leftSelected = $event"
        >
          <el-table-column type="selection" width="40" />
          <el-table-column prop="name" label="用例名称" min-width="200" show-overflow-tooltip />
          <el-table-column prop="module" label="模块" width="72" />
          <el-table-column label="环境" width="86">
            <template #default="{ row }">
              <span class="muted">{{ row.envIds === null || !row.envIds ? '全部' : row.envIds.length + ' 个' }}</span>
            </template>
          </el-table-column>
        </el-table>
        <div class="panel-foot">
          <el-button link type="primary" size="small" :disabled="!candidates.length" @click="addAll">
            全部加入当前筛选（{{ candidates.length }}）
          </el-button>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <b>已选 {{ picked.length }} 条</b>
          <span class="grow" />
          <el-button size="small" :disabled="!picked.length" @click="clearAll">清空</el-button>
        </div>
        <el-table ref="rightTable" :data="pickedRows" size="small" height="360" row-key="id" empty-text="还没有选用例">
          <el-table-column width="36">
            <template #default>
              <span class="drag-handle" title="拖动调整顺序">⠿</span>
            </template>
          </el-table-column>
          <el-table-column prop="order" label="#" width="42" />
          <el-table-column prop="name" label="用例名称" min-width="170" show-overflow-tooltip />
          <el-table-column label="操作" width="70">
            <template #default="{ row }">
              <el-button link type="danger" @click="remove(row.id)">移出</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="panel-foot muted">按住左侧 ⠿ 拖动调整顺序，顺序即串行执行顺序</div>
      </div>
    </div>

    <template #footer>
      <el-button @click="emit('update:visible', false)">取消</el-button>
      <el-button type="primary" @click="confirm">确定（{{ picked.length }} 条）</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.picker { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.panel { border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden; display: flex; flex-direction: column; }
.panel-head { display: flex; gap: 8px; align-items: center; padding: 10px; border-bottom: 1px solid #e5e7eb; }
.panel-head .grow { flex: 1; }
.panel-foot { padding: 8px 10px; border-top: 1px solid #e5e7eb; }
.drag-handle {
  cursor: grab;
  color: #9ca3af;
  font-size: 14px;
  letter-spacing: -1px;
  user-select: none;
}
.drag-handle:active { cursor: grabbing; }
:deep(.drag-ghost) { opacity: 0.4; background: #e8f1ff; }
</style>
