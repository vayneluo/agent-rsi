# Agent Toolbox（AgentRSI）仓库自举约定

本仓库是公开的个人 Agent 自进化工具箱，修改本仓库任何文件时遵循以下约束：

1. **行文风格**
   - 保持克制、直接、高信息密度的中文技术表达，避免空泛套话与冗余铺陈。
   - 所有文本文件使用无 BOM 的 UTF-8 编码与统一换行符。

2. **公私彻底隔离**
   - 严禁内部工单号、公司项目/分支真名、内网地址、私网 IP、本机绝对路径或任何密钥凭据进入公开跟踪文件。
   - 仅限本机或私有项目的约定、草稿与本地账本一律写入被 `.gitignore` 忽略的 `*.local.*` 文件（如 `learning/ledger.local.jsonl`、`*.local.md`、`*.local.html`）。

3. **单一事实源与零告警校验**
   - 公开经验以 `learning/observations.jsonl` 为唯一事实源，不手工直接改写派生文件。
   - 修改引擎仓公开经验账本、技能或规则后，必须执行：
     - `python scripts/rsi.py render --engine`：同步生成 `learning/inbox.md` 与 `site/ledger-data.js`；
     - `python scripts/rsi.py doctor`：确认 0 泄密、0 漂移、规则字节与 `SKILL.md` 行数预算合规。
   - 公共技能 `skills/*/SKILL.md` 软上限 120 行，超限时将长参考材料拆入同目录 `references/`。
