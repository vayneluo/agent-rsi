---
name: ask-agent-rsi
description: AgentRSI 全景总管家与多技能协同导航：解答 AgentRSI 使用方法、命令与口令、目录隔离与升级问题，盘点并协调当前业务项目技能、个人进化空间技能与官方内置技能的组合调用。在用户询问如何使用 AgentRSI、盘点可用技能、不确定该加载哪个技能、请求协调多技能工作流或调用 ask-agent-rsi 时触发。
---

# AgentRSI 全景总管家（ask-agent-rsi）

纵观 AgentRSI 全局的只读导航与多技能编排总管家：回答使用疑问、盘点三层可用能力并协调业务项目技能与 AgentRSI 协同工作。日常个人规则、经验与专属技能写入统一委派至 `~/.agent-rsi/`，保持只读引擎仓与业务代码仓零污染。

官方最新技能、规则、交互沙盘模板与 CLI 速查见随引擎自动同步的 [references/engine-catalog.md](references/engine-catalog.md)。

## 第一步：拉取三层全景能力雷达（先查实况再回答）

1. **优先实时扫描**：在终端运行只读全景目录命令（支持 `--json` 输出结构化数据）：

```sh
python <engine>/scripts/rsi.py catalog --project <当前项目根目录>
```

2. **无终端兜底扫描**：直接读取 [references/engine-catalog.md](references/engine-catalog.md) 与 `~/.agent-rsi/catalog.md`，并检查当前项目根目录下的 `AGENTS.md`、`CLAUDE.md`、`GEMINI.md`、`.cursorrules`、`*.local.md` 以及 `.agents/skills/`、`.claude/skills/`、`.cursor/skills/`、`.gemini/skills/`、`skills/`。
3. **三层优先级裁决规则**（同名技能或冲突约束严格按此顺序生效）：

| 优先级 | 来源层级 | 定位与覆盖规则 |
| --- | --- | --- |
| **Tier 1（最高优）** | 当前业务项目规范与项目内技能 | 锁定当前仓库的领域模型、代码风格、构建、测试与审查约定，同名技能优先于个人与官方底座。 |
| **Tier 2（次高优）** | 个人进化空间 `~/.agent-rsi/` | 跨项目复用的个人偏好（`rules/personal.md`）与专属技能（`skills/`），同名技能自动覆盖官方底座。 |
| **Tier 3（通用兜底）** | 官方只读引擎底座 `<engine>` | 随 `update` 升级的通用方法论技能、规则基线与离线交互拍板沙盘模板。 |

### 可选上下文引擎

- 用 `catalog` 的 `contextMode` 查看本机 CLI 和用户级配置。以当前会话实际暴露的工具为准，不凭配置断言在线。用户要求诊断时运行 `python <engine>/scripts/rsi.py integration status --check --agents codex`（Claude Code 用 `claude`），仅插件安装可用 `/ctx-doctor`，统计用 `/ctx-stats`。
- 用户明确选择接入时，用 `integration install context-mode --agents codex --dry-run` 预览，再去掉预览参数安装。只对选定客户端执行。日常盘点、同步和升级不代装。
- 大量命令输出用 `ctx_execute` 或 `ctx_batch` 汇总；允许本地留存且需反复查询的资料用 `ctx_index`，通过 `ctx_search` 查找片段。先核对来源和工作树，必要时回看原文。无结果时用原生搜索复核。

## 第二步：按用户诉求分流导航与多技能协同编排

### 1. 用法答疑与上手导航

