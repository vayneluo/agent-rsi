/* AgentRSI Console Website Controller */
(function () {
  'use strict';

  const REPO_URL = 'https://github.com/vayneluo/agent-rsi.git';

  const CLIENTS = [
    { id: 'antigravity', name: 'Antigravity', icon: 'antigravity-color', mono: false, targetArg: 'agy' },
    { id: 'codex', name: 'Codex', icon: 'codex-color', mono: false, targetArg: 'codex' },
    { id: 'claude-code', name: 'Claude Code', icon: 'claudecode-color', mono: false, targetArg: 'claude' },
    { id: 'cursor', name: 'Cursor', icon: 'cursor', mono: true, targetArg: 'cursor' },
    { id: 'copilot', name: 'GitHub Copilot', icon: 'githubcopilot', mono: true, targetArg: 'auto' },
    { id: 'windsurf', name: 'Windsurf', icon: 'windsurf', mono: true, targetArg: 'auto' },
    { id: 'gemini-cli', name: 'Gemini CLI', icon: 'gemini-color', mono: false, targetArg: 'auto' },
    { id: 'trae', name: 'TraeWork', icon: 'trae-color', mono: false, targetArg: 'auto' },
    { id: 'cline', name: 'Cline', icon: 'cline', mono: true, targetArg: 'auto' },
    { id: 'opencode', name: 'OpenCode', icon: 'opencode', mono: true, targetArg: 'auto' },
    { id: 'kiro', name: 'Kiro', icon: 'kiro-color', mono: false, targetArg: 'auto' },
    { id: 'qoder', name: 'Qoder', icon: 'qoder-color', mono: false, targetArg: 'auto' },
    { id: 'qwen-code', name: 'Qwen Code', icon: 'qwen-color', mono: false, targetArg: 'auto' },
    { id: 'deepseek-harness', name: 'DeepSeek Harness', icon: 'deepseek-color', mono: false, targetArg: 'auto' },
    { id: 'workbuddy', name: 'WorkBuddy', icon: 'workbuddy-color', mono: false, targetArg: 'auto' },
    { id: 'doubao-office', name: '豆包办公', icon: 'doubao-color', mono: false, targetArg: 'auto' },
    { id: 'qwen-office', name: '千问办公', icon: 'qwen-color', mono: false, targetArg: 'auto' },
    { id: 'omp', name: 'Oh My Pi', icon: 'omp', mono: false, targetArg: 'auto' },
    { id: 'pi', name: 'Pi', icon: 'pi', mono: true, targetArg: 'auto' },
    { id: 'custom', name: '其他客户端', icon: 'mcp', mono: true, targetArg: 'auto' },
  ];

  const LOGIC_STEPS = [
    {
      termTitle: '实时对话现场 · 对话中自然识别',
      badge: '对话中零打断',
      messages: [
        { role: '你', cls: 'is-user', text: '以后改动表单页面隐藏旧字段时，千万不要把老数据清空，保存时把历史值原样传回后端。' },
        { role: 'Agent · 任务完成', cls: '', text: '好的，已完成表单改版与回归验证，隐藏区域的历史字段会在提交时原样保留。' },
        { role: '尾声轻提示', cls: 'is-note', text: '💡 发现可复用经验：界面隐藏旧字段时保存接口原样透传历史值。回复「记下来」即可存入你的个人空间。' },
      ],
      pipeTags: ['发现新经验', '待触发', '待写入'],
      litIcons: false,
    },
    {
      termTitle: '实时对话现场 · 点头存入个人空间',
      badge: '仅写入 ~/.agent-rsi',
      messages: [
        { role: '你', cls: 'is-user', text: '记下来' },
        { role: 'Agent · 个人空间已保存', cls: 'is-note', text: '已写入本机独立目录 ~/.agent-rsi/learning/，当前业务代码仓库与开源引擎目录均未做任何修改。' },
      ],
      pipeTags: ['已完成', '正在检查', '写入中'],
      litIcons: false,
    },
    {
      termTitle: '实时对话现场 · 自动隐私过滤与提炼',
      badge: '隐私检查已通过',
      messages: [
        { role: '隐私体检滤网', cls: 'is-note', text: '✓ 已检查并剥离项目真名、单号、本机路径与内网地址，仅保留可复用的通用协作约定。' },
        { role: 'Agent · 整理提炼', cls: '', text: '已将该习惯归纳进你的个人协作规则 ~/.agent-rsi/rules/personal.md，高频流程可随时整理为个人技能。' },
      ],
      pipeTags: ['已完成', '敏感词已过滤', '已归档'],
      litIcons: false,
    },
    {
      termTitle: '实时对话现场 · 多客户端同步共享',
      badge: '多端实时同步',
      messages: [
        { role: 'Agent · 跨端同步完成', cls: 'is-note', text: '✓ 已同步挂载到本机全部已接入客户端（保留各工具原有个人配置不覆盖）。' },
        { role: '新开对话生效', cls: '', text: '下次无论在 Antigravity、Codex、Claude Code 还是 Cursor 中开新窗口，它都会自动记住这条约定。' },
      ],
      pipeTags: ['已完成', '已通过', '已就绪'],
      litIcons: true,
    },
  ];

  let selectedClient = CLIENTS[0];
  let modalTab = 'prompt';
  let activeLogicStep = 0;
  let autoFlowTimer = null;
  let copyResetTimer = null;

  function toast(msg, isError) {
    if (typeof window.AgentRSIToast === 'function') {
      window.AgentRSIToast(msg, isError);
    }
  }

  function copyText(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      return navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));
    }
    return fallbackCopy(text);
  }

  function fallbackCopy(text) {
    return new Promise((resolve) => {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
      } catch (_) {
        // Ignore fallback failure
      }
      ta.remove();
      resolve();
    });
  }

  function contextFlag() {
    return document.getElementById('withContextMode')?.checked ? ' --with-context-mode' : '';
  }

  function buildAgentPrompt(client) {
    const hasSpecificTarget = Boolean(client.targetArg && client.targetArg !== 'auto');
    const agentsArg = hasSpecificTarget ? 'auto,' + client.targetArg : 'auto';
    const targetHint = hasSpecificTarget
      ? '（主用客户端：' + client.name + '，同时自动探测并连通本机其他已安装客户端实现全局共享）'
      : '（当前客户端：' + client.name + '，自动探测并连通本机已安装客户端，并按 INSTALL.md 对照表补充接入当前客户端）';
    const step2Detail = hasSpecificTarget
      ? '初始化独立个人空间 ~/.agent-rsi，连通 ' + client.name + ' 并自动关联本机其他已安装的编码 Agent，让工作习惯与技能跨项目、跨客户端全局共享（保留我原有的个人配置不覆盖）。'
      : '初始化独立个人空间 ~/.agent-rsi，自动探测并连通本机已安装的编码 Agent，再按 INSTALL.md 对照表为 ' + client.name + ' 补充接入，让工作习惯与技能跨项目、跨客户端全局共享（保留我原有的个人配置不覆盖）。';

    return [
      '请帮我在 ' + client.name + ' 中全自动安装并自检 AgentRSI' + targetHint + '：',
      '1. 将只读引擎仓库 ' + REPO_URL + ' 克隆到 ~/.agent-rsi/engine（若已存在则执行 git -C ~/.agent-rsi/engine pull --ff-only）。',
      '2. 阅读 ~/.agent-rsi/engine/INSTALL.md，执行 `python ~/.agent-rsi/engine/scripts/rsi.py bootstrap --agents ' + agentsArg + contextFlag() + '` ' + step2Detail +
        (contextFlag() ? '按需全局安装官方 Context Mode CLI 并启用对应 Hooks，单独报告诊断结果。' : ''),
      '3. 运行 `python ~/.agent-rsi/engine/scripts/rsi.py selftest` 完成全部端到端冒烟自检；如遇旧链接冲突或环境问题请自行修复并重跑，直到显示 `SELFTEST PASS` 且只读引擎仓 `git status` 保持干净。',
      '4. 验收通过后，按 INSTALL.md 中的模板向我输出简洁清爽的《安装验收报告》和首次使用指引（并提示我日后升级只需说「帮我更新 AgentRSI」或运行 `python ~/.agent-rsi/engine/scripts/rsi.py update`）。',
    ].join('\n');
  }

  function buildPreviewText(client) {
    return (
      '请帮我在 ' +
      client.name +
      ' 全自动安装并自检 AgentRSI，初始化独立个人空间 ~/.agent-rsi，一次安装并连通本机全部已安装客户端全局共享…'
    );
  }

  function buildManualCli(client) {
    const agentsArg =
      client.targetArg && client.targetArg !== 'auto'
        ? 'auto,' + client.targetArg
        : 'auto';
    return [
      '# 1. 克隆只读引擎目录（后续随时无冲突升级）',
      'git clone ' + REPO_URL + ' ~/.agent-rsi/engine',
      '',
      '# 2. 初始化独立个人空间 ~/.agent-rsi，挂载当前客户端并自动连通本机其他已安装 Agent（可先加 --dry-run 预览）',
      'python ~/.agent-rsi/engine/scripts/rsi.py bootstrap --agents ' + agentsArg + contextFlag(),
      ...(contextFlag() ? ['python ~/.agent-rsi/engine/scripts/rsi.py integration status --check'] : []),
      '',
      '# 3. 运行端到端冒烟自检（确认自检全部通过且引擎目录保持干净）',
      'python ~/.agent-rsi/engine/scripts/rsi.py selftest',
      '',
      '# 4. 日后一键无损更新引擎并同步全部客户端',
      'python ~/.agent-rsi/engine/scripts/rsi.py update',
    ].join('\n');
  }

  function setTermReadyState() {
    const stateEl = document.getElementById('termState');
    if (!stateEl) return;
    stateEl.setAttribute('data-tone', 'ok');
    stateEl.innerHTML = '<span class="sd"></span>可直接复制';
  }

  function setTermCopiedState() {
    const stateEl = document.getElementById('termState');
    if (!stateEl) return;
    stateEl.setAttribute('data-tone', 'work');
    stateEl.innerHTML = '<span class="sd"></span>已复制';
    clearTimeout(copyResetTimer);
    copyResetTimer = setTimeout(setTermReadyState, 2400);
  }

  function updateConsoleForClient(client) {
    selectedClient = client;

    const grid = document.getElementById('agentGrid');
    if (grid) {
      grid.querySelectorAll('.agent-btn').forEach((btn) => {
        const active = btn.getAttribute('data-client-id') === client.id;
        btn.setAttribute('aria-pressed', String(active));
      });
    }

    const noteEl = document.getElementById('agentNote');
    if (noteEl) noteEl.textContent = '已选 ' + client.name;

    const titleEl = document.getElementById('termTitle');
    if (titleEl) titleEl.textContent = '在 ' + client.name + ' 中安装 AgentRSI';

    const tpText = document.getElementById('tpText');
    if (tpText) tpText.textContent = buildPreviewText(client);

    setTermReadyState();
    refreshModalContent();
  }

  function renderAgentGrid() {
    const grid = document.getElementById('agentGrid');
    if (!grid) return;
    grid.innerHTML = '';

    const totalEl = document.getElementById('agentTotal');
    if (totalEl) totalEl.textContent = String(CLIENTS.length);

    CLIENTS.forEach((client, index) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'agent-btn';
      btn.setAttribute('data-client-id', client.id);
      btn.setAttribute('aria-pressed', String(index === 0));

      const img = document.createElement('img');
      img.src = './icons/' + client.icon + '.svg';
      img.alt = '';
      if (client.mono) img.className = 'mono';

      const label = document.createElement('span');
      label.textContent = client.name;

      btn.appendChild(img);
      btn.appendChild(label);

      btn.addEventListener('click', () => {
        updateConsoleForClient(client);
      });

      btn.addEventListener('keydown', (ev) => {
        const buttons = Array.from(grid.querySelectorAll('.agent-btn'));
        const cur = buttons.indexOf(btn);
        if (ev.key === 'ArrowRight') {
          ev.preventDefault();
          const nextIdx = (cur + 1) % buttons.length;
          buttons[nextIdx].focus();
          updateConsoleForClient(CLIENTS[nextIdx]);
        } else if (ev.key === 'ArrowLeft') {
          ev.preventDefault();
          const prevIdx = (cur - 1 + buttons.length) % buttons.length;
          buttons[prevIdx].focus();
          updateConsoleForClient(CLIENTS[prevIdx]);
        }
      });

      grid.appendChild(btn);
    });

    updateConsoleForClient(CLIENTS[0]);
  }

  /* ---------- Modal ---------- */

  function refreshModalContent() {
    const titleEl = document.getElementById('modalTitle');
    const boxEl = document.getElementById('modalCopyBox');
    const footHint = document.getElementById('modalFootHint');
    if (titleEl) titleEl.textContent = '在 ' + selectedClient.name + ' 中安装 AgentRSI';
    if (boxEl) {
      boxEl.textContent =
        modalTab === 'cli' ? buildManualCli(selectedClient) : buildAgentPrompt(selectedClient);
    }
    if (footHint) {
      footHint.textContent = contextFlag()
        ? '需 Node.js ≥ 24.15。将按需全局安装官方 CLI，配置客户端并信任 Hooks。会话记录保存在本机。'
        : modalTab === 'cli'
          ? '在本地终端依次执行，初始化个人空间并挂载客户端。'
          : '直接复制发送给 ' + selectedClient.name + '，它会自动完成拉取、隔离配置与完整环境自检。';
    }
    document.querySelectorAll('[data-modal-tab]').forEach((tab) => {
      tab.setAttribute('aria-selected', String(tab.getAttribute('data-modal-tab') === modalTab));
    });
  }

  function openModal(initialTab) {
    modalTab = initialTab || 'prompt';
    refreshModalContent();
    const scrim = document.getElementById('promptModal');
    if (!scrim) return;
    scrim.hidden = false;
    document.body.classList.add('modal-open');
    requestAnimationFrame(() => scrim.classList.add('open'));
  }

  function closeModal() {
    const scrim = document.getElementById('promptModal');
    if (!scrim) return;
    scrim.classList.remove('open');
    document.body.classList.remove('modal-open');
    scrim.hidden = true;
  }

  /* ---------- Section 1: Running Logic Flowchart ---------- */

  function renderLogicStep(idx) {
    activeLogicStep = idx;
    const step = LOGIC_STEPS[idx] || LOGIC_STEPS[0];

    document.querySelectorAll('#flowTrack .flow-card').forEach((card) => {
      const stepIdx = Number(card.getAttribute('data-step'));
      card.setAttribute('aria-pressed', String(stepIdx === idx));
    });

    document.querySelectorAll('#flowTrack .flow-arrow').forEach((arrow) => {
      const arrowIdx = Number(arrow.getAttribute('data-arrow'));
      arrow.classList.toggle('active', arrowIdx < idx);
    });

    const titleEl = document.getElementById('logicTermTitle');
    if (titleEl) titleEl.textContent = step.termTitle;

    const badgeEl = document.getElementById('logicBadge');
    if (badgeEl) badgeEl.textContent = step.badge;

    const chatEl = document.getElementById('logicChat');
    if (chatEl) {
      chatEl.innerHTML = '';
      step.messages.forEach((msg) => {
        const box = document.createElement('div');
        box.className = 'chat-msg' + (msg.cls ? ' ' + msg.cls : '');
        const role = document.createElement('span');
        role.className = 'chat-role';
        role.textContent = msg.role;
        const body = document.createElement('div');
        body.className = 'chat-text';
        body.textContent = msg.text;
        box.appendChild(role);
        box.appendChild(body);
        chatEl.appendChild(box);
      });
    }

    document.querySelectorAll('.pipe-node').forEach((node) => {
      const pIdx = Number(node.getAttribute('data-pipe'));
      node.classList.toggle('is-active', pIdx === idx);
      node.classList.toggle('is-done', pIdx < idx);
      const tagEl = node.querySelector('[data-pipe-tag]');
      if (tagEl && step.pipeTags[pIdx]) {
        tagEl.textContent = step.pipeTags[pIdx];
      }
    });

    document.querySelectorAll('#syncIcons .sync-chip').forEach((chip) => {
      chip.classList.toggle('lit', Boolean(step.litIcons));
    });
  }

  function stopAutoFlow() {
    if (autoFlowTimer) {
      clearInterval(autoFlowTimer);
      autoFlowTimer = null;
    }
    const btn = document.getElementById('autoFlowBtn');
    if (btn) {
      btn.setAttribute('aria-pressed', 'false');
      btn.textContent = '自动演示流程';
    }
  }

  function toggleAutoFlow() {
    const btn = document.getElementById('autoFlowBtn');
    if (autoFlowTimer) {
      stopAutoFlow();
      return;
    }
    if (btn) {
      btn.setAttribute('aria-pressed', 'true');
      btn.textContent = '暂停流程演示';
    }
    renderLogicStep((activeLogicStep + 1) % LOGIC_STEPS.length);
    autoFlowTimer = setInterval(() => {
      renderLogicStep((activeLogicStep + 1) % LOGIC_STEPS.length);
    }, 3200);
  }

  /* ---------- Section 2: Interactive 3-Scene Preview ---------- */

  function replayInstallChecks() {
    const items = document.querySelectorAll('#installCheckLog li');
    items.forEach((li) => {
      li.classList.add('pending');
    });
    items.forEach((li, idx) => {
      setTimeout(() => {
        li.classList.remove('pending');
      }, 180 * (idx + 1));
    });
  }

  function initScenes() {
    const tabs = document.querySelectorAll('.scene-tab');
    const panels = document.querySelectorAll('.scene-panel');

    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const idx = tab.getAttribute('data-scene');
        tabs.forEach((t) => {
          t.setAttribute('aria-selected', String(t.getAttribute('data-scene') === idx));
        });
        panels.forEach((p) => {
          p.classList.toggle('is-active', p.getAttribute('data-scene-panel') === idx);
        });
        if (idx === '0') replayInstallChecks();
      });
    });

    const replayBtn = document.getElementById('replayInstallBtn');
    if (replayBtn) {
      replayBtn.addEventListener('click', replayInstallChecks);
    }

    // Scene 2: Everyday capture simulation
    const captureBtn = document.getElementById('captureDemoBtn');
    const resetBtn = document.getElementById('captureResetBtn');
    const replyMsg = document.getElementById('captureReplyMsg');
    const badge = document.getElementById('capturePrivacyBadge');
    const listEl = document.getElementById('captureLedgerList');
    let captured = false;

    if (captureBtn && resetBtn && replyMsg && badge && listEl) {
      captureBtn.addEventListener('click', () => {
        if (captured) return;
        captured = true;
        replyMsg.hidden = false;
        captureBtn.hidden = true;
        resetBtn.hidden = false;
        badge.textContent = '隐私检查通过 · 已存入个人空间';

        const card = document.createElement('div');
        card.className = 'ledger-card is-new';
        card.id = 'capturedDemoCard';
        card.innerHTML =
          '<div class="ledger-card-top"><strong>隐藏旧字段时原样透传历史值</strong><span>刚刚存入 · 隐私安全</span></div>' +
          '<div>界面隐藏或收起旧选项时，保存接口继续原样携带历史值，不清空存量数据。</div>';
        listEl.insertBefore(card, listEl.firstChild);
        toast('已存入 ~/.agent-rsi，未触碰当前项目仓库');
      });

      resetBtn.addEventListener('click', () => {
        captured = false;
        replyMsg.hidden = true;
        captureBtn.hidden = false;
        resetBtn.hidden = true;
        badge.textContent = '等待确认';
        const demoCard = document.getElementById('capturedDemoCard');
        if (demoCard) demoCard.remove();
      });
    }

    // Scene 3: Interactive decision sandbox
    const sbTabs = document.querySelectorAll('.sb-tab');
    const sbPanes = document.querySelectorAll('.sb-pane');
    let chosenPlan = '采用增量兼容方案';
    const receiptEl = document.getElementById('sandboxReceipt');

    function updateSandboxReceipt() {
      const checks = [];
      document.querySelectorAll('[data-check]').forEach((inp) => {
        if (inp.checked) checks.push(inp.getAttribute('data-check'));
      });
      const parts = [chosenPlan].concat(checks);
      if (receiptEl) {
        receiptEl.textContent = '确认方案：' + parts.join(' · ');
      }
    }

    sbTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const idx = tab.getAttribute('data-sb-tab');
        sbTabs.forEach((t) => {
          t.setAttribute('aria-selected', String(t.getAttribute('data-sb-tab') === idx));
        });
        sbPanes.forEach((p) => {
          p.classList.toggle('is-active', p.getAttribute('data-sb-pane') === idx);
        });
      });
    });

    document.querySelectorAll('[data-plan]').forEach((card) => {
      card.addEventListener('click', () => {
        chosenPlan = card.getAttribute('data-plan') || chosenPlan;
        document.querySelectorAll('[data-plan]').forEach((c) => {
          c.classList.toggle('selected', c === card);
        });
        updateSandboxReceipt();
      });
    });

    document.querySelectorAll('[data-check]').forEach((inp) => {
      inp.addEventListener('change', updateSandboxReceipt);
    });

    const copyReceiptBtn = document.getElementById('copyReceiptBtn');
    if (copyReceiptBtn && receiptEl) {
      copyReceiptBtn.addEventListener('click', () => {
        copyText(receiptEl.textContent).then(() => {
          toast('已复制确认回执，可直接贴回对话让 Agent 动手');
        });
      });
    }
    updateSandboxReceipt();
  }

  /* ---------- Sticky Nav & Bootstrap ---------- */

  document.addEventListener('DOMContentLoaded', () => {
    // Halftone hero arc field
    const heroField = document.getElementById('heroField');
    if (heroField && typeof window.Field === 'function') {
      new window.Field(heroField, { cols: 96, band: 0.085, reach: 0.4 });
    }

    // Sticky frosted nav
    const nav = document.getElementById('topNav');
    if (nav) {
      const onScroll = () => {
        nav.classList.toggle('stuck', window.scrollY > 12);
      };
      onScroll();
      window.addEventListener('scroll', onScroll, { passive: true });
    }

    renderAgentGrid();
    document.getElementById('withContextMode')?.addEventListener('change', refreshModalContent);

    // Primary copy prompt button
    const primaryBtn = document.getElementById('primaryBtn');
    if (primaryBtn) {
      primaryBtn.addEventListener('click', () => {
        copyText(buildAgentPrompt(selectedClient)).then(() => {
          setTermCopiedState();
          toast('已复制安装指令，直接发送给 ' + selectedClient.name + ' 即可');
        });
      });
    }

    // Modal triggers
    ['inspectPromptBtn', 'openModalMini', 'navInspectBtn'].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.addEventListener('click', () => openModal('prompt'));
    });

    const closeModalBtn = document.getElementById('closeModalBtn');
    if (closeModalBtn) closeModalBtn.addEventListener('click', closeModal);

    const scrim = document.getElementById('promptModal');
    if (scrim) {
      scrim.addEventListener('click', (ev) => {
        if (ev.target === scrim) closeModal();
      });
    }

    document.querySelectorAll('[data-modal-tab]').forEach((tab) => {
      tab.addEventListener('click', () => {
        modalTab = tab.getAttribute('data-modal-tab') || 'prompt';
        refreshModalContent();
      });
    });

    const modalCopyBtn = document.getElementById('modalCopyBtn');
    if (modalCopyBtn) {
      modalCopyBtn.addEventListener('click', () => {
        const boxEl = document.getElementById('modalCopyBox');
        if (!boxEl) return;
        copyText(boxEl.textContent).then(() => {
          toast(
            modalTab === 'cli'
              ? '已复制终端手动安装命令'
              : '已复制安装指令，直接发送给 ' + selectedClient.name + ' 即可'
          );
        });
      });
    }

    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') closeModal();
    });

    // Flowchart controls
    document.querySelectorAll('#flowTrack .flow-card').forEach((card) => {
      card.addEventListener('click', () => {
        stopAutoFlow();
        renderLogicStep(Number(card.getAttribute('data-step')));
      });
    });

    const autoFlowBtn = document.getElementById('autoFlowBtn');
    if (autoFlowBtn) {
      autoFlowBtn.addEventListener('click', toggleAutoFlow);
    }
    renderLogicStep(0);

    // 3 interactive scenes
    initScenes();
  });
})();
