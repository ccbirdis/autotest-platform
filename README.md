# UI 自动化平台

前后端分离的 Web UI 自动化测试平台：维护用例 / 场景，按环境真实执行，实时回传日志。

```
backend/    FastAPI + SQLite，执行器（pytest + Playwright 子进程）
frontend/   Vue 3 + Vite + Element Plus
docs/       录制转脚本方案
```

## 启动

两种方式，按需选：

**开发模式（两个窗口，有实时日志、前端热更新）**

```
双击 start.cmd
```
- 后端窗口：`python -m uvicorn...`，接口 http://127.0.0.1:8000/docs
- 前端窗口：`npm run dev`，页面 http://localhost:5173（3 秒后自动打开浏览器）
- 关掉两个窗口即停止，或双击 `stop.cmd`

**单服务模式（一个后台进程，无控制台窗口）**

```
双击 start-quiet.cmd
```
- 先把前端打包到 `frontend/dist`，由后端在 8000 直接提供页面 → 只需要访问 http://127.0.0.1:8000
- `start-quiet.cmd` 只负责调用 `backend\launch.py`（pythonw 运行，窗口一闪即关）；启动器负责拉起 uvicorn、等待端口就绪、打开浏览器，过程写 `backend\launcher.log`，服务日志写 `backend\server.log`
- **关掉页面，服务自动退出**：页面每 5 秒发心跳，关闭/离开页面时发 bye，8 秒内没有新心跳就结束进程；浏览器直接崩溃时兜底 120 秒无心跳退出
- 也可以随时用 `stop.cmd` 手动停
- **注意**：该模式下改完前端代码要重新 `npm run build`（否则页面还是旧版本）；平时开发用开发模式

首次运行会安装依赖（前端约 100 MB），之后不会重复安装。
浏览器内核沿用 `D:\Test\ms-playwright`，执行器通过 `PLAYWRIGHT_BROWSERS_PATH` 传入，不需要额外配置。

## 用例写法

用例是普通的 pytest 函数，可用两个 fixture：

| fixture | 内容 |
|---|---|
| `page` | Playwright 页面（由 pytest-playwright 提供） |
| `app_url` | 当前环境的基础地址 |
| `env_vars` | 当前环境变量字典（敏感项也在内，仅日志脱敏） |

用例默认**已登录**：环境里保存过登录态时，执行器会用该 `storage_state` 启动浏览器，脚本从已登录页面开始，不需要处理登录和验证码。未保存登录态的环境会在日志里提示「登录态：未配置」，脚本需自行登录。

```python
from playwright.sync_api import expect

def test_todo_add(page, app_url):
    page.goto(app_url)
    page.get_by_placeholder("What needs to be done?").fill("买牛奶")
    page.keyboard.press("Enter")
    expect(page.locator(".todo-list li")).to_have_count(1)
```

执行方式：每次运行把脚本写进独立临时目录 → 生成 conftest（注入 `app_url` / `env_vars`）→ `pytest -v -s` 子进程 → 逐行读 stdout 落库。通过=退出码 0。

## 功能现状

- 用例：增删改查、复制、按模块/标签筛选、指定适用环境
- **录制**：用例编辑里点「录制」，平台拉起浏览器，页面右上角有录制开关——只录你想要的那一段，停止后关闭窗口即生成 pytest 脚本回填编辑器（选择器按 testid → placeholder → role+name → 作用域内文本 → css 降级，命中环境变量的输入值自动写成 `env_vars["key"]`）
- 场景：多选用例存为场景，**串行**执行，单条不适用当前环境则跳过；取消后剩余用例不再执行
- **共享会话**：场景可开启「共享浏览器会话」，整个场景共用一个页面，第 2 条起自动跳过初始 `page.goto(app_url)`，承接上一步的页面与表单状态（关闭时每条用例独立进程 + 独立浏览器）
- 环境：多环境（多甲方），各自 baseUrl + 变量表（敏感项日志脱敏）+ 启用开关 + 复制
- **登录态**：环境页点「登录态」→ 打开浏览器人工登录一次（含验证码）→ 保存，之后所有执行与录制都以已登录状态启动；可清除或重新捕获
- **执行前忽略的 localStorage 键**：环境里可配（如 `menu`），执行时从登录态中剔除这些键，避免上次运行残留的页签/缓存出现在新一次执行里；已保存的登录态本身不受影响
- 执行：单条/批量/场景真实运行，1s 轮询状态，日志抽屉实时追加，可取消、失败可重跑
- **可视化执行**：侧边栏底部开关，开启后弹出有头浏览器并按设定速度慢放（0/300/800ms），可直观看到脚本操作过程；只适合本机演示/排查，超时自动放宽 3 倍
- **截图**：每条用例结束后自动截图，存 `backend/screenshots/<用例名>__<runId>.png`，执行记录展开后显示缩略图，点击可放大预览；删除执行记录时一并清理图片
- 数据：SQLite `backend/app.db`，运行记录保留最近 100 条