结合 `catalog` 查到的本机真实已接入客户端、个人空间待确认/已沉淀条数与生效技能列表，用直白语言解答：
- **日常记经验**：开发途中零打断，任务末尾出现候选提示时回复「沉淀 1」即可写入 `~/.agent-rsi/`（CLI：`rsi.py add` / `rsi.py promote`）。
- **可视化控制台检视与操作**：随时说「打开 RSI 看板」或「可视化查看引擎状态与积累文件」，在本地浏览器直观查看运行态势、多端挂载拓扑、`~/.agent-rsi/` 文件与历史沙盘，并在线批阅经验与编辑个人规则（CLI：`rsi.py console --detach` / `--snapshot`）。
- **批量复盘与提炼**：随时说「复盘经验」或 `/learn`，查看待确认候选并决定保留、写入 `rules/personal.md`、提炼为个人技能或归档（CLI：`rsi.py status` / `rsi.py dashboard`）。
- **交互拍板沙盘**：遇多方案权衡或复杂改版时说「出个交互沙盘」，离线编译单文件 HTML 点选确认后复制回执（CLI：`rsi.py render-ui <template.oui>`）。
- **新建个人技能与跨机同步**：专属技能落在 `~/.agent-rsi/skills/<name>/SKILL.md` 后运行 `sync` 全端生效；`~/.agent-rsi/` 可关联私有 Git 仓库跨电脑同步（`engine/` 与 `catalog.md` 已默认忽略）。

每次答疑同时给出**自然语言口令（可直接对 Agent 说的话）**与**可选 CLI 命令**双轨指引。

### 2. 跨层技能协同编排（核心职责）

当用户面对具体研发任务，或询问如何把当前项目技能与 AgentRSI 结合使用时，基于 `catalog` 实况输出清晰的技能调用链并按序执行：

1. **项目层技能与规范先行**：先加载当前项目内的编码规范、领域建模、构建测试或代码审查技能，锁定业务仓库边界。
2. **工单核对与多单隔离交付**：涉及需求/缺陷单号、待办截图、关联前置单排查、隔离 worktree 实现与独立审查闭环 → 协同 `jira-issue-delivery`。
3. **高复杂度决策与页面改版对齐**：涉及 ≥2 套架构方案权衡、跨模块大改，或多页签显隐与存量字段兼容边界 → 按门禁协同 `openui-workbench` 编译交互拍板沙盘。
4. **前端页面/组件设计与视觉 QA**：涉及页面新建、样式重构、组件视觉打磨或风格定调 → 协同 `design-director`（先写 Design Brief 与 Tokens，再按需跑截图视觉验收）。
5. **经验沉淀与个人技能提炼**：任务收尾发现可复用纠偏、排障盲区，或要把高频项目流程提炼为个人技能 → 协同 `rsi-steward` 完成采样、复盘与脱敏入库。
6. **可视化状态检视与资产浏览**：用户要求打开 RSI 看板、查看引擎挂载状态或浏览积累的文件与经验血缘 → 协同 `rsi-console`（CLI：`rsi.py console`）。

### 3. 升级、同步与健康自愈

- **一键原子升级（引擎与本目录同步进化）**：用户说「更新 AgentRSI」或运行 `python <engine>/scripts/rsi.py update`（自动拉取新版引擎、刷新 `~/.agent-rsi/catalog.md`、同步全部已接入客户端、安全清理失效软链并跑端到端自检）。
- **升级可选接入**：仅当升级输出包含 Context Mode 安装提示或 JSON 的 `contextModeOffer` 非空时，告知用户目标客户端、Hook 信任和本机会话记录，询问是否安装。只有用户明确选择才调用上述安装流程；未选或拒绝时到此结束，核心升级结果独立报告。
- **修改个人规则或新增个人技能后全端同步**：`python <engine>/scripts/rsi.py sync --agents auto`。
- **排查挂载冲突或环境异常**：运行 `python <engine>/scripts/rsi.py selftest`，并按 `<engine>/INSTALL.md` 自愈步骤修复。

## 第三步：总管家输出规范

1. **先给结论与推荐调用链**：直接说明应先加载哪些项目/个人/官方技能及执行顺序，不背诵内部计数黑话或底层文件细节。
2. **以实测雷达为准**：严格依据 `catalog` 返回结果作答，不凭空编造未安装的技能、未挂载的客户端或不存在的子命令。
3. **恪守读写隔离边界**：总管家本身只读不改项目代码仓与只读引擎仓；所有个人习惯、经验台账与专属技能变更均委派落入 `~/.agent-rsi/`。
