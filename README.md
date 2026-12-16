# <img src="site/logo.svg" width="32" height="32" align="absmiddle" alt="AgentRSI" /> AgentRSI

让你的编码 Agent 越用越懂你的工作方式。把日常协作中的纠偏、方案取舍、审查盲区与固定工作流，沉淀在本机独立的个人进化空间 `~/.agent-rsi/` 中，并自动同步给本机所有已接入的编码 Agent（Antigravity、Codex、Claude Code、Cursor 等）共享使用。

官网与交互式安装台：[`https://vayneluo.github.io/agent-rsi/`](https://vayneluo.github.io/agent-rsi/)（源码位于 [`site/`](site/)，本地打开 `site/index.html` 同样可用）。

## 方式一（推荐）：一句指令交给你的 Agent 全自动安装与自检

复制下面这段话直接发给你正在使用的任意编码 Agent，它会自动拉取只读引擎、初始化隔离的 `~/.agent-rsi/` 个人空间、完成客户端挂载与 6 项端到端冒烟自检，并向你输出验收报告与首次上手指引：

```text
请帮我全自动安装并自检 AgentRSI：先将 https://github.com/vayneluo/agent-rsi.git 克隆或更新到 ~/.agent-rsi/engine，阅读其中的 INSTALL.md 并按步骤完成隔离个人空间 ~/.agent-rsi 初始化、当前客户端接入以及 `selftest` 端到端自检（如遇环境问题请自行修复直至 6/6 通过且引擎仓保持干净），最后按模板给我输出《安装验收报告》和首次使用指引。
```

完整 Agent 执行手册见 [`INSTALL.md`](INSTALL.md)。

## 目录隔离机制（不污染任何代码仓库）

AgentRSI v2.2 将「随官方升级的只读引擎」与「仅属于你的个人数据」彻底物理分离：

| 目录 | 读写属性 | 存放内容 | 升级与隐私边界 |
| --- | --- | --- | --- |
| `~/.agent-rsi/engine/`（或任意克隆目录） | **只读引擎仓** | 官方基础协作规矩、CLI 工具、交互沙盘模板与内置通用技能 | 日常使用 0 改动，`git status` 永远干净，随时 `git pull --ff-only` 无冲突升级 |
| `~/.agent-rsi/` | **独立个人进化空间** | `rules/personal.md`（个人偏好）、`skills/`（专属技能）、`learning/`（日常暂存与已确认经验）、`sandboxes/`（交互沙盘） | 仅留本机，绝不污染业务仓库或引擎仓库；可选关联你自己的私有 Git 仓库跨机同步 |

## 方式二：命令行一键安装与自检

```sh
git clone https://github.com/vayneluo/agent-rsi.git ~/.agent-rsi/engine
```

```powershell
# Windows PowerShell（自动使用目录联接 Junction，无需管理员权限）
~/.agent-rsi/engine/scripts/install.ps1 -DryRun
~/.agent-rsi/engine/scripts/install.ps1
```

```sh
# macOS / Linux
~/.agent-rsi/engine/scripts/install.sh --dry-run
~/.agent-rsi/engine/scripts/install.sh
```

也可以直接调用零第三方依赖的 Python 3.10+ CLI（支持 `--agents auto|auto,<target>|all|agy,codex,claude,cursor` 与 `--rsi-home <dir>`）：

```sh
python ~/.agent-rsi/engine/scripts/rsi.py bootstrap --dry-run
python ~/.agent-rsi/engine/scripts/rsi.py bootstrap
python ~/.agent-rsi/engine/scripts/rsi.py selftest
python ~/.agent-rsi/engine/scripts/rsi.py status

# 日后一键无损升级只读引擎、清理已下线技能软链、全局同步全部客户端并跑 6/6 自检
python ~/.agent-rsi/engine/scripts/rsi.py update
```

## v2.2 可选接入 Context Mode

[Context Mode Engine](https://contextmode.ai/docs/engine/how-it-works) 在本机管理工作记忆，负责大输出检索和会话恢复。AgentRSI 负责提炼经验、人工确认和跨端同步。默认安装保持零第三方依赖，不连接 Gateway。

**从 v2.1 升级只需照常执行 `update`。** 首次升到 v2.2 后，如检测到尚未接入的支持客户端，会给出一条安装命令。确认后执行即可，无需重装 AgentRSI。忽略提示不会安装，后续更新也不会反复询问。

```sh
# 已安装 AgentRSI 时，先预览，再为指定客户端启用官方 MCP 和 Hooks
python ~/.agent-rsi/engine/scripts/rsi.py integration install context-mode --agents codex --dry-run
python ~/.agent-rsi/engine/scripts/rsi.py integration install context-mode --agents codex
python ~/.agent-rsi/engine/scripts/rsi.py integration status --check --agents codex
```

首次安装可以给 `bootstrap` 加 `--with-context-mode`。启用会按需全局安装官方 CLI，配置选定客户端并信任插件 Hooks。本地会话记录可能包含提示词、命令和工具输出。支持范围、诊断和回退见 [安装手册](INSTALL.md#context-mode)。

## 内置技能与核心能力

| 目录 / 技能 | 说明 |
| --- | --- |
| [`rules/AGENTS.md`](rules/AGENTS.md) | 跨 Agent 协作总规矩：先澄清再动手、无损数据演进、低打扰经验闭环与受控交互沙盘门禁。 |
| [`skills/ask-agent-rsi/`](skills/ask-agent-rsi/SKILL.md) | 全景总管家与多技能协同导航：解答 AgentRSI 用法，盘点并协调当前项目技能、个人技能与官方底座能力（每次升级自动同步能力目录）。 |
| [`skills/rsi-console/`](skills/rsi-console/SKILL.md) | 本地可视化控制台与聊天内联快照：可视化查看引擎运行态势、多客户端挂载拓扑、`~/.agent-rsi` 个人文件与历史沙盘、经验血缘图谱及预算水位，支持网页批阅与在线编辑个人偏好。 |
| [`skills/rsi-steward/`](skills/rsi-steward/SKILL.md) | 日常经验采样暂存、定期批量复盘、自动防泄密校验、归档与跨端同源巡检。 |
| [`skills/openui-workbench/`](skills/openui-workbench/SKILL.md) | 零后端 OpenUI 交互拍板沙盘编译器，将复杂方案对比或页面改版编译为带回执栏的单文件 HTML。 |
| [`skills/jira-issue-delivery/`](skills/jira-issue-delivery/SKILL.md) | 工单多模态核对、关联前置单排查、隔离工作树实现、独立代码审查与发布核对协同。 |
| [`skills/design-director/`](skills/design-director/SKILL.md) | 系统化前端 UI 设计与视觉 QA 工作流：内置 12 套风格预设，按模块自动定调、先写 Design Brief 与 Design Tokens，再按改动规模执行截图视觉验收闭环。 |
| [`templates/`](templates/) | 架构决策模板与 3 套零后端 OpenUI Lang 交互沙盘模板（`templates/openui/*.oui`）。 |

## 日常个人空间命令（只读写 `~/.agent-rsi/`）

以下日常命令均只写入 `~/.agent-rsi/`，绝不触碰只读引擎仓库：

```sh
# 查看个人空间漏斗、个人技能与引擎预算、跨客户端挂载状态
python ~/.agent-rsi/engine/scripts/rsi.py status

# 盘点当前业务项目技能、个人空间扩展与官方底座的三层全景能力目录（支持 --json）
python ~/.agent-rsi/engine/scripts/rsi.py catalog --project .

# 暂存新候选到 ~/.agent-rsi/learning/staged.jsonl（或对已有模式累加命中次数）
python ~/.agent-rsi/engine/scripts/rsi.py add --category "编码与审查" --signal blindspot \
  --scenario "<脱敏场景>" --action "<建议动作与适用范围>"
python ~/.agent-rsi/engine/scripts/rsi.py add --bump OBS-20261211-04

# 经确认并脱敏后沉淀到 ~/.agent-rsi/learning/observations.jsonl（自动更新个人 inbox.md）
python ~/.agent-rsi/engine/scripts/rsi.py promote OBS-20261211-04 --status confirmed

# 启动本地可视化控制台（后台自托管监听 127.0.0.1 并打开浏览器，或用 --snapshot / --orca 导出静态快照）
python ~/.agent-rsi/engine/scripts/rsi.py console --project . --detach
python ~/.agent-rsi/engine/scripts/rsi.py console --snapshot --project .

# 生成个人交互复盘看板（~/.agent-rsi/learning/dashboard.html）
python ~/.agent-rsi/engine/scripts/rsi.py dashboard

# 编译离线交互拍板沙盘（默认输出到 ~/.agent-rsi/sandboxes/<name>.html，支持 --orca）
python ~/.agent-rsi/engine/scripts/rsi.py render-ui architecture-tradeoff.oui --title "架构拍板台"

# 修改 ~/.agent-rsi/rules/personal.md 或新增个人技能后，同步到所有已接入客户端
python ~/.agent-rsi/engine/scripts/rsi.py sync --agents auto

# 一键无损升级只读引擎、安全清理已下线技能软链并全局刷新全部已接入客户端
python ~/.agent-rsi/engine/scripts/rsi.py update
```

## 维护者与上游贡献命令

如需把 `~/.agent-rsi/` 中已确认脱敏的通用经验或个人技能主动贡献回公开的 `agent-rsi` 引擎仓库，使用显式维护命令：

```sh
# 将个人空间中已确认脱敏的 OBS-ID 或个人技能上游发布到引擎仓（强制防泄密校验 + 自动重渲染）
python scripts/rsi.py publish OBS-20261211-04 --yes
python scripts/rsi.py publish my-workflow --yes

# 重新渲染引擎公开视图（learning/inbox.md、site/ledger-data.js 与 engine-catalog.md）并执行全仓防泄密与预算体检
python scripts/rsi.py render --engine
python scripts/rsi.py doctor
python -m unittest discover -s tests -v
```

如果 Fork 本仓库自建公开工具箱，可运行 `python scripts/rsi.py init-fork --yes` 重置示例台账为初始占位行。提交 PR 前请确认 `python scripts/rsi.py doctor` 输出 0 错误、0 告警，公司代码、内部单号、内网地址与密钥凭据请留在个人本机或授权系统中。
