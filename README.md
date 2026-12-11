# AgentRSI · Agent Toolbox 2.0

一个面向多编码 Agent（Antigravity / Codex / Claude Code / Cursor 等）的个人自我进化与经验沉淀微系统。把日常交付中的显式纠偏、多方案取舍、审查盲区与重复仪式，经脱敏体检后沉淀为所有 Agent 共享的规则、技能与结构化台账。

官网预览与交互式装配台：[`https://vayneluo.github.io/agent-toolbox/`](https://vayneluo.github.io/agent-toolbox/)（源码位于 [`site/`](site/)，本地直接打开 `site/index.html` 同样可用）。

## 五层微内核目录

| 目录 | 定位与职责 | 公私与预算约束 |
| --- | --- | --- |
| [`rules/`](rules/AGENTS.md) | 跨 Agent 协作总规矩：澄清门禁、无损数据演进、L1/L2/L3 RSI 协议、90/10 OpenUI 门禁。 | 总字节 ≤ 24 KB；私有规则放 `rules/*.local.md` |
| [`learning/`](learning/README.md) | 双层结构化经验账本：本地暂存 `ledger.local.jsonl` → 公开唯一事实源 [`observations.jsonl`](learning/observations.jsonl) → 自动生成 [`inbox.md`](learning/inbox.md)。 | `*.local.*` 由 `.gitignore` 严格隔离 |
| [`skills/`](skills/) | 可执行工作流，每项以 `SKILL.md` 为入口，长参考按需放 `references/`。 | 单个 `SKILL.md` 软上限 ≤ 120 行 |
| [`templates/`](templates/) | 架构决策模板（[`architecture-decision.md`](templates/architecture-decision.md)）与 3 套零后端 OpenUI Lang 沙盘模板（`templates/openui/*.oui`）。 | 脱敏占位数据，草稿存 `*.local.*` |
| [`scripts/`](scripts/rsi.py) | 零第三方依赖 Python 3.10+ CLI 与一键安装包装器，覆盖记账、脱敏体检、离线沙盘编译与跨端同步。 | 全量 `unittest` 覆盖（[`tests/test_rsi.py`](tests/test_rsi.py)） |
| [`site/`](site/index.html) | AgentRSI 官网：12 客户端装配台、五层架构浏览器、飞轮模拟、OpenUI 实时沙盘与动态台账。 | `site/ledger-data.js` 由 `rsi.py render` 生成 |

## 内置 Skill

| Skill | 适用场景 |
| --- | --- |
| [`rsi-steward`](skills/rsi-steward/SKILL.md) | 高信噪比经验采样、L1 尾注、L2 批量复盘与四向分流、脱敏晋升血缘记录及 L3 防腐化巡检。 |
| [`openui-workbench`](skills/openui-workbench/SKILL.md) | 执行 90/10 受控生成式 UI 门禁，将 `.oui` 编译为带拍板回执栏的单文件交互沙盘；生产级全栈需求路由至全局 `openui`。 |
| [`jira-issue-delivery`](skills/jira-issue-delivery/SKILL.md) | Jira 交付 2.0：多模态读单与关联单交叉核验、隔离 worktree、文件冲突拓扑编排、无损数据实现、100% 独立审查与五要素交付。 |

## 快速安装与跨 Agent 装配

克隆仓库后，推荐用同源链接挂载到本机 Agent——拉取 `git pull --ff-only` 后所有 Agent 实时共用同一份规则与技能，避免多克隆分叉（split-brain）：

```sh
git clone https://github.com/vayneluo/agent-toolbox.git
cd agent-toolbox
```

### 一键同源挂载（先预览再执行）

```powershell
# Windows PowerShell（自动使用 Junction，无需管理员权限）
.\scripts\install.ps1 -DryRun
.\scripts\install.ps1 -Agents all
```

```sh
# macOS / Linux
./scripts/install.sh --dry-run
./scripts/install.sh --agents all
```

也可直接按需调用核心 CLI（支持 `agy,codex,claude,cursor` 任意子集，仅用围栏注释 `<!-- agent-toolbox:begin -->` 合并规则，100% 保留你原有的私有规则）：

```sh
python scripts/rsi.py sync --agents agy,codex,claude --dry-run
python scripts/rsi.py sync --agents agy,codex,claude
```

### 各客户端原生插件安装

- **Antigravity (`agy`)**：`agy plugin install https://github.com/vayneluo/agent-toolbox`
- **Codex**：`python scripts/rsi.py sync --agents codex`（仓库已内置 `.codex-plugin/plugin.json` 与 `.agents/skills.json`）
- **Claude Code**：`claude plugin marketplace add vayneluo/agent-toolbox` 后安装 `agent-toolbox`（内置 `.claude-plugin/plugin.json`）
- **Cursor**：`python scripts/rsi.py sync --agents cursor`（内置 `.cursor-plugin/plugin.json`，挂载至 `~/.cursor/plugins/local/agent-toolbox`）

> 手动链接原理：只需将 `skills/<name>` 软链或目录联接（Windows `New-Item -ItemType Junction` / POSIX `ln -s`）到目标客户端的 Skills 目录，并引用 `rules/AGENTS.md`。

## 日常 RSI 飞轮命令

```sh
# 查看公私账本漏斗、SKILL.md 行数预算与跨 Agent 挂载/分叉诊断
python scripts/rsi.py status

# L1 暂存新候选到本地私有账本（或对已有模式累加命中次数）
python scripts/rsi.py add --category "编码与审查" --signal blindspot \
  --scenario "<脱敏场景>" --action "<建议动作与适用范围>"
python scripts/rsi.py add --bump OBS-20261211-04

# L2 生成本地交互式复盘看板（learning/dashboard.local.html）
python scripts/rsi.py dashboard

# 经确认脱敏后晋升至公开台账并记录血缘（自动剥离 private_refs 并刷新派生视图）
python scripts/rsi.py promote OBS-20261211-04 --status promoted --promoted-to rules/AGENTS.md

# 将 .oui 编译为离线可用的单文件 OpenUI 交互拍板沙盘（支持 --orca 内联模式）
python scripts/rsi.py render-ui templates/openui/architecture-tradeoff.oui --title "架构拍板台"

# 同步派生视图（learning/inbox.md + site/ledger-data.js）并执行防泄密与预算体检
python scripts/rsi.py render
python scripts/rsi.py doctor
```

## Fork 自建个人 RSI

如果你想基于这套方法论搭建自己的个人 AgentRSI 工具箱：

```sh
git clone https://github.com/<your-username>/agent-toolbox.git
cd agent-toolbox
python scripts/rsi.py init-fork --yes
python scripts/rsi.py sync --agents all
python scripts/rsi.py doctor
```

`init-fork --yes` 会清空作者个人观察记录（保留一条 `OBS-0001` 起始示例）、清理本地临时账本并重渲染 `learning/inbox.md` 与 `site/ledger-data.js`。

## 共享与贡献

欢迎提交可复用的 Skill、脱敏经验、OpenUI 模板或 CLI 改进。提交前请运行 `python scripts/rsi.py render`、`python scripts/rsi.py doctor` 与 `python -m unittest discover -s tests -v`，确保 0 泄密告警且示例全部使用合成占位数据。公司代码、内部单号、客户资料与凭据请留在原有授权系统。
