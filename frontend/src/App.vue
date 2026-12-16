<script setup>
import { computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { state, runningCount, selectEnv, currentEnv, loadAll, setVisual, setSlowmo } from './store'

const route = useRoute()
const active = computed(() => route.path)

let pingTimer = null

function ping() {
  fetch('/api/ping', { method: 'POST' }).catch(() => {})
}

function bye() {
  navigator.sendBeacon?.('/api/bye')
}

function onPageHide() {
  bye()
}

onMounted(() => {
  loadAll()
  ping()
  pingTimer = setInterval(ping, 5000)
  window.addEventListener('pagehide', onPageHide)
})

onBeforeUnmount(() => {
  clearInterval(pingTimer)
  window.removeEventListener('pagehide', onPageHide)
})
</script>

<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">UI <em>自动化</em>平台</div>
      <el-menu :default-active="active" router class="menu">
        <el-menu-item index="/cases">用例管理</el-menu-item>
        <el-menu-item index="/scenarios">场景管理</el-menu-item>
        <el-menu-item index="/runs">
          执行记录
          <el-badge v-if="runningCount" :value="runningCount" class="menu-badge" />
        </el-menu-item>
        <el-menu-item index="/envs">环境配置</el-menu-item>
        <el-menu-item index="/modules">模块管理</el-menu-item>
        <el-menu-item index="/logs">系统日志</el-menu-item>
      </el-menu>
      <div class="sidebar-foot">
        <div class="exec-opt">
          <el-switch :model-value="state.visual" size="small" @update:model-value="setVisual" />
          <span>可视化执行</span>
        </div>
        <el-select
          v-if="state.visual"
          :model-value="state.slowmo"
          size="small"
          style="width: 100%; margin-bottom: 8px"
          @update:model-value="setSlowmo"
        >
          <el-option :value="0" label="不慢放" />
          <el-option :value="300" label="慢放 300ms" />
          <el-option :value="800" label="慢放 800ms" />
        </el-select>
        <div class="muted" style="margin-bottom: 4px">当前环境</div>
        <el-select
          :model-value="currentEnv?.id"
          size="small"
          style="width: 100%"
          @update:model-value="selectEnv"
        >
          <el-option
            v-for="e in state.envs"
            :key="e.id"
            :label="e.enabled === false ? `${e.name}（已停用）` : e.name"
            :value="e.id"
            :disabled="e.enabled === false"
          />
        </el-select>
        <div class="muted" style="margin-top: 8px; word-break: break-all">{{ currentEnv?.baseUrl }}</div>
      </div>
    </aside>

    <main class="main">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.exec-opt { display: flex; align-items: center; gap: 8px; font-size: 12px; color: #6b7280; margin-bottom: 8px; }
.layout { display: flex; min-height: 100vh; }
.sidebar {
  width: 216px;
  flex: 0 0 216px;
  background: #fff;
  border-right: 1px solid #e5e7eb;
  display: flex;
  flex-direction: column;
  position: sticky;
  top: 0;
  height: 100vh;
}
.menu { border-right: 0; }
.menu-badge { margin-left: 8px; }
.main { flex: 1; min-width: 0; padding: 22px 28px 40px; }
</style>
