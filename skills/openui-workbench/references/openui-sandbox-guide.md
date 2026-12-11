# OpenUI Lang 1.0 沙盘编写与回执协议指南

本指南服务于 `openui-workbench` 轨道 A（零后端单文件交互拍板沙盘），确保 `.oui` 程序同时兼容 `@openuidev/browser-bundle@0.2` 与 `scripts/rsi.py render-ui` 内置离线引擎。

## 1. OpenUI Lang 1.0 语法要点

- **行式赋值**：每行一条 `name = expression`，支持 `//` 与 `#` 注释；字符串支持双引号或单引号。
- **入口语句**：始终以 `root = Card([...])` 置顶，只从 `root` 可达的节点会被渲染。
- **位置参数**：组件参数按定义顺序传递；尾部可选参数可省略，中间占位传 `null`。列表属性一律用 `[...]`。
- **响应式状态（`$state`）**：以 `$` 开头的变量（如 `$plan = "option_a"`）可双向绑定到 `Select`、`Input` 或在文本拼接表达式（`"当前选择：" + $plan`）中实时更新。
- **常用内置函数**：`@Count(list)`、`@Filter(list, field, op, value)`、`@Sort(list, field, "desc"?)`、`@Each(list, "item", template)`。
- **动作表达式**：
  - `@Set($var, value)`：更新本地状态；
  - `@Reset($var)`：重置状态；
  - `@ToAssistant(message, context?)`：触发决策事件，写入底部「拍板回执栏」；
  - `Action([...])`：按顺序组合多个动作。

## 2. 推荐沙盘组件集（对齐 `openuiChatLibrary` 1.0 Schema）

为保持 30~60 行高可读性并确保 `@openuidev/browser-bundle@0.2`（`openui-bundle.min.js` / `openui-styles.css`）与内置离线 AST 引擎双端一致，**禁止在 `Card` 内嵌套 `Card`，表单控件与按钮一律置于 `Form` / `Buttons` 内**，优先使用以下组件：

| 组件 | 位置参数 | 用途 |
| --- | --- | --- |
| `Card(children)` | `[nodes]` | 顶层容器（不可嵌套） |
| `CardHeader(title, subtitle?)` | `string, string?` | 沙盘标题与背景一句话 |
| `Callout(variant, title, description)` | `"info"\|"warning"\|"success", string, string` | 结论、约束或禁区警示 |
| `Tabs(tabs)` / `TabItem(value, trigger, content)` | `[TabItem(...)]` | 方案对比、页签重组预览 |
| `Table(columns)` / `Col(label, data, type?)` | `[Col(string, [values], string?)]` | 列式契约矩阵、影响范围、候选清单 |
| `Steps(steps)` / `StepsItem(title, details)` | `[StepsItem(...)]` | 实施拓扑或迁移顺序 |
| `TextContent(text, size?)` | `string, string?` | 简洁说明文本（支持 `$var` 拼接） |
| `Form(name, buttons, fields)` | `string, Buttons(...), [FormControl(...)]` | 拍板选项与备注表单容器 |
| `FormControl(label, input, hint?)` | `string, Select\|Input, string?` | 控件标签与校验提示包装 |
| `Select(name, items, placeholder?, rules?, $value?)` | `string, [SelectItem(value, label)], ...` | 拍板选项下拉框（第 4 位为 `rules` 可填 `null`） |
| `Input(name, placeholder?, type?, rules?, $value?)` | `string, ...` | 补充约束或备注输入框 |
| `Buttons(buttons, direction?)` / `Button(label, action, variant?)` | `[Button(string, action, string?)]` | 快捷切换或确认拍板动作栏 |

## 3. `rsi.py render-ui` 校验与双引擎机制

1. **静态预校验**：解析前剥离注释，校验引号与 `()` / `[]` / `{}` 配对，并检查是否存在 `root = ...`（或顶层入口语句），异常直接报错退出。
2. **在线优先 + 离线无缝降级**：
   - 页面尝试从 jsDelivr 加载 `@openuidev/browser-bundle@0.2`，通过 `window.__OpenUI = { React, createRoot, Renderer, openuiChatLibrary }` 挂载并接入 `onAction` / `onStateUpdate`；
   - 若处于离线/内网环境或标准库报未定义组件，自动切换至内置零依赖 OpenUI Lang AST 引擎渲染同一份 `.oui` 源码，页面右上角始终保留「查看 .oui 源码」切换按钮。
3. **主题自适应**：样式表优先读取 Orca 内联主题变量（`--background`、`--foreground`、`--card`、`--border`、`--primary`、`--radius`），在独立浏览器中自动适配明暗配色。

## 4. 拍板回执协议（Decision Receipt Bar）

用户操作页签、下拉框、输入框或点击 `@ToAssistant` 按钮时，底部回执栏实时拼接一行标准中文口令：

```text
拍板回执：<沙盘标题> | 方案=方案A（同源透传）; 范围=排除未定稿分区; 备注=先落前端后补单测
```

点击「复制回执口令」后直接粘贴回 Agent 对话，即可作为明确决策授权进入实施阶段，不依赖任何后端回调通道。
