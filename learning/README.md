# 双层结构化经验账本

AgentRSI 采用「只读开源引擎仓 + 独立个人进化空间 `~/.agent-rsi/`」的双根隔离模型：日常经验采样、复盘与交互看板默认全部落在 `~/.agent-rsi/learning/`，绝不污染引擎仓库或任何业务代码仓；仅当维护者显式执行 `publish` 时，才将已脱敏的通用经验沉淀回本目录的公开台账。

## 目录与文件分工

| 位置 | 可见性 | 职责 |
| --- | --- | --- |
| `~/.agent-rsi/learning/staged.jsonl` | 仅本机个人空间 | L1 静默暂存未经确认的候选观察，允许携带私有排障线索（`private_refs`）。 |
| `~/.agent-rsi/learning/observations.jsonl` | 个人已确认台账 | 经用户确认并通过防泄密校验的个人经验事实源；`inbox.md` 与 `dashboard.html` 为派生视图。 |
| `learning/observations.jsonl`（本仓库） | 开源公开事实源 | 引擎仓自带的公开脱敏经验基准，维护者通过 `rsi.py publish` 显式上游更新。 |
| [`inbox.md`](inbox.md)（本仓库） | 开源派生视图 | 由 `python scripts/rsi.py render --engine` 确定性生成，同时同步更新 `site/ledger-data.js`。 |

## 采样类别与信号类型

| 类别 | 值得记录的内容 |
| --- | --- |
| 编码与审查 / 编码与数据 / 编码与验证 | 复用边界、无损数据演进、跨端契约白名单、样式与回归验证。 |
| 架构决策 | 触发问题、备选方案、取舍理由、代价与复议条件（完整版用[架构决策模板](../templates/architecture-decision.md)存于项目）。 |
| 排障与验证 | 首查证据、复现路径、分页/异步状态、多工作树隔离与重试恢复。 |
| Jira 处理 / 交付输出 / 协作与编排 | 关联单交叉核验、冲突拓扑编排、独立审查、交付五要素与发版边界。 |
| 产品与交互 / 其他流程 | 交互紧凑度、版本历史还原及日常可重复流程。 |

每条记录同时标注高信噪比信号类型：`correction`（显式纠偏）、`decision`（多方案拍板）、`blindspot`（审查/排障盲区）、`ritual`（重复交付仪式）。完整字段规范见 [`skills/rsi-steward/references/ledger-schema.md`](../skills/rsi-steward/references/ledger-schema.md)。

## 四向分流与血缘追踪

经验确认后按抽象层级分流，并在 `promoted_to` 字段记录落点以追踪血缘：

1. **个人通用偏好** → `~/.agent-rsi/rules/personal.md`（同步合并进各客户端围栏，不污染引擎仓）；
2. **项目私有约束** → 目标业务仓库文档或本地 `*.local.md`；
3. **可执行流程** → `~/.agent-rsi/skills/<name>/SKILL.md`（个人技能），或维护者 `publish` 至引擎仓 `skills/`（`SKILL.md` ≤ 120 行）；
4. **方法论观察 / 决策依据** → 保留在 `~/.agent-rsi/learning/observations.jsonl` 或目标项目 ADR。

## 常用 CLI 命令

```sh
# 1. 查看个人空间漏斗、引擎预算与跨 Agent 挂载状态
python scripts/rsi.py status

# 2. 日常暂存与累加命中（只写入 ~/.agent-rsi/learning/staged.jsonl）
python scripts/rsi.py add --category "编码与审查" --signal blindspot \
  --scenario "<脱敏场景>" --action "<可执行动作与适用范围>"
python scripts/rsi.py add --bump OBS-20261211-04

# 3. 确认并沉淀到个人台账（写入 ~/.agent-rsi/learning/observations.jsonl 并渲染个人 inbox.md）
python scripts/rsi.py promote OBS-20261211-04 --status confirmed

# 4. 生成个人交互式复盘看板（~/.agent-rsi/learning/dashboard.html）
python scripts/rsi.py dashboard

# 5. 维护者显式上游贡献至公开引擎仓 + 重渲染引擎视图 + 防泄密体检
python scripts/rsi.py publish OBS-20261211-04 --yes
python scripts/rsi.py render --engine && python scripts/rsi.py doctor
```
