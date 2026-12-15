---
name: rsi-steward
description: 负责 AgentRSI 双层经验账本的采样暂存、L1/L2/L3 分级确认复盘、脱敏晋升、四向分流、血缘记录与技能防腐化巡检。在用户调用 /learn、要求复盘经验、沉淀纠偏与盲区，或执行 doctor/status 健康体检时触发。
---

# RSI 经验管家（rsi-steward）

用最小打扰闭环把真实交付中的高信噪比信号沉淀到隔离的个人进化空间 `~/.agent-rsi/`（保持只读引擎仓与业务代码仓 0 污染）。完整字段与状态机见 [references/ledger-schema.md](references/ledger-schema.md)。

## 第一步：高信噪比采样与个人空间暂存（L1）

收尾或复盘时，若当前上下文缺少早期纠偏或决策，可在工具可用时用 `ctx_resume` 恢复线索，再用 `ctx_search({queries:["任务关键词"], scope:"session"})` 定向核对。缺失或失败时按现有证据复盘，不自动扩大到其他会话或工作树。检索命中不算新增观察，同一事件不得重复累计。只提炼已核实的脱敏场景与动作，禁止导入原始记录、修改确认门槛或自动晋升。

1. **信号过滤**：仅在出现 4 类高信噪比信号时记录——`correction`（显式纠偏/立规矩）、`decision`（多方案拍板）、`blindspot`（审查/排障盲区）、`ritual`（重复 ≥2 次的交付仪式）。跳过一次性琐碎操作。
2. **静默写入 `~/.agent-rsi/learning/staged.jsonl`（落盘脱敏但保持直白可读）**：执行期间不中断用户。使用 `rsi.py add` 落盘时，`--scenario` 与 `--action` 须用平实直白的工程语言描述，严禁生造晦涩缩写或伪学术黑话（默认只写 `~/.agent-rsi/`，不触碰引擎仓）：

```sh
python <engine>/scripts/rsi.py add --category "<类别>" --signal <correction|decision|blindspot|ritual> \
  --scenario "<直白脱敏场景>" --action "<大白话可执行动作与适用范围>" \
  --target <rule|skill|local|inbox> [--private-ref "<私有上下文备注>"]

# 已有同类模式再次出现时直接累加 hit_count（observed -> recurring）
python <engine>/scripts/rsi.py add --bump OBS-YYYYMMDD-NN
```

3. **L1 降噪门禁与大白话尾注（对内展示带具体上下文，禁裸露英文枚举）**：
   - **静默暂存不打扰**：`target=inbox` 且 `hit_count == 1` 的单次技术细节观察，仅后台静默暂存，**不在回复末尾输出 L1 尾注**（待 `--bump` 至 `hit_count >= 2` 或用户调用 `/learn` 时集中复盘）。
   - **高价值直白提示**：仅当 `target` 为 `rule / skill / local` 或 `hit_count >= 2` 时，在最终回复末尾附 1~3 行纯文本尾注（禁止触发 OpenUI；聊天展示须结合当轮具体上下文写清前因后果，并将 `target` 译为中文：`rule`→`写入个人全局规矩`、`skill`→`提炼为个人技能`、`local`→`写入当前项目约定`、`inbox`→`记入经验备忘`）：

```text
💡 [RSI 候选] ① 因<当轮具体踩坑或纠偏起因> → 后续<大白话可执行做法>（拟去向：写入个人全局规矩）。回复「沉淀 1」入库，忽略则暂存个人空间。
```

## 第二步：阈值批量复盘与四向分流（L2）

当个人空间待确认 ≥5 条、出现 `hit_count >= 2` 的重复观察，或用户要求「复盘经验」/ `/learn` 时启动批量复盘：

1. 运行 `python <engine>/scripts/rsi.py status` 盘点个人待确认、重复命中与超期条目；条目 ≥5 时可用 `python <engine>/scripts/rsi.py dashboard` 生成 `~/.agent-rsi/learning/dashboard.html`，或按 `openui-workbench` 门禁渲染 `rsi-batch-review.oui`。
2. 逐条输出脱敏预览、命中次数与建议去向，由用户一次性拍板（如回复 `沉淀 1,3; 仅本地 2; 归档 4`）：

| 抽象层级 | 建议去向 | 个人空间落点（默认） | 预算约束 |
| --- | --- | --- | --- |
| 通用协作原则 | 个人规则 | `~/.agent-rsi/rules/personal.md`（同步合并进各端围栏） | 引擎基线 ≤ 24 KB |
| 项目私有约定 | 项目文档 | 目标业务仓库 `AGENTS.md` 或 `*.local.md` | 严禁入公开引擎仓 |
| 可执行工作流 | 个人技能 | `~/.agent-rsi/skills/<name>/SKILL.md`（再执行 `sync`） | `SKILL.md` ≤ 120 行 |
| 观察摘要/决策 | 个人账本/ADR | `~/.agent-rsi/learning/observations.jsonl` / 项目 ADR | 自动脱敏校验 |

## 第三步：个人确认沉淀与维护者上游发布

1. **确认沉淀到个人空间**：`promote` 会自动剥离 `private_refs`、拦截疑似泄密文本，并将结果写入 `~/.agent-rsi/learning/observations.jsonl` 与 `~/.agent-rsi/learning/inbox.md`（保持引擎仓只读）：

```sh
python <engine>/scripts/rsi.py promote OBS-YYYYMMDD-NN --status promoted --promoted-to rules/personal.md
# 仅沉淀到个人收件箱、暂不写入规则或技能时：
python <engine>/scripts/rsi.py promote OBS-YYYYMMDD-NN --status confirmed
# 保留在暂存区或归档偶发条目：
python <engine>/scripts/rsi.py promote OBS-YYYYMMDD-NN --status local_only
python <engine>/scripts/rsi.py promote OBS-YYYYMMDD-NN --status archived
```

2. **维护者显式上游贡献（可选）**：仅当要把通用脱敏经验或个人技能回馈到公开 `agent-rsi` 引擎仓时执行：

```sh
python scripts/rsi.py publish OBS-YYYYMMDD-NN --yes
python scripts/rsi.py render --engine && python scripts/rsi.py doctor
```

## 第四步：防腐化巡检与跨端同源（L3）

1. **归档长尾噪音**：通过 `status` 找出超过 30 天且 `hit_count == 1` 的偶发观察，在复盘时建议 `archived`，防止记忆膨胀。
2. **上下文瘦身**：当任意 `SKILL.md` 超过 120 行或规则接近预算上限时，提议将明细与模板拆入 `references/`，主文件只保留触发条件、核心步骤与硬门禁。
3. **跨端同源与自检**：新增个人规则或技能后执行 `python <engine>/scripts/rsi.py sync --agents auto`；若怀疑挂载分叉或隔离异常，运行 `python <engine>/scripts/rsi.py selftest` 核验 6/6 全通过。
4. **无损升级与多端刷新**：升级只读引擎、清理已下线技能软链并全局刷新全部已接入客户端时，运行 `python <engine>/scripts/rsi.py update`（原子执行 `git pull --ff-only`、多端同步与 6/6 自检，不触碰个人数据与第三方技能）。
