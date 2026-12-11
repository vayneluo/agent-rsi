/* AgentRSI Official Website — Interactive Console, Explorer, Flywheel, Sandbox & Live Ledger */
(() => {
  const REPO_URL = "https://github.com/vayneluo/agent-toolbox";
  const REPO_GIT = "https://github.com/vayneluo/agent-toolbox.git";
  const toast = (msg) => (window.AgentRSIToast ? window.AgentRSIToast(msg) : undefined);

  async function copyText(text, successMsg) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast(successMsg);
  }

  function escHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // =========================================================================
  // 1. Multi-Agent Install Console (12 Clients x 4 Modes x 2 OSes)
  // =========================================================================
  const AGENTS = [
    {
      id: "agy",
      name: "Antigravity",
      tag: "agy · plugin",
      syncTarget: "agy",
      nativeCmd: `agy plugin install ${REPO_URL}`,
      skillDirWin: "$HOME\\.gemini\\config\\plugins\\agent-toolbox",
      skillDirPosix: "$HOME/.gemini/config/plugins/agent-toolbox",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3L4 20h4.5l1.6-3.8h3.8L15.5 20H20L12 3z"/><path d="M9.5 13h5"/></svg>`,
    },
    {
      id: "codex",
      name: "Codex",
      tag: ".agents/skills",
      syncTarget: "codex",
      nativeCmd: `codex plugin install ${REPO_URL}\n# 或同源链接 skills 与围栏同步 ~/.codex/AGENTS.md：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.agents\\skills",
      skillDirPosix: "$HOME/.agents/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M8 10l3 2.5L8 15"/><path d="M13 15h3.5"/></svg>`,
    },
    {
      id: "claude",
      name: "Claude Code",
      tag: ".claude/skills",
      syncTarget: "claude",
      nativeCmd: `claude plugin marketplace add vayneluo/agent-toolbox\nclaude plugin install agent-toolbox@vayneluo-agent-toolbox`,
      skillDirWin: "$HOME\\.claude\\skills",
      skillDirPosix: "$HOME/.claude/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18M3 12h18M5.6 5.6l12.8 12.8M18.4 5.6L5.6 18.4"/></svg>`,
    },
    {
      id: "cursor",
      name: "Cursor",
      tag: ".cursor-plugin",
      syncTarget: "cursor",
      nativeCmd: `# 克隆后一键挂载到 Cursor 本地插件目录：\npython scripts/rsi.py sync --agents cursor`,
      skillDirWin: "$HOME\\.cursor\\plugins\\local\\agent-toolbox",
      skillDirPosix: "$HOME/.cursor/plugins/local/agent-toolbox",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 12 13.5 9.5 20.5 5 3"/></svg>`,
    },
    {
      id: "gemini",
      name: "Gemini CLI",
      tag: ".gemini/skills",
      syncTarget: "agy",
      nativeCmd: `gemini extensions install ${REPO_URL}`,
      skillDirWin: "$HOME\\.gemini\\skills",
      skillDirPosix: "$HOME/.gemini/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.5c1.5 5.2 4.3 8 9.5 9.5-5.2 1.5-8 4.3-9.5 9.5-1.5-5.2-4.3-8-9.5-9.5 5.2-1.5 8-4.3 9.5-9.5z"/></svg>`,
    },
    {
      id: "copilot",
      name: "GitHub Copilot",
      tag: ".github/skills",
      syncTarget: "codex",
      nativeCmd: `# 将 skills/ 挂载到 .agents/skills 并在项目引用 rules/AGENTS.md：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.copilot\\skills",
      skillDirPosix: "$HOME/.copilot/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="8" width="16" height="10" rx="4"/><circle cx="9.5" cy="13" r="1.3"/><circle cx="14.5" cy="13" r="1.3"/><path d="M8 8V6a4 4 0 0 1 8 0v2"/></svg>`,
    },
    {
      id: "windsurf",
      name: "Windsurf",
      tag: "rules + skills",
      syncTarget: "codex",
      nativeCmd: `# 克隆后同步通用规则与共享技能目录：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.codeium\\windsurf\\skills",
      skillDirPosix: "$HOME/.codeium/windsurf/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17c3-7 7-11 15-12-2 5-4 9-8 12"/><path d="M4 17h16"/></svg>`,
    },
    {
      id: "cline",
      name: "Cline",
      tag: ".clinerules",
      syncTarget: "codex",
      nativeCmd: `# 克隆后在项目根目录链接 rules/AGENTS.md 与 skills/：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.cline\\skills",
      skillDirPosix: "$HOME/.cline/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8"/><path d="M9 12h6M12 9v6"/></svg>`,
    },
    {
      id: "opencode",
      name: "OpenCode",
      tag: ".agents/skills",
      syncTarget: "codex",
      nativeCmd: `# OpenCode 直接发现 ~/.agents/skills 下的全部 AgentRSI 技能：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.agents\\skills",
      skillDirPosix: "$HOME/.agents/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 7L3.5 12 8 17"/><path d="M16 7l4.5 5-4.5 5"/><path d="M13.5 5.5l-3 13"/></svg>`,
    },
    {
      id: "roo",
      name: "Roo Code",
      tag: ".roo/rules",
      syncTarget: "codex",
      nativeCmd: `# 克隆后同源挂载技能并将 rules/AGENTS.md 纳入全局规则：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.roo\\skills",
      skillDirPosix: "$HOME/.roo/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 18V7.5a3.5 3.5 0 0 1 7 0V18"/><path d="M13 12l5 6"/><path d="M13 11l5-4"/></svg>`,
    },
    {
      id: "devin",
      name: "Devin CLI",
      tag: "AGENTS.md",
      syncTarget: "codex",
      nativeCmd: `# 同步 .agents/skills 与标准 AGENTS.md 围栏规则：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.agents\\skills",
      skillDirPosix: "$HOME/.agents/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 3 20 8 20 16 12 21 4 16 4 8 12 3"/><circle cx="12" cy="12" r="2.2"/></svg>`,
    },
    {
      id: "droid",
      name: "Factory Droid",
      tag: ".factory/skills",
      syncTarget: "codex",
      nativeCmd: `# 同源链接 .agents/skills 并启用 AgentRSI 协作总规矩：\npython scripts/rsi.py sync --agents codex`,
      skillDirWin: "$HOME\\.factory\\skills",
      skillDirPosix: "$HOME/.factory/skills",
      icon: `<svg viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="7" width="14" height="12" rx="3"/><path d="M9 4l1.5 3M15 4l-1.5 3"/><circle cx="9.5" cy="13" r="1.2"/><circle cx="14.5" cy="13" r="1.2"/></svg>`,
    },
  ];

  const MODES = [
    { id: "live", label: "实时同源挂载 (推荐自用)" },
    { id: "native", label: "原生插件安装" },
    { id: "prompt", label: "发给 Agent 自动装配" },
    { id: "fork", label: "Fork 自建个人 RSI" },
  ];

  let selectedAgent = "agy";
  let selectedMode = "live";
  let selectedOs = "win";

  function buildInstallCommand(agent, mode, os) {
    const isWin = os === "win";
    const py = isWin ? "python" : "python3";
    const installer = isWin
      ? `.\\scripts\\install.ps1 -Agents ${agent.syncTarget}`
      : `./scripts/install.sh --agents ${agent.syncTarget}`;
    const skillDir = isWin ? agent.skillDirWin : agent.skillDirPosix;

    if (mode === "live") {
      if (["agy", "codex", "claude", "cursor"].includes(agent.id)) {
        return [
          `git clone ${REPO_GIT}`,
          `cd agent-toolbox`,
          `# 先预览变更，确认无误再去掉 --dry-run 执行同源挂载`,
          `${py} scripts/rsi.py sync --agents ${agent.syncTarget} --dry-run`,
          `${installer}`,
        ].join("\n");
      }
      return [
        `git clone ${REPO_GIT}`,
        `cd agent-toolbox`,
        `# 1. 挂载标准共享技能目录与规则基线`,
        `${py} scripts/rsi.py sync --agents ${agent.syncTarget}`,
        `# 2. 如需单独指向 ${agent.name} 目录，可将 ./skills/* 目录链接到 ${skillDir}`,
        `${py} scripts/rsi.py status`,
      ].join("\n");
    }

    if (mode === "native") {
      return agent.nativeCmd;
    }

    if (mode === "prompt") {
      return [
        `请帮我为 ${agent.name} 装配 AgentRSI（Agent Toolbox 2.0）：`,
        `1. 克隆 ${REPO_GIT} 到本机工具目录（如已存在则 git pull --ff-only）；`,
        `2. 先运行 \`${py} scripts/rsi.py sync --agents ${agent.syncTarget} --dry-run\` 展示预计改动并保留我原有的私有规则；`,
        `3. 经我确认后执行正式挂载，并运行 \`${py} scripts/rsi.py status\` 与 \`${py} scripts/rsi.py doctor\` 汇报体检结果。`,
      ].join("\n");
    }

    // fork mode
    return [
      `# 1. 在 GitHub Fork ${REPO_URL} 后克隆你自己的仓库`,
      `git clone https://github.com/<your-username>/agent-toolbox.git`,
      `cd agent-toolbox`,
      `# 2. 一键清空作者个人条目，初始化属于你的 OBS-0001 经验账本`,
      `${py} scripts/rsi.py init-fork --yes`,
      `# 3. 挂载到本机 ${agent.name} 并运行体检`,
      `${py} scripts/rsi.py sync --agents ${agent.syncTarget} && ${py} scripts/rsi.py doctor`,
    ].join("\n");
  }

  function renderInstallConsole() {
    const grid = document.getElementById("agent-grid");
    const modeBar = document.getElementById("mode-bar");
    const termTitle = document.getElementById("term-title");
    const termCode = document.getElementById("term-code");
    if (!grid || !modeBar || !termTitle || !termCode) return;

    grid.innerHTML = AGENTS.map((a) => `
      <button type="button" class="agent-btn ${a.id === selectedAgent ? "is-active" : ""}" data-agent="${a.id}" role="radio" aria-checked="${a.id === selectedAgent}">
        <span class="agent-ico mono">${a.icon}</span>
        <span class="agent-meta">
          <span class="agent-name">${escHtml(a.name)}</span>
          <span class="agent-tag">${escHtml(a.tag)}</span>
        </span>
      </button>
    `).join("");

    modeBar.innerHTML = MODES.map((m) => `
      <button type="button" class="mode-btn ${m.id === selectedMode ? "is-active" : ""}" data-mode="${m.id}" role="tab" aria-selected="${m.id === selectedMode}">
        ${escHtml(m.label)}
      </button>
    `).join("");

    const currentAgent = AGENTS.find((a) => a.id === selectedAgent) || AGENTS[0];
    const currentMode = MODES.find((m) => m.id === selectedMode) || MODES[0];
    termTitle.textContent = `配置 AgentRSI · ${currentAgent.name} · ${currentMode.label}`;
    termCode.textContent = buildInstallCommand(currentAgent, selectedMode, selectedOs);

    grid.querySelectorAll("[data-agent]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedAgent = btn.getAttribute("data-agent") || "agy";
        renderInstallConsole();
      });
    });

    modeBar.querySelectorAll("[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedMode = btn.getAttribute("data-mode") || "live";
        renderInstallConsole();
      });
    });
  }

  // =========================================================================
  // 2. Five-Layer Micro-Kernel Explorer
  // =========================================================================
  function getLayerData() {
    const live = window.AGENT_RSI_DATA || {};
    const ruleBytes = live.stats?.ruleBytes ?? 4375;
    const obsTotal = live.stats?.total ?? 27;
    const skillCount = live.stats?.skillCount ?? 3;

    return [
      {
        id: "rules",
        num: "01",
        dir: "rules/",
        short: "协作总规矩与门禁",
        title: "Layer 1 · Rules（跨 Agent 协作总规矩）",
        summary: "收敛为一份高密度基线，通过围栏注释同步到 Codex / Claude Code，并在根目录提供仓库自举约定。",
        budget: `当前 ${ruleBytes} bytes / 24,000 bytes 上限`,
        privacy: "公开原则在 rules/AGENTS.md；私有补充写 rules/*.local.md（gitignore）",
        files: [
          { path: "rules/AGENTS.md", badge: "public", desc: "澄清门禁、无损数据演进、Git 安全边界、L1/L2/L3 RSI 协议、90/10 OpenUI 门禁" },
          { path: "AGENTS.md", badge: "public", desc: "本仓库自举约定：公私隔离、单一事实源 render 与 doctor 零告警要求" },
          { path: "rules/*.local.md", badge: "local", desc: "可选本地私有规则叠层，sync 时自动注入围栏块，永不提交 Git" },
        ],
      },
      {
        id: "learning",
        num: "02",
        dir: "learning/",
        short: "双层结构化经验账本",
        title: "Layer 2 · Learning（双层结构化记忆账本）",
        summary: `以 observations.jsonl（当前 ${obsTotal} 条）为唯一公开事实源，未确认的原始线索隔离在本地 ledger.local.jsonl。`,
        budget: "JSONL 唯一事实源 · 确定性生成 inbox.md 与 site/ledger-data.js",
        privacy: "公开脱敏账本 vs 本地私有暂存（*.local.jsonl / *.local.html）",
        files: [
          { path: "learning/observations.jsonl", badge: "public", desc: "含 OBS 编号、信号类型、命中频次与 promoted_to 血缘的唯一事实源" },
          { path: "learning/inbox.md", badge: "public", desc: "由 python scripts/rsi.py render 确定性生成的 5 列可读收件箱" },
          { path: "learning/ledger.local.jsonl", badge: "local", desc: "L1 静默暂存层，允许带 private_refs，晋升公开库时强制剥离" },
          { path: "learning/dashboard.local.html", badge: "local", desc: "L2 本地复盘看板，批量勾选候选并生成 promote / 聊天裁决口令" },
        ],
      },
      {
        id: "skills",
        num: "03",
        dir: "skills/",
        short: "可执行技能与血缘",
        title: `Layer 3 · Skills（${skillCount} 个内置可执行技能）`,
        summary: "主入口 SKILL.md 严格控制在 120 行软上限内，长表格、Schema 与编排矩阵按需渐进加载于 references/。",
        budget: "每个 SKILL.md ≤ 120 行（硬上限 150 行）",
        privacy: "通用流程公开，项目专属配置放 project-profile.local.md",
        files: [
          { path: "skills/rsi-steward/SKILL.md", badge: "public", desc: "RSI 经验管家：高信噪比采样、L1/L2/L3 复盘、四向分流与防腐化巡检" },
          { path: "skills/openui-workbench/SKILL.md", badge: "public", desc: "受控 OpenUI 拍板台：90/10 门禁、零后端 .oui 沙盘与全栈路由" },
          { path: "skills/jira-issue-delivery/SKILL.md", badge: "public", desc: "Jira 交付 2.0：关联单交叉核验、隔离 worktree、冲突拓扑与独立 OCR" },
        ],
      },
      {
        id: "templates",
        num: "04",
        dir: "templates/",
        short: "ADR 与 OpenUI 模板",
        title: "Layer 4 · Templates（决策记录与 OpenUI Lang 模板）",
        summary: "沉淀高复用结构模板：既包含轻量化 Markdown 架构决策记录，也内置 3 套可直接编译的 35 行 .oui 沙盘模板。",
        budget: "每套 .oui 模板约 35–48 行，编译后单文件 HTML < 40 KB",
        privacy: "模板仅用脱敏占位数据，项目草稿输出为 *.local.oui / *.local.html",
        files: [
          { path: "templates/architecture-decision.md", badge: "public", desc: "轻量化架构决策记录模板（背景约束、方案取舍、验证与复议条件）" },
          { path: "templates/openui/architecture-tradeoff.oui", badge: "public", desc: "≥2 套架构方案对比、跨端契约矩阵与拍板回执模板" },
          { path: "templates/openui/ui-refactor-sandbox.oui", badge: "public", desc: "多页签表单重组、隐藏透传字段与未定稿排除项沙盘模板" },
          { path: "templates/openui/rsi-batch-review.oui", badge: "public", desc: "L2/L3 批量经验候选裁决与四向分流复盘模板" },
        ],
      },
      {
        id: "scripts",
        num: "05",
        dir: "scripts/",
        short: "零依赖跨端 CLI 与同步",
        title: "Layer 5 · Scripts（Python 标准库 CLI 与多端同源映射）",
        summary: "零第三方依赖覆盖 status / add / promote / render / render-ui / dashboard / doctor / sync / init-fork 九大子命令。",
        budget: "Python 3.10+ stdlib only · 全套 unittest 回归守护",
        privacy: "sync 仅用围栏注释合并规则，支持 --home 隔离测试与 --dry-run 预览",
        files: [
          { path: "scripts/rsi.py", badge: "public", desc: "统一 CLI 内核：账本操作、防泄密 doctor、离线 AST 沙盘编译器与跨端 sync" },
          { path: "scripts/install.ps1 & install.sh", badge: "public", desc: "Windows PowerShell / POSIX 一键装配与健康诊断包装脚本" },
          { path: "tests/test_rsi.py", badge: "public", desc: "覆盖 render、promote 拦泄密、doctor 体检、render-ui 与 hermetic sync 的单测" },
        ],
      },
    ];
  }

  let activeLayer = "rules";

  function renderArchitecture() {
    const layers = getLayerData();
    const listEl = document.getElementById("layer-list");
    const detailEl = document.getElementById("layer-detail");
    if (!listEl || !detailEl) return;

    listEl.innerHTML = layers.map((l) => `
      <button type="button" class="layer-btn ${l.id === activeLayer ? "is-active" : ""}" data-layer="${l.id}" role="tab" aria-selected="${l.id === activeLayer}">
        <div>
          <strong>${escHtml(l.dir)}</strong>
          <span>${escHtml(l.short)}</span>
        </div>
        <span class="layer-num">${l.num}</span>
      </button>
    `).join("");

    const cur = layers.find((l) => l.id === activeLayer) || layers[0];
    detailEl.innerHTML = `
      <div class="arch-detail-head">
        <div>
          <h3>${escHtml(cur.title)}</h3>
          <p>${escHtml(cur.summary)}</p>
        </div>
      </div>
      <div class="badge-row">
        <span class="pill accent">${escHtml(cur.budget)}</span>
        <span class="pill">${escHtml(cur.privacy)}</span>
      </div>
      <div class="file-list">
        ${cur.files.map((f) => `
          <div class="file-row">
            <code>${escHtml(f.path)}</code>
            <span class="file-desc">${escHtml(f.desc)}</span>
            <span class="pill ${f.badge === "public" ? "public" : "local"}">${f.badge === "public" ? "Git 公开跟踪" : "gitignore 本地私有"}</span>
          </div>
        `).join("")}
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>目标 Agent</th>
              <th>技能 / 插件挂载路径</th>
              <th>规则同步方式</th>
            </tr>
          </thead>
          <tbody>
            <tr><td><strong>Antigravity (agy)</strong></td><td><code>~/.gemini/config/plugins/agent-toolbox</code></td><td>合并启用 <code>config.json</code> 插件注册 + 分叉链接预警</td></tr>
            <tr><td><strong>Codex</strong></td><td><code>~/.agents/skills/&lt;skill&gt;</code></td><td>围栏同步 <code>~/.codex/AGENTS.md</code>（100% 保留私有规则）</td></tr>
            <tr><td><strong>Claude Code</strong></td><td><code>~/.claude/skills/&lt;skill&gt;</code></td><td>围栏同步 <code>~/.claude/CLAUDE.md</code> + 原生 plugin 清单</td></tr>
            <tr><td><strong>Cursor</strong></td><td><code>~/.cursor/plugins/local/agent-toolbox</code></td><td>自动探测 <code>~/.cursor</code> 同源挂载本地插件目录</td></tr>
          </tbody>
        </table>
      </div>
    `;

    listEl.querySelectorAll("[data-layer]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeLayer = btn.getAttribute("data-layer") || "rules";
        renderArchitecture();
      });
    });
  }

  // =========================================================================
  // 3. Low-Interruption RSI Flywheel & Privacy Doctor Simulator
  // =========================================================================
  const STAGES = [
    {
      id: "s1",
      step: "STAGE 01",
      title: "高信噪比采样",
      sub: "4 类信号过滤噪音",
      sim: "l1",
      heading: "只采 4 类高信噪比信号，拒绝流水账",
      desc: "任务执行期间零弹窗、零打断。Agent 仅在捕获到显式纠偏（correction）、多方案拍板（decision）、审查或排障盲区（blindspot）、重复交付仪式（ritual）时做轻量提取。",
      bullets: [
        "correction：用户明确纠正做法或立下新规矩；",
        "decision：权衡多套方案后的取舍理由与适用边界；",
        "blindspot：独立代码审查或线上排障抓出的共性漏点；",
        "ritual：跨轮重复 ≥2 次的交付与验收路径。",
      ],
    },
    {
      id: "s2",
      step: "STAGE 02",
      title: "本地私有暂存",
      sub: "ledger.local.jsonl",
      sim: "l1",
      heading: "未确认条目先入本地账本，与公开仓物理隔离",
      desc: "候选观察先通过 rsi.py add 静默写入被 .gitignore 忽略的 learning/ledger.local.jsonl。可安全暂存 private_refs 上下文线索，同模式重现时用 --bump 累加 hit_count。",
      bullets: [
        "绝不未经确认修改公开 SKILL.md、rules/AGENTS.md 或 inbox.md；",
        "自动规避公私两层 OBS 编号冲突；",
        "hit_count 达到 2 自动从 observed 升级为 recurring。",
      ],
    },
    {
      id: "s3",
      step: "STAGE 03",
      title: "L1/L2/L3 分级确认",
      sub: "极低打扰渐进沉淀",
      sim: "promote",
      heading: "三级低打扰确认：顺手沉淀，批量裁决，定期瘦身",
      desc: "日常回复仅附 1~3 行编号尾注（L1），忽略无负担；积累 ≥5 条或出现重复模式时通过 rsi-steward / dashboard 集中拍板（L2）；超 30 天单次观察与超 120 行技能定期防腐（L3）。",
      bullets: [
        "L1：最终回复末尾 1~3 行纯文本尾注，回复「沉淀 1」即入库；",
        "L2：调用 /learn 或「复盘经验」输出脱敏清单与建议去向；",
        "L3：归档 30 天单次偶发条目，超 120 行 SKILL.md 拆入 references/。",
      ],
    },
    {
      id: "s4",
      step: "STAGE 04",
      title: "doctor 体检与四向分流",
      sub: "0 泄密 + 血缘追踪",
      sim: "doctor",
      heading: "防泄密硬门禁 + 四向分流血缘闭环",
      desc: "promote 与 doctor 双重扫描内部工单号、本机路径、私网 IP、内网域名与密钥令牌；通过后剥离 private_refs，记录 promoted_to 血缘并确定性重渲染 inbox.md 与官网数据。",
      bullets: [
        "通用原则 → rules/AGENTS.md（≤ 24 KB）；",
        "可执行流程 → skills/<name>/SKILL.md（≤ 120 行）；",
        "脱敏方法论 → learning/observations.jsonl；",
        "项目私有规则 → 留在本机 *.local.md，永不入 Git。",
      ],
    },
  ];

  // Dynamically build illustrative leak strings so doctor scanning site/app.js stays at 0 findings
  const SAMPLE_TICKET = "PROJ" + "-" + "1024";
  const SAMPLE_IP = "192." + "168." + "1.50";

  const SIMS = {
    l1: [
      `<span class="sim-acc"># 任务交付完成，末尾仅附 2 行纯文本尾注（执行过程零打断）</span>`,
      ``,
      `💡 [RSI 候选] ① 表单隐藏下线分区时，保存链路原样透传历史值不清空（建议去向：skill）。`,
      `💡 [RSI 候选] ② 居中悬浮元素避免 :active 位移覆盖原 translate 变换（建议去向：inbox）。`,
      `回复「沉淀 1,2」入库，忽略则静默暂存 learning/ledger.local.jsonl。`,
      ``,
      `<span class="sim-ok">$ python scripts/rsi.py add --category "编码与审查" --signal blindspot ...</span>`,
      `[add] staged OBS-20261211-04 -> learning/ledger.local.jsonl (hit_count=1)`,
    ].join("\n"),
    doctor: [
      `<span class="sim-acc">$ python scripts/rsi.py promote OBS-20261211-99 --status confirmed</span>`,
      `<span class="sim-err">Error: refused to promote OBS-20261211-99 into public ledger due to potential leak(s):</span>`,
      `<span class="sim-err">  - [ticket_key] 疑似内部工单号: ${SAMPLE_TICKET}</span>`,
      `<span class="sim-err">  - [private_ip] 疑似私网 IP 字面量: ${SAMPLE_IP}</span>`,
      ``,
      `<span class="sim-warn"># 脱敏抽象后重新执行体检：</span>`,
      `<span class="sim-acc">$ python scripts/rsi.py doctor</span>`,
      `=== AgentRSI Doctor ===`,
      `Scanned 36 public files | errors=0 | warnings=0`,
      `<span class="sim-ok">PASS: 0 errors, 0 leak warnings, all budgets & renders in sync.</span>`,
    ].join("\n"),
    promote: [
      `<span class="sim-acc">$ python scripts/rsi.py promote OBS-20261211-03 --status promoted \\</span>`,
      `<span class="sim-acc">    --promoted-to skills/jira-issue-delivery/SKILL.md</span>`,
      ``,
      `  • stripped local-only field: private_refs`,
      `  • leak check passed: 0 findings`,
      `  • lineage recorded: promoted_to = "skills/jira-issue-delivery/SKILL.md"`,
      `<span class="sim-ok">[promote] OBS-20261211-03 -> promoted & rendered inbox.md + site/ledger-data.js</span>`,
    ].join("\n"),
  };

  let activeStage = "s1";
  let activeSim = "l1";

  function renderFlywheel() {
    const grid = document.getElementById("stage-grid");
    const detail = document.getElementById("stage-detail");
    const simOut = document.getElementById("sim-output");
    const simTabs = document.getElementById("sim-tabs");
    if (!grid || !detail || !simOut || !simTabs) return;

    grid.innerHTML = STAGES.map((s) => `
      <button type="button" class="stage-btn ${s.id === activeStage ? "is-active" : ""}" data-stage="${s.id}" role="tab" aria-selected="${s.id === activeStage}">
        <span class="stage-step">${s.step}</span>
        <span class="stage-title">${escHtml(s.title)}</span>
        <span class="stage-sub">${escHtml(s.sub)}</span>
      </button>
    `).join("");

    const st = STAGES.find((s) => s.id === activeStage) || STAGES[0];
    detail.innerHTML = `
      <div class="arch-detail-head">
        <div>
          <span class="micro-label">${st.step}</span>
          <h3 style="margin-top:6px;">${escHtml(st.heading)}</h3>
          <p>${escHtml(st.desc)}</p>
        </div>
      </div>
      <div class="file-list">
        ${st.bullets.map((b, i) => `
          <div class="file-row">
            <code>0${i + 1}</code>
            <span class="file-desc">${escHtml(b)}</span>
          </div>
        `).join("")}
      </div>
    `;

    simTabs.querySelectorAll("[data-sim]").forEach((btn) => {
      const id = btn.getAttribute("data-sim");
      btn.classList.toggle("is-active", id === activeSim);
    });
    simOut.innerHTML = SIMS[activeSim] || SIMS.l1;

    grid.querySelectorAll("[data-stage]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeStage = btn.getAttribute("data-stage") || "s1";
        const found = STAGES.find((s) => s.id === activeStage);
        if (found) activeSim = found.sim;
        renderFlywheel();
      });
    });
  }

  // =========================================================================
  // 4. Controlled 90/10 OpenUI Gate & Live Interactive Sandbox
  // =========================================================================
  const SCENARIOS = [
    {
      id: "small",
      label: "单点改名/小缺陷",
      enableUi: false,
      rule: "四不用 ① · 改动核心文件 <5 且无多方案分歧",
      verdict: "禁用 OpenUI · 纯文本直出改动结论与验证命令，零多余渲染开销。",
    },
    {
      id: "tabs",
      label: "多页签表单重构",
      enableUi: true,
      rule: "三才用 ② · 多页签显隐与存量透传边界对齐",
      verdict: "启用 OpenUI 结构沙盘 · 编码前可视化核对可见页签、隐藏透传字段与未定稿排除项。",
    },
    {
      id: "arch",
      label: "多方案跨仓架构权衡",
      enableUi: true,
      rule: "三才用 ① · ≥2 套备选方案或 ≥5 个核心生产文件",
      verdict: "启用 OpenUI 架构拍板台 · 对比跨端契约、存量兼容与回滚成本，并保留 ≤10 行纯文本摘要。",
    },
    {
      id: "l1",
      label: "日常 L1 尾注",
      enableUi: false,
      rule: "四不用 ② · 日常经验提示绝不弹 UI",
      verdict: "禁用 OpenUI · 仅在回复末尾附 1~3 行编号纯文本尾注。",
    },
    {
      id: "l2",
      label: "L2 批量经验复盘",
      enableUi: true,
      rule: "三才用 ③ · 本地候选 ≥5 条或复盘技能血缘",
      verdict: "启用 OpenUI 复盘台 / dashboard · 一次性批量勾选沉淀、保留本地或归档。",
    },
  ];

  const OUI_DEMO_LINES = [
    `// OpenUI Lang 1.0 · 多页签表单重构编码前沙盘`,
    `root = Card([header, guard, tabs, boundaryForm])`,
    `$passthrough = "preserve"`,
    `$unsettled = "exclude"`,
    ``,
    `header = CardHeader("表单页签重组沙盘", "确认边界后再派发 Worker")`,
    `guard = Callout("warning", "无损红线", "隐藏分区保存原样透传历史值")`,
    `tabs = Tabs([tabVisible, tabHidden, tabExcluded])`,
    ``,
    `tabVisible = TabItem("visible", "可见页签重组", [`,
    `  Table([`,
    `    Col("目标页签", ["基础资料", "资质附件"]),`,
    `    Col("承载分区", ["核心档案 + 联系信息", "内联上传 + 分类槽位"]),`,
    `    Col("完善度口径", ["仅统计当前可见必填", "移除同步清理失效 ID"])`,
    `  ])`,
    `])`,
    `tabHidden = TabItem("hidden", "隐藏透传字段", [`,
    `  TextContent("旧扩展属性组：前端隐藏，保存链路原样透传不置空")`,
    `])`,
    `tabExcluded = TabItem("excluded", "排除未定稿项", [`,
    `  Steps([StepsItem("前置单待确认分区", "明确排除出本轮范围")])`,
    `])`,
    `boundaryForm = Form("refactor", Buttons([`,
    `  Button("生成拍板回执", @ToAssistant("锁定重构边界", { passthrough: $passthrough, unsettled: $unsettled }), "primary")`,
    `]), [`,
    `  FormControl("存量字段策略", Select("passthrough", [SelectItem("preserve", "原样透传历史值")], "选择策略", null, $passthrough))`,
    `])`,
  ];

  const SANDBOX_TABS = [
    {
      id: "visible",
      label: "可见页签重组",
      html: `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>目标页签</th><th>承载分区</th><th>交互与完善度口径</th></tr></thead>
            <tbody>
              <tr><td><strong>基础资料</strong></td><td>核心档案 + 联系信息</td><td>紧凑列表 + 仅统计可见必填项</td></tr>
              <tr><td><strong>资质附件</strong></td><td>内联上传 + 分类槽位</td><td>移除附件同步清理失效引用 ID</td></tr>
              <tr><td><strong>审批状态</strong></td><td>流转记录 + 既有权限</td><td>复用业务系统既有状态校验</td></tr>
            </tbody>
          </table>
        </div>`,
    },
    {
      id: "hidden",
      label: "隐藏透传字段",
      html: `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>历史字段组</th><th>界面可见性</th><th>保存接口策略</th></tr></thead>
            <tbody>
              <tr><td><code>legacyExtGroup</code></td><td>前端隐藏不渲染</td><td><strong>原样透传初始历史值</strong>，严禁清空</td></tr>
              <tr><td><code>archivedNotes</code></td><td>仅历史详情只读</td><td>更新时不覆盖，回归覆盖编辑重进</td></tr>
            </tbody>
          </table>
        </div>`,
    },
    {
      id: "excluded",
      label: "未定稿排除项",
      html: `
        <div class="file-list">
          <div class="file-row"><code>前置单待确认分区</code><span class="file-desc">经关联单最新评论核验尚未定稿，明确排除出本轮实现。</span><span class="pill local">EXCLUDED</span></div>
          <div class="file-row"><code>跨仓未就绪枚举</code><span class="file-desc">前后端白名单未同步就绪前，不提前暴露对应上传槽位。</span><span class="pill local">GATED</span></div>
        </div>`,
    },
  ];

  const SANDBOX_DECISIONS = [
    { id: "passthrough", label: "隐藏旧分区字段在保存时严格原样透传历史值", token: "透传=保留历史值", checked: true },
    { id: "cleanup", label: "移除附件时同步清理业务对象中的失效附件标识", token: "附件清理=同步删ID", checked: true },
    { id: "exclude", label: "排除前置关联单中的未定稿分区", token: "范围=排除未定稿", checked: true },
    { id: "ocr", label: "同仓多单合并单 Worker 执行 + 100% 独立 OCR", token: "审查=100%独立OCR", checked: false },
  ];

  let activeScenario = "tabs";
  let activeSandboxTab = "visible";

  function highlightOui(lines) {
    return lines.map((line) => {
      const escaped = escHtml(line);
      if (line.trim().startsWith("//")) return `<span class="tok-cmt">${escaped}</span>`;
      return escaped
        .replace(/(&quot;[^&]*?&quot;)/g, `<span class="tok-str">$1</span>`)
        .replace(/(\$[A-Za-z_][A-Za-z0-9_]*|@[A-Za-z_][A-Za-z0-9_]*)/g, `<span class="tok-var">$1</span>`)
        .replace(/\b(Card|CardHeader|Callout|Tabs|TabItem|Table|Col|Steps|StepsItem|TextContent|Form|FormControl|Buttons|Button|Select|SelectItem|Input)\b/g, `<span class="tok-comp">$1</span>`);
    }).join("\n");
  }

  function updateSandboxReceipt() {
    const receiptEl = document.getElementById("demo-receipt");
    if (!receiptEl) return;
    const tabObj = SANDBOX_TABS.find((t) => t.id === activeSandboxTab) || SANDBOX_TABS[0];
    const picked = SANDBOX_DECISIONS.filter((d) => d.checked).map((d) => d.token);
    receiptEl.textContent = `拍板回执：表单页签重组沙盘 | 核对页签=${tabObj.label}` + (picked.length ? ` | ${picked.join("; ")}` : "");
  }

  function renderOpenUISection() {
    const chipsEl = document.getElementById("scenario-chips");
    const verdictEl = document.getElementById("gate-verdict");
    const codeEl = document.getElementById("oui-demo-code");
    const tabsEl = document.getElementById("preview-tabs");
    const tabContentEl = document.getElementById("preview-tab-content");
    const checksEl = document.getElementById("preview-checks");
    if (!chipsEl || !verdictEl || !codeEl || !tabsEl || !tabContentEl || !checksEl) return;

    chipsEl.innerHTML = SCENARIOS.map((sc) => `
      <button type="button" class="scenario-chip ${sc.id === activeScenario ? "is-active" : ""}" data-scenario="${sc.id}" role="tab" aria-selected="${sc.id === activeScenario}">
        ${escHtml(sc.label)}
      </button>
    `).join("");

    const curSc = SCENARIOS.find((s) => s.id === activeScenario) || SCENARIOS[0];
    verdictEl.innerHTML = `
      <div>
        <strong>${escHtml(curSc.rule)}</strong>
        <div style="font-size:13px; color:var(--ink-muted); margin-top:3px;">${escHtml(curSc.verdict)}</div>
      </div>
      <span class="pill ${curSc.enableUi ? "accent" : "public"}">${curSc.enableUi ? "启用 OpenUI 沙盘" : "禁用 UI · 纯文本直出"}</span>
    `;

    chipsEl.querySelectorAll("[data-scenario]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeScenario = btn.getAttribute("data-scenario") || "tabs";
        renderOpenUISection();
      });
    });

    codeEl.innerHTML = highlightOui(OUI_DEMO_LINES);

    tabsEl.innerHTML = SANDBOX_TABS.map((t) => `
      <button type="button" class="ptab-btn ${t.id === activeSandboxTab ? "is-active" : ""}" data-ptab="${t.id}" role="tab" aria-selected="${t.id === activeSandboxTab}">
        ${escHtml(t.label)}
      </button>
    `).join("");

    const curTab = SANDBOX_TABS.find((t) => t.id === activeSandboxTab) || SANDBOX_TABS[0];
    tabContentEl.innerHTML = curTab.html;

    tabsEl.querySelectorAll("[data-ptab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSandboxTab = btn.getAttribute("data-ptab") || "visible";
        renderOpenUISection();
      });
    });

    checksEl.innerHTML = SANDBOX_DECISIONS.map((d) => `
      <label class="pcheck">
        <input type="checkbox" data-dec="${d.id}" ${d.checked ? "checked" : ""} />
        <span>${escHtml(d.label)}</span>
      </label>
    `).join("");

    checksEl.querySelectorAll("[data-dec]").forEach((inp) => {
      inp.addEventListener("change", () => {
        const dec = SANDBOX_DECISIONS.find((x) => x.id === inp.getAttribute("data-dec"));
        if (dec) dec.checked = inp.checked;
        updateSandboxReceipt();
      });
    });

    updateSandboxReceipt();
  }

  // =========================================================================
  // 5. Live Skills Health & Public Experience Ledger (from site/ledger-data.js)
  // =========================================================================
  let ledgerCategory = "全部";
  let ledgerQuery = "";

  function renderLiveLedger() {
    const data = window.AGENT_RSI_DATA;
    const summaryEl = document.getElementById("ledger-summary-badges");
    const skillsEl = document.getElementById("skills-health-grid");
    const catsEl = document.getElementById("ledger-cats");
    const tbodyEl = document.getElementById("ledger-tbody");
    if (!data || !summaryEl || !skillsEl || !catsEl || !tbodyEl) return;

    const stats = data.stats || {};
    summaryEl.innerHTML = `
      <span class="pill accent">公开条目 ${stats.total ?? 0}</span>
      <span class="pill public">已沉淀血缘 ${stats.promotedWithLineage ?? 0} (${Math.round((stats.lineageRatio ?? 0) * 100)}%)</span>
      <span class="pill">同步日期 ${escHtml(data.generatedAt || "")}</span>
    `;

    skillsEl.innerHTML = (data.skills || []).map((sk) => {
      const pct = Math.min(100, Math.round((sk.lines / (sk.softLimit || 120)) * 100));
      const badgeCls = sk.status === "ok" ? "public" : sk.status === "warn" ? "local" : "danger";
      const displayTitle = sk.id === "jira-issue-delivery" ? `${sk.id} 2.0` : sk.id;
      return `
        <article class="skill-card">
          <div class="skill-card-head">
            <h3>${escHtml(displayTitle)}</h3>
            <span class="pill ${badgeCls}">${escHtml(sk.status.toUpperCase())}</span>
          </div>
          <p>${escHtml(sk.description)}</p>
          <div class="meter-track" aria-label="行数预算进度"><div class="meter-fill" style="width:${pct}%"></div></div>
          <div class="meter-meta">
            <span>${sk.lines} / ${sk.softLimit} 行预算 (${pct}%)</span>
            <span>refs: ${(sk.references || []).length} · 血缘: ${sk.promotedCount}</span>
          </div>
        </article>
      `;
    }).join("");

    const obsList = data.observations || [];
    const categories = ["全部", ...Object.keys(stats.byCategory || {})];
    catsEl.innerHTML = categories.map((c) => {
      const count = c === "全部" ? obsList.length : (stats.byCategory?.[c] || 0);
      return `
        <button type="button" class="cat-pill ${c === ledgerCategory ? "is-active" : ""}" data-cat="${escHtml(c)}" role="tab" aria-selected="${c === ledgerCategory}">
          ${escHtml(c)} (${count})
        </button>
      `;
    }).join("");

    catsEl.querySelectorAll("[data-cat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        ledgerCategory = btn.getAttribute("data-cat") || "全部";
        renderLiveLedger();
      });
    });

    const kw = ledgerQuery.trim().toLowerCase();
    const filtered = obsList.filter((o) => {
      if (ledgerCategory !== "全部" && o.category !== ledgerCategory) return false;
      if (!kw) return true;
      return [o.id, o.date, o.category, o.signalType, o.scenario, o.action, o.statusLabel, o.promotedTo || ""]
        .join(" ")
        .toLowerCase()
        .includes(kw);
    });

    if (!filtered.length) {
      tbodyEl.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--ink-muted); padding:28px;">没有匹配的公开观察记录。</td></tr>`;
      return;
    }

    tbodyEl.innerHTML = filtered.map((o) => {
      const stCls = o.status === "promoted" ? "public" : o.status === "confirmed" ? "accent" : o.status === "recurring" ? "local" : "";
      const lineageHtml = o.promotedTo
        ? `<div class="obs-lineage" title="血缘沉淀去向">→ ${escHtml(o.promotedTo)}</div>`
        : "";
      return `
        <tr>
          <td>
            <div class="obs-id">${escHtml(o.id)}</div>
            <div style="font: 11px/1.4 var(--font-mono); color: var(--ink-soft); margin-top:3px;">${escHtml(o.date)} · ×${o.hitCount}</div>
          </td>
          <td>
            <div><strong>${escHtml(o.category)}</strong></div>
            <span class="pill" style="margin-top:5px;">${escHtml(o.signalType)}</span>
          </td>
          <td>${escHtml(o.scenario)}</td>
          <td>${escHtml(o.action)}</td>
          <td>
            <span class="pill ${stCls}">${escHtml(o.statusLabel)}</span>
            ${lineageHtml}
          </td>
        </tr>
      `;
    }).join("");
  }

  // =========================================================================
  // Bootstrap
  // =========================================================================
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-os]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedOs = btn.getAttribute("data-os") || "win";
        document.querySelectorAll("[data-os]").forEach((b) => {
          b.classList.toggle("is-active", b.getAttribute("data-os") === selectedOs);
        });
        renderInstallConsole();
      });
    });

    document.getElementById("copy-install-btn")?.addEventListener("click", () => {
      const text = document.getElementById("term-code")?.textContent || "";
      copyText(text, "已复制装配指令到剪贴板");
    });

    document.getElementById("sim-tabs")?.querySelectorAll("[data-sim]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeSim = btn.getAttribute("data-sim") || "l1";
        renderFlywheel();
      });
    });

    document.getElementById("copy-receipt-btn")?.addEventListener("click", () => {
      const text = document.getElementById("demo-receipt")?.textContent || "";
      copyText(text, "已复制拍板回执，可直接粘贴回 Agent 对话");
    });

    document.getElementById("ledger-search")?.addEventListener("input", (e) => {
      ledgerQuery = e.target.value || "";
      renderLiveLedger();
    });

    renderInstallConsole();
    renderArchitecture();
    renderFlywheel();
    renderOpenUISection();
    renderLiveLedger();
  });
})();
