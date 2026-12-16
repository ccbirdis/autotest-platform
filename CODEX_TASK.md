# autotest-platform · 录制→生成→执行 链路优化（给 Codex）

## 项目位置

- 要修改的项目：`D:\Test\autotest-platform`
- 技术栈：Python FastAPI + SQLite；Vue 3 + Vite + Element Plus

## 本次范围：只做第 1 步

文档末尾列了 3 步，**这次只实现第 1 步**。做完停下来报告，不要自作主张做第 2、3 步。

---

## 背景（为什么要做第 1 步）

当前链路是"一杆到底"：录制器把采集到的动作直接拼成 pytest 文本脚本
（`backend/app/recording.py:209` 的 `_generate`），原始动作结构从不落盘。

这导致：脚本是黑盒文本，无法加断言、无法复用、失败无法定位到步骤。

参考两个项目的共同做法——在"录制"和"生成"之间插入一层**结构化步骤数据**：
- `ui-regression-recorder-skill`：raw → clean → helpers，`raw/` 原始录制永不覆盖
- `WrightTest`：`playwright codegen` 输出 `.ts` → 正则解析成 `Step[]` → 步骤编辑器确认后再执行

第 1 步就把这层地基补上：**录制结束后，把原始动作数组保存成 JSON，落盘并入库，前端可见。**

---

## 第 1 步任务：录制原始动作结构化落盘

### 要改的文件与现状

- `backend/app/recording.py`
  - `:167-171` `_on_action` 把动作追加到 `session["actions"]`（内存）
  - `:208-210` `_serve` 结束时调 `_generate` 生成脚本文本
  - `:219-234` `start()` 初始化 session，`actions` 目前只是内存数组
  - `:237-261` `get()` / `stop()` 返回给前端的结果
- `backend/app/db.py`
  - `:9-30` SCHEMA，`cases` 表目前有 `code` / `file` 字段，没有原始动作字段
  - `:83-109` 历史库迁移写法（`ALTER TABLE` 兼容）
- `backend/app/main.py`
  - `:50-118` 用例 CRUD 接口
- `frontend/src/components/CaseEditor.vue`
  - `:74-135` 录制按钮与录制中弹窗，`:184-203` 脚本回填

### 具体要求

1. **数据层**：给 `cases` 表增加一列 `rawActions TEXT`（存 JSON 数组），
   按 `db.py:83-109` 的既有写法做迁移，保证旧库升级不报错。
2. **录制层**：录制结束（`stop()` 和超时结束两条路径都要覆盖）时，
   把 `session["actions"]` 原数组序列化，与生成的脚本一起返回：
   `get()` / `stop()` 的返回里增加 `rawActions` 字段。原始数据**不做清洗、不覆盖**（参考 skill 的 raw 原则）。
3. **保存层**：用例保存接口把 `rawActions` 一起写入 `cases`；读取接口返回该字段。
4. **前端**：`CaseEditor.vue` 在脚本区旁边加一个只读的"原始步骤"折叠面板，
   展示录制动作列表（动作类型 + 目标 selector + 值即可），让用户能核对录制了什么。

### 验收标准

- 录一条用例并保存，重新打开后能看到"原始步骤"列表，条数与录制时一致；
- 数据库 `cases.rawActions` 是合法 JSON 数组；
- 旧的 `cases.code` 脚本生成与执行行为完全不变（本次不动 `_generate` 的执行逻辑）；
- 不新增第三方依赖，不改执行器 `runner.py`。

### 明确不做

- 不加断言、不改选择器策略、不碰 `recorder_js.py`；
- 不做步骤级执行结果、不做 trace；
- 不换数据库、不加队列、不加鉴权。

---

## 后续步骤（本次不要做，仅记录方向）

**第 2 步 · 生成环节**：从 `rawActions` 生成脚本，并支持在步骤上配置断言
（`to_have_text` / `to_be_visible`），生成 `expect(...)`。参考 WrightTest StepEditor 的动作分组与
skill 的 Clean Recording（去试错动作、稳定选择器）。

**第 3 步 · 执行环节**：执行时逐步回传状态到 `runs`，失败时立即截图，
报告页展示步骤级结果。参考 WrightTest worker 的 `stepResults` 与 candidate fallback。

---

## 给 Codex 的启动指令

```
cd /d/Test/autotest-platform
codex exec "请阅读 CODEX_TASK.md，只实现第 1 步：录制原始动作结构化落盘。
修改前先确认相关文件当前内容，完成后说明改了哪些文件，并验证用例保存/读取与原有录制行为未被破坏。"
```
