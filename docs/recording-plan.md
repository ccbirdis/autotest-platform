# 录制转脚本方案

目标：在真实浏览器里操作被测系统 → 生成 Playwright Python 脚本 → 存为平台用例 → 可直接运行/批量运行。

## 实现状态

**P0 已落地（自建录制器，非 codegen）**：后端用 Playwright 拉起 Chromium（按环境持久化 profile，登录态保留），注入页面录制脚本，页面右上角有「开始/停止录制」开关，动作通过 `expose_binding` 回传后端；结束后按选择器优先级生成 pytest 用例回填编辑器。

与 codegen 方案相比：多了开关（只录需要的片段）、能拿到动作级 JSON（可做置信度分级和自愈）、不依赖 codegen 的选择器启发式；代价是自己维护注入脚本。

已实现的选择器优先级：`data-testid` → `placeholder` → `role + name` → 作用域内文本（`.el-dialog` / `.el-table__body tr`）→ 文本 → css 降级。输入值命中环境变量时生成 `env_vars["key"]`。

## 架构

```
Chrome 扩展 (MV3, content script)
        │  动作事件 JSON
        ▼  WebSocket
FastAPI  /api/recording/{sessionId}
        │  动作数组落库
        ▼
代码生成器 (Jinja2 模板)
        │
        ▼
用例 code 字段 → 编辑器可改 → 执行器跑 pytest
```

不接管浏览器调试端口，用户在自己已登录的浏览器里录，登录态是现成的。

## 动作模型（先建模，再生成代码）

```json
{ "type": "click", "locator": { "strategy": "role", "value": "button[name=登录]" }, "value": null, "url": "/login", "ts": 1700000000 }
```

- type：`goto` / `click` / `fill` / `select` / `press` / `press_enter` / `assert_visible` / `assert_text`
- 定位策略优先级：`data-testid` > `role + name` > `label` > `placeholder` > `text` > `css 路径`（xpath 兜底，标记为低置信）
- 生成器只认动作数组，不认原始事件；同一份动作可渲染成线性脚本或 POM 片段

## 分阶段

**P1 · 1~2 天**（可用）
- 扩展采集 click / fill / select / enter / 页面跳转
- 生成线性脚本：`page.get_by_role("button", name="登录").click()`
- 前端录制面板：开始/暂停/结束、动作列表可删、结束回填编辑器、保存为用例
- 直接复用现有执行链路运行

**P2 · 1 天**
- 断言录制：右键菜单「期望元素可见 / 期望文案」
- iframe、shadow DOM 动作
- 录制中的撤销/删除单步、动作重新录制

**P3 · 1~2 天**
- 生成 POM 页面对象（按 url 聚类），代码更贴近现有 `pages/*.py` 风格
- 参数化：baseUrl → `app_url`，账号密码 → 变量占位
- 失败自愈：运行时元素找不到，用录制时保存的候选选择器重试并提示

## 关键风险

- 选择器稳定性：动态 class / 随机 id 会让脚本第二天就挂 → 优先 testid/role，和开发约定 `data-testid`
- 录制环境 ≠ 运行环境：录在 UAT、跑在预发，数据依赖会失败 → 用例执行时仍走平台当前环境变量
- canvas、拖拽、复杂富文本无法录制，需手工补
- 录制产出只保证「线性可跑」，有数据依赖的用例仍需人工参数化

## 后端接口草案

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/recording/sessions | 开始录制，返回 sessionId |
| WS | /api/recording/{sessionId} | 扩展推送动作流 |
| POST | /api/recording/{sessionId}/stop | 结束，返回生成的 code + 动作数组 |
| GET | /api/cases/{id}/code | 预览/重新生成代码 |

## 前端衔接点

用例编辑抽屉增加「录制」按钮 → 打开录制引导页（检测扩展是否安装）→ 结束后把 code 回填到脚本编辑框，用户确认后保存。
