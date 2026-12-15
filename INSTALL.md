# AgentRSI 全自动安装与自检执行手册（Agent Runbook）

本手册供任意编码 Agent 自主阅读并按顺序执行。全程不得修改用户的业务代码仓库；所有个人习惯、经验与扩展均隔离写入 `~/.agent-rsi/`。

## Step 1 — 准备只读引擎目录并检查运行环境

1. **确定引擎目录 `<engine>`**：
   - 若用户已在本地 `agent-rsi` 目录内或指定了引擎路径，直接将其作为 `<engine>`；
   - 否则默认使用 `~/.agent-rsi/engine`：
     - 若目录不存在：`git clone https://github.com/vayneluo/agent-rsi.git ~/.agent-rsi/engine`
     - 若目录已存在：`git -C ~/.agent-rsi/engine pull --ff-only`
2. **检查 Python 3.10+ 可用性**（记下可用命令 `<py>`）：
   - Windows 依次测试：`python --version`、`py -3 --version`、`python3 --version`；
   - macOS / Linux 依次测试：`python3 --version`、`python --version`。
   - 若未安装 Python 3.10+，向用户说明安装方式后暂停，不跳过后续步骤。

## Step 2 — 初始化隔离个人空间并装配客户端

1. **先预览预计操作**（零写入）：
   ```sh
   <py> <engine>/scripts/rsi.py bootstrap --dry-run
   ```
2. **执行隔离空间初始化与客户端挂载**：
   - 默认自动探测本机已安装客户端：`<py> <engine>/scripts/rsi.py bootstrap`
   - 若用户指定当前主用客户端（`agy` / `codex` / `claude` / `cursor`），推荐执行 `<py> <engine>/scripts/rsi.py bootstrap --agents auto,<target>`：在确保挂载当前客户端的同时，自动探测并连通本机其他已安装 Agent，实现一次安装、跨项目跨客户端全局共享（也可仅传 `--agents <target>` 或 `all`）。
   - **其他客户端补充装配**：若当前运行在 Windsurf、Cline、Gemini CLI、TraeWork、Kiro、Qoder、OpenCode、WorkBuddy、GitHub Copilot、Qwen Code 等客户端，在执行完 `bootstrap`（完成 `~/.agent-rsi` 与共享 `~/.agents/skills` 初始化）后，按客户端约定补充挂载：

| 客户端类型 | 技能目录挂载 | 协作规则引用（保留用户原有规则） |
| --- | --- | --- |
| Antigravity / Codex / Claude Code / Cursor | 已由 `bootstrap` 自动完成 | 已自动写入托管围栏 |
| 支持 `~/.agents/skills` 的客户端（OpenCode / Gemini CLI / Windsurf 等） | 复用 `~/.agents/skills`，必要时链接 `<engine>/skills/*` 与 `~/.agent-rsi/skills/*` | 在全局规则中引用 `<engine>/rules/AGENTS.md` 与 `~/.agent-rsi/rules/personal.md` |
| 其他带独立技能/指令目录的客户端（Cline / Kiro / Qoder / TraeWork / Copilot 等） | 将 `<engine>/skills/*` 与 `~/.agent-rsi/skills/*` 链接到该客户端技能目录 | 以围栏块追加引用 `<engine>/rules/AGENTS.md` 与 `~/.agent-rsi/rules/personal.md` |

## Step 3 — 全自动端到端冒烟自检与故障自愈

1. **执行 6 项非破坏性自检**：
   ```sh
   <py> <engine>/scripts/rsi.py selftest
   ```
2. **常见异常自愈速查**：
   - **Windows `python` 指向应用商店空壳**：改用 `py -3` 或显式定位真实 Python 3.10+ 可执行路径后重跑。
   - **检测到旧路径分叉软链（`agent_mounts` 报错）**：执行 `<py> <engine>/scripts/rsi.py sync --agents auto` 自动将旧软链重新指向当前 `<engine>` 与 `~/.agent-rsi/skills/`。
   - **目标技能目录存在非软链同名文件夹**：绝不静默删除；先将其重命名备份为 `<name>.bak`，再执行 `sync`。
   - **个人空间误设在引擎目录内（`isolation_boundary` 报错）**：清除错误环境变量 `AGENT_RSI_HOME`，改用默认的 `~/.agent-rsi` 并重新运行 `bootstrap`。
   - **引擎仓库出现未预期改动**：核查是否误把草稿或日志写入 `<engine>`，清理后确认只读引擎零污染。
3. **硬通过门禁**：必须同时满足以下两项，方可进入 Step 4：
   - 终端输出 `SELFTEST PASS (6/6)` 且退出码为 `0`；
   - 运行 `git -C <engine> status --short` 确认只读引擎目录干净无污染。

## Context Mode