## 平台运行日志

平台自身的运行/操作日志（**与自动化脚本执行日志 `runs.logs` 无关**，后者仍是用例的 pytest 输出）。

- 存储：同库 `backend/app.db` 的 `app_logs` 表（索引 `ts/level/category/action`），内存队列 + 后台线程每 0.5s / 50 条批量写入，不阻塞请求
- 保留：30 天 且 最多 5 万条，后台线程每小时清理一次最旧记录
- 四类日志：
  - `http`：所有 `/api/*` 请求（method / path / status / 耗时 / query 摘要 / 来源 IP；≥400 记 warn）。**跳过** `/api/ping`、`/api/bye`、`/api/logs*`、`/api/screenshots*` 以及录制/捕获/登录态的状态轮询 GET
  - `action`：环境增/改/删/复制、用例增/改/删/复制/批量删/移除环境、场景增/改/删、录制开始/停止、元素捕获开始/取消/完成、登录态打开/保存/清除/放弃、提交执行/取消、删除执行记录
  - `error`：未处理异常（含 traceback，`category=error`，`level=error`，status=500）
  - `system`：后端启动（含 PID）、启动器重启旧后端/端口被占用、清空日志
- 脱敏：`detail` 里 `password / token / storageState / state / secret / authorization / cookie` 键自动写成 `(masked)`；**不记录请求体**
- 查询：`GET /api/logs?level=&category=&action=（前缀）&q=&from=&to=&page=&pageSize=` → `{total, page, pageSize, items}`；`items[].detail` 已解析为 JSON
- 清空：`DELETE /api/logs`（可选 `?before=ISO时间` 只删更早的）
- 页面：侧边栏「系统日志」——级别/类别/动作/关键字筛选、分页、行展开看 detail JSON、清空（二次确认）
- 启动器事件（`system.restart` 等）由 `backend/launch.py` 直接写 `app_logs`；`backend/server.log` 超过 5MB 自动轮转为 `server.log.1`，`backend/launcher.log` 继续保留
- 代码：`backend/app/applog.py`（记录/队列/清理）、`db.py`（建表/查询/清理）、`main.py`（中间件、异常处理、业务埋点、`/api/logs` 路由）、`elementpick.py`（捕获完成埋点）、`launch.py`（系统事件 + server.log 轮转）、`frontend/src/views/SystemLogs.vue`

## 接口

`GET/POST/PUT/DELETE /api/cases`、`/api/envs`、`/api/scenarios`
`GET /api/logs`、`DELETE /api/logs`（平台运行日志，见上）
`POST /api/cases/{id}/duplicate`、`/api/envs/{id}/duplicate`
`GET /api/runs`、`GET /api/runs/{id}`、`POST /api/runs`（`caseIds` 或 `scenarioId` + `envId`）、`POST /api/runs/{id}/cancel`
`POST /api/recording/start`（`envId`、`name`）、`GET /api/recording/{sid}`、`POST /api/recording/{sid}/stop`
`POST /api/envs/{id}/login-state`、`GET /api/login-state/{sid}`、`POST /api/login-state/{sid}/save`、`DELETE /api/envs/{id}/login-state`

## 已知限制

- 单机单批次串行执行，无并发队列、无定时任务
- 无登录鉴权，只监听 127.0.0.1
- 日志以文本存 DB，trace/截图/视频附件未做
- 服务重启时，进行中的记录会被标记为失败
