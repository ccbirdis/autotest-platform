# Playwright 仓库可复用性分析

> 状态：P0（评分+唯一性校验）与 P1（结构化 selector + 生成器）已实现并验证；P2（信号/断言）待做。

目标：提升我们自建录制器的质量，重点解决「录出来的元素定位不准、回放超时」。
结论：**不引入 Playwright 运行时（它本来就是我们的依赖），而是移植它的四个设计**。

## 已实现（P0 + P1）

- 注入脚本改为「候选生成 + 评分 + 唯一性校验」，最终只存一个结构化 selector：
  `{engine: role|testid|placeholder|label|alt|text|title|css, args, nth?}`
- 评分：testid 1 / data-test* 2 / role+name 100 / placeholder 120 / label 140 / alt 160 / text 180 / title 200 / #id 500 / css 530 / nth +10000 / css 兜底 1e7
- 回放可用性约束：
  - role+name 仅对支持 name-from-content 的角色生成（listitem 等不生成 `get_by_role(name=)`）
  - 文本候选取「最内层匹配元素」，避免容器聚合文本（如整个菜单的 innerText）
  - 候选必须唯一，否则自动加 `nth`；无 name/role 且非可点击的容器点击直接丢弃
- 生成器只做 selector → Python locator 的映射；css 兜底的步骤会带 `# 低置信定位` 注释
- 验证：菜单/页签/输入框/按钮/testid/重名文本 6 步录制 → 生成脚本 → 平台真实回放 **passed 1.1s**

## 一、相关模块清单

| 路径 | 作用 | 我们对它的用法 |
|---|---|---|
| `packages/injected/src/selectorGenerator.ts` (25KB) | 选择器生成 + 评分 + 唯一性校验 | **移植算法（P0）** |
| `packages/isomorphic/locatorGenerators.ts` (32KB) | 语言无关 selector → 各语言 locator 代码 | **移植映射规则（P1）** |
| `packages/isomorphic/codegen/actions.d.ts` | 动作 / 信号模型 | **照抄结构（P2）** |
| `packages/isomorphic/codegen/python.ts` (12KB) | Python/Pytest 代码生成 | 对照我们的生成器（P1/P2） |
| `packages/injected/src/roleUtils.ts` (62KB) | ARIA role / accessible name 计算 | 先近似，暂不全量移植 |
| `packages/injected/src/ariaSnapshot.ts` (20KB) | 区域快照断言 | P3 可选 |
| `packages/playwright-core/src/server/recorder/*` (27KB) | 录制会话、UI 宿主、动作分发 | 不引入（我们已有自己的 UI 通道） |
| `packages/injected/src/recorder/recorder.ts` (65KB) | 页面内录制 UI + 断言菜单 | 仅借鉴交互设计 |

不建议整体引入的原因：recorder 是独立窗口 + 完整前端应用，替换掉我们现有的「页面内面板 + 绑定回传」反而更重；trace 查看直接用 `playwright show-trace` 即可，不必自己写。

## 二、P0：选择器评分 + 唯一性校验（0.5~1 天）

Playwright 的核心不是"用 role 优先"这种口号，而是**给每个候选打惩罚分，再验证唯一性**：

| 候选 | 分值 |
|---|---|
| `data-testid` | 1 |
| 其他 `data-test*` | 2 |
| `role` + name | 100（exact 再 +5） |
| placeholder | 120 |
| label | 140 |
| alt | 160 |
| text | 180 |
| title | 200 |
| `#id` | 500 |
| `role` 无 name | 510 |
| `input[type]` | 520 |
| tag 名 | 530 |
| `nth()` | 10000 |
| 纯 CSS 兜底 | 10000000 |

规则要点（我们目前全都缺）：
1. 每个候选先用 `querySelectorAll` 验证**命中且仅命中 1 个元素**，否则加 `nth` 或上溯父级组合
2. 分两轮：先不用文本的候选，再放开文本候选
3. 目标元素向上找**最近的可交互祖先**（button/select/input/[role=button]），解决"点在 span 上、应落到 button"
4. 高分候选优先，但精确文本比包含文本略罚分（避免强制 exact 反而脆弱）

落地：把我们的 `describe()` 换成 `buildCandidates()`，产出 `[{selector, score}]`，只保留 score 最低且通过唯一性校验的那个；采集阶段就过滤掉"抓整个菜单容器"这类垃圾。

## 三、P1：语言无关 selector + 统一生成器（1~2 天）

Playwright 内部把定位存成字符串（如 `internal:role=button[name="登录"i]`、`internal:testid=[data-testid="x"i]`），再由 `asLocator(lang, selector)` 生成 `page.get_by_role("button", name="登录")`。

改造点：
- 动作 JSON 里存 `selector`（Playwright 语法）+ `candidates`（含 score，供前端展示/自愈）
- 我们的 Python 生成器只做一件事：`selector → python locator 调用`
- 收益：以后要出 JS/TS 版本、要换语法、要做"失败时用次优候选重试"都以这层为准，不用重写录制器

## 四、P2：动作与信号模型（1~2 天）

`actions.d.ts` 里我们缺的部分：

**动作**：`check / uncheck / hover / select / setInputFiles / openPage / closePage / navigate`
（我们只有 click / fill / press）

**信号**（自动生成的上下文代码，比动作更值钱）：
- `popup` → `with page.expect_popup() as info:`（点链接开新标签页）
- `download` → `with page.expect_download() as info:`
- `dialog` → `page.once("dialog", lambda d: d.dismiss())`
- `navigation` → 自动补 `page.goto()` 或 `wait_for_url`

**断言**（录制时右键菜单，Playwright 支持五种）：
| 动作 | 生成代码 |
|---|---|
| assertVisible | `expect(locator).to_be_visible()` |
| assertText | `to_have_text` / `to_contain_text` |
| assertValue | `to_have_value` / `to_be_empty` |
| assertChecked | `to_be_checked` / `not_to_be_checked` |
| assertSnapshot | `to_match_aria_snapshot(...)` |

这套断言是解决"脚本跑通 ≠ 验证了业务结果"的关键，也是我们现在最缺的一环。

## 五、不做的

- `injectedScript.ts`（85KB）：太重，我们只需要其中的 `querySelectorAll` 校验能力
- 完整 `roleUtils.ts`：accessible name 计算复杂；先用 `role 属性 + 可见文本` 近似，自研组件（div 当按钮）退化到 CSS 并标"低置信"
- trace-viewer 前端：直接用 `playwright show-trace` 打开我们保存的 trace.zip
- MCP / agents 目录：与测试平台无关

## 六、许可证

Playwright 是 **Apache-2.0**。
- 只借鉴思路、自己实现（如评分表）：无需声明
- 直接复制/翻译其代码：必须保留版权头，并在项目内附 NOTICE 写明来源与修改
建议：评分表、选择器映射这类小逻辑**自己写**（几十行），避免合规负担；只在确实要整段复用时才 vendor。

## 七、工作量与顺序

| 阶段 | 内容 | 估算 |
|---|---|---|
| P0 | 评分 + 唯一性校验 + 最近可交互祖先 | 0.5~1 天 |
| P1 | selector 中间表示 + 生成器重构 | 1~2 天 |
| P2 | 动作/信号补齐 + 断言录制 | 1~2 天 |
| P3 | aria snapshot 断言、trace 附件 | 2 天+ |

建议先 P0 + P1，能把"录出来不能用"从源头解决；P2 再解决"脚本能跑但没验结果"。
