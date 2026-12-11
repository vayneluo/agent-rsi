---
name: openui-workbench
description: 执行 AgentRSI 的 90/10 受控生成式 UI 门禁，针对高复杂度架构权衡、多页签 UI 重构对齐与 L2/L3 经验复盘，生成零后端 OpenUI Lang 交互拍板沙盘；遇到生产级全栈生成式 UI 开发时路由至全局 openui 技能。
---

# 受控 OpenUI 拍板沙盘（openui-workbench）

只在高复杂度决策与结构对齐场景启用生成式 UI，把交互式沙盘收敛成一句可复制的「拍板回执」。语法规范与回执协议见 [references/openui-sandbox-guide.md](references/openui-sandbox-guide.md)。

## 一、90/10 克制门禁（先过门禁再动手）

默认 90% 的日常交互直出精炼纯文本，绝不为炫技生成界面：

- **四不用（直接纯文本回复）**：
  1. 单点明确任务（预估改动核心文件 <5 个且无多方案分歧）；
  2. 日常 L1 经验尾注；
  3. Git 分支、提交号、发版模块、SQL、命令清单等纯可复制信息；
  4. Worker 编码实施与审查修复中途。
- **三才用（满足任一条或用户明确点名时触发）**：
  1. **多方案架构拍板**：≥2 套备选架构方案多维权衡，或预估影响 ≥5 个核心生产文件、含复杂状态机与多接口串联；
  2. **编码前 UI 结构沙盘**：多页签重组、复杂表单显隐切换与存量字段无损透传边界的交互对齐；
  3. **集中经验复盘看板**：L2/L3 批量经验候选裁决或技能健康/血缘盘点。
- **三保险（保底与熔断）**：
  1. 临界场景先出纯文本结论，末尾最多附半句「如需交互沙盘核对细节可回 `看沙盘`」；
  2. 每次生成 OpenUI 时，聊天正文**必须同时保留 ≤10 行纯文本核心结论与推荐项**作为保底；
  3. 用户回复 `纯文本` 或 `关 UI` 时，当前会话立即熔断关闭全部 UI 生成。

## 二、双轨路由（按目标选择执行轨道）

### 轨道 A：零后端交互拍板沙盘（`.oui` → 单文件 HTML）

适用于需求对齐、架构评审与经验复盘，无需启动后端或安装 npm 依赖：

1. **选用模板起草 `.oui`**：参考 `templates/openui/` 下的对应模板，编写 30~60 行紧凑的 OpenUI Lang 1.0 程序（首行以 `root = Card([...])` 开头，仅放决策关键维度，不堆砌整段代码）：
   - 架构权衡：`templates/openui/architecture-tradeoff.oui`
   - 多页签/表单重构：`templates/openui/ui-refactor-sandbox.oui`
   - L2/L3 批量经验复盘：`templates/openui/rsi-batch-review.oui`
2. **编译为单文件交互 HTML**（草稿保存为 `*.local.oui` / `*.local.html` 或系统临时目录，绝不污染公开跟踪文件）：

```sh
# 在 Orca 会话内联展示（写入 $ORCA_CHAT_SCRATCH_DIR 并输出 ::orca-visual 标签）：
python scripts/rsi.py render-ui <draft.local.oui> --title "<沙盘标题>" --orca

# 独立浏览器打开（写入被 gitignore 的本地 HTML）：
python scripts/rsi.py render-ui <draft.local.oui> --title "<沙盘标题>" --out learning/sandbox.local.html
```

3. **运行时韧性与拍板回执**：
   - 生成的单文件 HTML 优先加载 `@openuidev/browser-bundle@0.2`（暴露 `window.__OpenUI = { React, createRoot, Renderer, openuiChatLibrary }`）渲染标准组件；
   - 若离线、内网受限或存在自定义结构组件，自动无感回退至内置零依赖 OpenUI Lang AST 交互引擎，保证任何环境下 100% 可渲染、可切换页签与可编辑选项；
   - 页面底部固定**拍板回执栏（Decision Receipt Bar）**，将用户切换的页签、下拉选项、确认按钮与备注实时汇总为一行口令，点击「复制回执口令」粘贴回聊天即可闭环拍板。
4. **Orca 内联呈现**：在支持内联可视化的 Orca 会话中，使用 `render-ui --orca` 输出的标记嵌入正文，并紧跟 ≤10 行纯文本核心摘要：
   `::orca-visual{file="<name>.html" title="<title>"}`

### 轨道 B：生产级全栈生成式 UI 开发

当用户需求是要构建**真实产品应用**而非临时对齐沙盘时，直接转交全局 `openui` 技能（或通过 `npx @openuidev/cli@latest` 脚手架初始化），不强塞进单文件沙盘：

- React / Vue / Svelte / Angular Web 应用或 SwiftUI / Jetpack Compose 原生端；
- 基于 `OpenUIClient` / `defineDashboard` 的实时数据看板；
- Slack / Microsoft Teams / Discord / Telegram / WhatsApp 交互卡片通道；
- OpenUI Gateway / Autofix / BYOK 模型接入与生产部署。
