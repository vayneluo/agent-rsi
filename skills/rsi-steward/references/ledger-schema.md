# AgentRSI 双层经验账本 Schema 与状态机

`learning/observations.jsonl`（公开事实源）与 `learning/ledger.local.jsonl`（本地私有暂存）共享同一 JSONL 行结构，每行一条无缩进 UTF-8 JSON 对象。

## 字段定义

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | `string` | 是 | 稳定唯一编号，格式 `OBS-YYYYMMDD-NN`（跨公私两层唯一递增）。 |
| `date` | `string` | 是 | 首次观察日期，ISO 格式 `YYYY-MM-DD`。 |
| `category` | `string` | 是 | 归类标签（如 `编码与审查`、`架构决策`、`排障与验证`、`Jira 处理`、`交付输出`、`协作与编排`、`编码与数据`、`编码与验证`、`产品与交互`）。 |
| `signal_type` | `enum` | 是 | 采样信号：`correction` \| `decision` \| `blindspot` \| `ritual`。 |
| `scenario` | `string` | 是 | 脱敏后的触发场景与客观依据，不含项目真名与单号。 |
| `action` | `string` | 是 | 可执行建议动作与明确适用范围。 |
| `status` | `enum` | 是 | 机器状态：`observed` \| `recurring` \| `confirmed` \| `promoted` \| `local_only` \| `archived`。 |
| `status_label` | `string` | 是 | 中文展示标签，与 `status` 一一对应。 |
| `hit_count` | `integer` | 是 | 累计命中次数（首次为 `1`，重现通过 `--bump` 累加）。 |
| `promoted_to` | `string \| null` | 是 | 血缘落点（仓库内相对路径，如 `skills/jira-issue-delivery/SKILL.md` 或 `rules/AGENTS.md`）；未晋升至规则/技能时为 `null`。 |
| `visibility` | `enum` | 是 | `public`（仅 `observations.jsonl`）或 `local`（仅 `ledger.local.jsonl`）。 |
| `target` | `string` | 仅本地 | 建议去向提示（`skill` / `rule` / `inbox` / `local`），晋升公开库时自动移除。 |
| `private_refs` | `string[]` | 仅本地 | 本机排障线索或内部上下文引用，晋升公开库时**强制剥离**。 |
| `last_seen` | `string` | 可选 | 最近一次 `--bump` 日期 `YYYY-MM-DD`，用于 30 天防腐化巡检。 |

## 状态机与标签映射

```text
observed (单次观察, hit_count=1)
  ├── 同模式重现 (--bump) ──▶ recurring (重复观察, hit_count>=2)
  ├── 人工确认入公开账本 ───▶ confirmed (已确认)
  │                              └── 写入规则/技能并记血缘 ──▶ promoted (已沉淀)
  ├── 含项目私有约束 ───────▶ local_only (仅本地，留在 ledger.local.jsonl)
  └── 超 30 天未再命中 ─────▶ archived (已归档)
```

| `status` | `status_label` | 允许所在文件 |
| --- | --- | --- |
| `observed` | `单次观察` | 本地 / 公开历史条目 |
| `recurring` | `重复观察` | 本地 / 公开历史条目 |
| `confirmed` | `已确认` | 公开 `observations.jsonl` |
| `promoted` | `已沉淀` | 公开 `observations.jsonl`（建议填写 `promoted_to`） |
| `local_only` | `仅本地` | 仅 `ledger.local.jsonl` |
| `archived` | `已归档` | 本地 / 公开归档 |

## 脱敏与 Doctor 防泄密基线

晋升公开库前及每次修改公开文件后，`scripts/rsi.py doctor` 强制拦截：

1. Git 跟踪列表中混入 `*.local.*` 文件；
2. 内部工单键模式（排除 `OBS`、`UTF`、`SHA`、`ISO`、`RFC`、`CVE`、`HTTP`、`CSS`、`JDK`、`PEP`、`IEEE`、`ANSI`、`ASCII`、`AES`、`RSA`、`ECDSA`、`TLS`、`WSL`、`API`、`CLI`、`MCP`、`ADR`、`RSI`、`UI`、`L1`、`L2`、`L3` 等技术前缀）；
3. 本机绝对用户路径、私网 IPv4 字面量、内网域名后缀；
4. 密钥、令牌与私钥块；
5. `learning/inbox.md` 或 `site/ledger-data.js` 与 `learning/observations.jsonl` 产生漂移。
