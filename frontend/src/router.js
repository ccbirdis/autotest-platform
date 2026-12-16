import { createRouter, createWebHashHistory } from 'vue-router'
import CaseList from './views/CaseList.vue'
import RunList from './views/RunList.vue'
import EnvList from './views/EnvList.vue'
import ScenarioList from './views/ScenarioList.vue'
import ModuleList from './views/ModuleList.vue'
import Report from './views/Report.vue'
import SystemLogs from './views/SystemLogs.vue'

export default createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/cases' },
    { path: '/cases', component: CaseList },
    { path: '/scenarios', component: ScenarioList },
    { path: '/runs', component: RunList },
    { path: '/envs', component: EnvList },
    { path: '/modules', component: ModuleList },
    { path: '/logs', component: SystemLogs },
    { path: '/reports/:batchId', component: Report },
  ],
})
