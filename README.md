# Agent 百宝箱 · Agent Toolbox

一个面向不同 Agent 的资料库，收录可复用的工作方法、经验和工具。内容可以来自开发、学习或日常生活。

## 从这里开始

| 目录 | 内容 |
| --- | --- |
| [skills/](skills/) | 可执行的工作流程，每项以 `SKILL.md` 为入口。 |
| [learning/](learning/README.md) | 经验的记录和复盘方式，以及可公开的[经验收件箱](learning/inbox.md)。 |
| [templates/](templates/) | 可复制的模板，例如[架构决策记录](templates/architecture-decision.md)。 |

## 已有 Skill

| Skill | 适用场景 |
| --- | --- |
| [`jira-issue-delivery`](skills/jira-issue-delivery/SKILL.md) | 按 Jira 单据核对问题、修复代码、验证和交付，按授权回写 Jira。 |

## 换一台电脑使用

克隆仓库后，可以选取需要的 Skill 和模板。

```sh
git clone https://github.com/vayneluo/agent-toolbox.git
cd agent-toolbox
```

以下用 Codex 演示安装。选择一个 Skill，把**整个目录**复制到工具对应的 Skills 目录。项目示例会随目录一起安装。

### Windows PowerShell

```powershell
$skillsDir = Join-Path $HOME '.agents/skills'
$target = Join-Path $skillsDir 'jira-issue-delivery'

if (Test-Path -LiteralPath $target) {
  throw "已安装 $target，请先比较现有版本。"
}
New-Item -ItemType Directory -Force -Path $skillsDir | Out-Null
Copy-Item -LiteralPath './skills/jira-issue-delivery' -Destination $target -Recurse
```

### macOS 和 Linux

```sh
skills_dir="$HOME/.agents/skills"
target="$skills_dir/jira-issue-delivery"

if [ -e "$target" ] || [ -L "$target" ]; then
  printf '已安装 %s，请先比较现有版本。\n' "$target" >&2
else
  mkdir -p "$skills_dir" && cp -R 'skills/jira-issue-delivery' "$target"
fi
```

安装后，在 Codex 里输入 `$jira-issue-delivery`，再附上单据链接、单号或截图。若列表还没刷新，重启 Codex 后再试。使用 Jira 的电脑需要连接有权限的 Jira 账号。

更新时先在仓库执行 `git pull --ff-only`。如果是用复制方式安装，比较本机与仓库版本，保留本机修改后再用仓库里的目录更新。

## 沉淀新的 Skill

在 `skills/` 下用小写字母、数字和连字符命名。一个 Skill 对应一个目录，工作和生活类 Skill 都用这一结构。

```text
skills/
└── <skill-name>/
    ├── SKILL.md
    └── references/    # 有项目专属规则或长资料时再添加
```

- 在 `SKILL.md` 的 `name` 和 `description` 写清名称和触发场景，正文写可执行步骤、关键判断和验收标准。
- 用一个真实请求验证 Skill 能完成预期任务，再把它加入目录表。
- 把分支、发布任务等项目专属配置留在项目文档或 `*.local.md`。库里的示例使用脱敏数据或占位符。

## 共享与贡献

欢迎提交可复用的 Skill、经验、模板或工具。Pull Request 请说明使用场景、依赖和实际验证，示例使用合成数据或占位符。公司代码、内部架构、客户资料和凭据留在原有授权系统。
