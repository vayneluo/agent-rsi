# 双层结构化经验账本

本目录承载 AgentRSI 的记忆层，用「本地私有暂存 → 人工确认脱敏 → 公开结构化事实源 → 派生视图」把零散经验沉淀为可追溯的工程资产。

## 双层架构与文件分工

| 文件 | 可见性 | 职责 |
| --- | --- | --- |
| `ledger.local.jsonl` | 仅本地（`.gitignore`） | L1 静默暂存未经确认的候选观察，允许携带本机私有上下文引用（`private_refs`）。 |
| [`observations.jsonl`](observations.jsonl) | 公开唯一事实源 | 经用户确认且通过防泄密脱敏校验的结构化台账，记录频次与血缘（`promoted_to`）。 |
| [`inbox.md`](inbox.md) | 公开派生视图 | 由 `python scripts/rsi.py render` 确定性生成，便于人眼阅读与 Git 审阅。 |
| `dashboard.local.html` | 仅本地（`.gitignore`） | 由 `python scripts/rsi.py dashboard` 生成的交互式本地复盘看板。 |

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

1. **通用协作原则** → `rules/AGENTS.md`（保持精简，总字节 < 24 KB）；
2. **项目私有约束** → 目标仓库文档或本地 `*.local.md`（不进入本公开库）；
3. **可执行流程** → `skills/<name>/SKILL.md` 或 `references/`（单个 `SKILL.md` ≤ 120 行）；
4. **方法论观察 / 决策依据** → 保留在 `learning/observations.jsonl` 或目标项目 ADR。

## 常用 CLI 命令

```sh
# 1. 查看公私账本漏斗、技能行数预算与跨 Agent 挂载状态
python scripts/rsi.py status

# 2. 暂存新候选到本地私有账本（或对已有模式累加命中次数）
python scripts/rsi.py add --category "编码与审查" --signal blindspot \
  --scenario "<脱敏场景>" --action "<可执行动作与适用范围>"
python scripts/rsi.py add --bump OBS-20261211-04

# 3. 确认并脱敏晋升至公开账本（自动剥离 private_refs 并执行 render）
python scripts/rsi.py promote OBS-20261211-04 --status promoted --promoted-to rules/AGENTS.md

# 4. 同步派生视图（learning/inbox.md + site/ledger-data.js）并做防泄密体检
python scripts/rsi.py render
python scripts/rsi.py doctor

# 5. 生成本地交互式复盘看板（L2 批量拍板）
python scripts/rsi.py dashboard
```