仅在用户选择时启用[本地 Engine](https://contextmode.ai/docs/engine/install)。需要 Node.js ≥ 24.15、npm，Windows 还需 Git for Windows。普通安装、同步和升级不会自动启用或更新它。

**老用户升级**沿用 `python ~/.agent-rsi/engine/scripts/rsi.py update`。首次从低于 v2.2 的版本升级且自检通过后，仅对检测到并尚未配置的目标显示安装命令。交互终端出现询问时，回车跳过，输入 `y` 安装。旧版启动器捕获输出时直接显示命令，不等待输入。`--json` 返回 `contextModeOffer`（无提示时为 `null`），Agent 须先向用户说明目标、Hooks 与本地记录，得到明确同意后才安装。`--dry-run` 不消耗提示机会。跳过后仍可随时单独安装。

```sh
# 首次装配，按需去掉 --dry-run
python ~/.agent-rsi/engine/scripts/rsi.py bootstrap --agents codex,claude --with-context-mode --dry-run

# 单独为 Claude Code 接入
python ~/.agent-rsi/engine/scripts/rsi.py integration install context-mode --agents claude
python ~/.agent-rsi/engine/scripts/rsi.py integration status --check --agents claude --json
```

- PowerShell 和 Shell 安装脚本分别支持 `-WithContextMode` 与 `--with-context-mode`。默认在自动识别的目标中选择 Codex 和 Claude Code，其他客户端沿用原生流程。指定 `--agents` 可缩小范围。预览不下载、不执行外部命令。
- 安装复用 PATH 上的 CLI，缺失时执行 `npm install -g context-mode@2.2.20`。随后执行官方 `setup --agents <目标> --yes`，配置 MCP、技能和 Hooks，包括 Codex Hook 信任。重启客户端后在新会话检查 `/ctx-doctor`，用 `/ctx-stats` 查看节省量。插件已有且工作正常时可直接使用。
- `integration status`、`catalog` 和控制台只检查 CLI 与用户级配置，可能看不到项目局部插件。显式加 `--check` 才调用官方诊断，不自动修复。`hook-seen` 警告表示尚未观测到调用，实际调用一次工具再检查。单独报告集成结果，核心自检 6/6 不代表插件在线。
- 安装失败返回非零退出码，已完成的核心挂载仍可用。修复环境后可单独重试。卸载前核对官方备份与影响范围，按[客户端卸载说明](https://github.com/mksglu/context-mode/tree/main/docs/install)操作，避免覆盖后续配置。
- [本地数据](https://contextmode.ai/docs/engine/privacy)可能包含提示词、命令、编辑和工具输出，同仓库的 worktree 共享数据库。复盘限定当前会话，禁止搬运原始数据。AgentRSI 不解析或同步该数据库，不配置托管 Gateway。

## 后续升级与日常边界说明

- **一键原子升级引擎**：日后用户说「更新 AgentRSI」时，执行单条原子命令 `<py> <engine>/scripts/rsi.py update`（自动完成只读引擎 `git pull --ff-only`、新版 CLI 自更新重载、多端规则与技能同步、安全清理已下线失效技能软链与 6/6 端到端自检），不会影响 `~/.agent-rsi/` 中的任何个人习惯、经验与专属技能，也绝不误删第三方技能。
- **零仓库污染原则**：日常 `add`、`promote`、`console`、`dashboard`、`render-ui` 均自动限制在 `~/.agent-rsi/` 内读写，绝不修改引擎仓或用户的业务代码仓库。

## Step 4 — 输出《AgentRSI 安装验收报告与首次使用指引》

自检全部通过后，严格按以下清爽模板向用户汇报，不堆砌内部实现术语：

```markdown
### AgentRSI 安装验收报告

- **开源引擎目录（只读）**：`<engine>`（状态：干净，后续可随时无冲突升级）
- **个人进化空间（读写）**：`~/.agent-rsi/`（日常经验、偏好与个人技能独立存放，不污染任何代码仓库）
- **已接通客户端与自检**：已接入 `<client-list>` · 端到端冒烟自检 **6/6 全部通过**

### 首次使用指引

1. **平时照常对话**：开发过程中不会弹窗打断；任务结束若末尾出现一行经验留存提示，觉得值得记就回一句「沉淀 1」（自动存入 `~/.agent-rsi`），忙就忽略。
2. **可视化查看状态与资产**：随时说「打开 RSI 看板」，在本地网页直观浏览引擎状态、个人文件、历史沙盘与经验演进。
3. **定期整理经验**：随时对我说「复盘经验」，集中查看近期积累的习惯并决定保留、提炼为技能或归档。
4. **复杂方案先看交互沙盘**：遇到多套方案权衡或复杂页面改版时，对我说「出个交互沙盘」，点选确认边界后再开始写代码。
5. **随时问用法与协同项目技能**：遇到用法疑问、想盘点当前可用技能或协调项目技能与个人/官方技能时，直接问「AgentRSI 怎么用」或「盘点当前可用技能」即可唤醒内置总管家（`ask-agent-rsi`）。
6. **立即生效方式**：**新开一个对话窗口**，刚装好的协作规矩与技能即刻生效；以后想升级时直接对我说「更新 AgentRSI」或运行 `<py> <engine>/scripts/rsi.py update` 即可。
```
