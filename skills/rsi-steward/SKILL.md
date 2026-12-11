---
name: rsi-steward
description: 负责 AgentRSI 双层经验账本的采样暂存、L1/L2/L3 分级确认复盘、脱敏晋升、四向分流、血缘记录与技能防腐化巡检。在用户调用 /learn、要求复盘经验、沉淀纠偏与盲区，或执行 doctor/status 健康体检时触发。
---

# RSI 经验管家（rsi-steward）

用最小打扰闭环把真实交付中的高信噪比信号转化为可复用规则与技能。所有公开写入必须先经用户确认并通过防泄密校验。完整字段与状态机见 [references/ledger-schema.md](references/ledger-schema.md)。

## 第一步：高信噪比采样与本地暂存（L1）

1. **信号过滤**：仅在出现 4 类高信噪比信号时记录——`correction`（显式纠偏/立规矩）、`decision`（多方案拍板）、`blindspot`（审查/排障盲区）、`ritual`（重复 ≥2 次的交付仪式）。跳过一次性琐碎操作。
2. **静默写入本地账本**：执行期间不中断用户。将新候选写入被 `.gitignore` 忽略的 `learning/ledger.local.jsonl`，或对已有重复模式累加命中次数：

```sh
python scripts/rsi.py add --category "<类别>" --signal <correction|decision|blindspot|ritual> \
  --scenario "<脱敏场景摘要>" --action "<可执行动作与适用范围>" \
  --target <skill|rule|inbox|local> [--private-ref "<私有备注>"]

# 已有同类模式再次出现时直接累加 hit_count（observed -> recurring）
python scripts/rsi.py add --bump OBS-YYYYMMDD-NN
```

3. **L1 尾声轻提示**：仅在最终回复末尾附 1~3 行编号纯文本尾注，禁止为日常 L1 触发 OpenUI：

```text
💡 [RSI 候选] ① <一句话抽象经验>（建议去向：skill/rule/inbox/local）。回复「沉淀 1」入库，忽略则暂存本地账本。
```

## 第二步：阈值批量复盘与四向分流（L2）

当本地待确认 ≥5 条、出现 `hit_count >= 2` 的重复观察，或用户要求「复盘经验」/ `/learn` 时启动批量复盘：

1. 运行 `python scripts/rsi.py status` 盘点本地待确认、重复命中与超期条目；条目 ≥5 时可用 `python scripts/rsi.py dashboard` 生成本地交互复盘板，或按 `openui-workbench` 门禁渲染 `templates/openui/rsi-batch-review.oui`。
2. 逐条输出脱敏预览、命中次数与建议去向，由用户一次性拍板（如回复 `沉淀 1,3; 仅本地 2; 归档 4`）：

| 抽象层级 | 建议去向 | 落点示例 | 预算约束 |
| --- | --- | --- | --- |
| 通用协作原则 | 公共规则 | `rules/AGENTS.md` | 总字节 ≤ 24 KB |
| 项目私有约定 | 本地/项目文档 | 目标项目 `AGENTS.md` 或 `*.local.md` | 严禁入公开库 |
| 可执行工作流 | 公共技能 | `skills/<name>/SKILL.md` 或 `references/` | `SKILL.md` ≤ 120 行 |
| 观察摘要/决策 | 公开账本/ADR | `learning/observations.jsonl` / 项目 ADR | 100% 脱敏 |

## 第三步：脱敏晋升、血缘追踪与防泄密体检

1. **严格脱敏**：确认 `scenario` 与 `action` 不含内部单号、公司/分支真名、内网域名、私网 IP、本机绝对路径或任何密钥。`promote` 会自动剥离 `private_refs` 并拦截疑似泄密文本。
2. **按需更新目标文件**：若去向为规则或技能，先完成对应文件改动，再写入血缘路径 `promoted_to`：

```sh
python scripts/rsi.py promote OBS-YYYYMMDD-NN --status promoted --promoted-to skills/<name>/SKILL.md
# 仅沉淀到公开收件箱、暂不写入规则或技能时：
python scripts/rsi.py promote OBS-YYYYMMDD-NN --status confirmed
# 保留为本机私有或归档偶发条目：
python scripts/rsi.py promote OBS-YYYYMMDD-NN --status local_only
python scripts/rsi.py promote OBS-YYYYMMDD-NN --status archived
```

3. **同步派生视图并零告警体检**：`promote` 会自动执行 `render` 刷新 `learning/inbox.md` 与 `site/ledger-data.js`。手工编辑公开台账后须补跑校验：

```sh
python scripts/rsi.py render && python scripts/rsi.py doctor
```

## 第四步：防腐化巡检（L3）

1. **归档长尾噪音**：通过 `python scripts/rsi.py status` 找出超过 30 天且 `hit_count == 1` 的偶发观察，在复盘时建议 `archived`，防止记忆膨胀。
2. **上下文瘦身**：当任意 `skills/*/SKILL.md` 超过 120 行或 `rules/AGENTS.md` 接近预算上限时，提议将明细表格、排查清单与案例模板拆入 `references/`，主文件只保留触发条件、核心步骤与硬门禁。
3. **跨端同源检查**：检查 `status` 中的多 Agent 挂载诊断，若发现不同本地克隆导致的分叉链接（split-brain），提醒用户执行 `python scripts/rsi.py sync` 收敛。
