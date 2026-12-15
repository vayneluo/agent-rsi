'use strict';

(() => {
  const rawEl = document.getElementById('console-data');
  let state = rawEl ? JSON.parse(rawEl.textContent || '{}') : {};
  const apiToken = state.apiToken || '';
  const isLive = state.mode === 'live' && Boolean(apiToken);

  let activeTab = 'overview';
  let selectedFileKey = '';
  let fileCache = Object.create(null);
  let personalEditMode = false;
  let personalDraft = null;
  let jsonlViewMode = 'cards';
  let candSearch = '';
  let candSignal = 'all';
  let candErrorMap = Object.create(null);
  let snapshotDecisions = Object.create(null);
  let chartScope = 'combined';
  let confirmedSearch = '';
  let confirmedSignal = 'all';
  let toastTimer = null;

  const SIGNAL_LABELS = {
    correction: '显式纠偏',
    decision: '方案拍板',
    blindspot: '排障/审查盲区',
    ritual: '高频交付仪式',
  };
  const TARGET_LABELS = {
    rule: '写入个人全局规矩',
    skill: '提炼为个人技能',
    local: '写入当前项目约定',
    inbox: '记入经验备忘',
  };

  function defaultDestForCandidate(c) {
    if (c.promoted_to) return c.promoted_to;
    const t = String(c.target || '').toLowerCase();
    if (t === 'rule') return 'rules/personal.md';
    if (t === 'local') return 'local_only';
    return 'confirmed';
  }

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function utf8Bytes(str) {
    return new TextEncoder().encode(String(str ?? '')).length;
  }

  function fmtBytes(n) {
    const num = Number(n || 0);
    if (num < 1024) return `${num} B`;
    return `${(num / 1024).toFixed(1)} KB`;
  }

  function showToast(msg, isErr) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = String(msg || '');
    el.className = isErr ? 'toast show is-err' : 'toast show';
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.className = 'toast';
    }, 2800);
  }

  function showCliHint(title, cmd) {
    const bar = document.getElementById('cliHintBar');
    const tEl = document.getElementById('cliHintTitle');
    const cEl = document.getElementById('cliHintCode');
    if (!bar || !tEl || !cEl) return;
    tEl.textContent = title;
    cEl.textContent = cmd;
    bar.hidden = false;
  }

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(String(text || ''));
      showToast(label || '已复制到剪贴板', false);
    } catch (_err) {
      showToast('复制失败，请手动选中文本复制', true);
    }
  }

  function currentTheme() {
    const attr = document.documentElement.getAttribute('data-theme');
    if (attr === 'dark' || attr === 'light') return attr;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
      ? 'dark'
      : 'light';
  }

  function applyTheme(next) {
    document.documentElement.setAttribute('data-theme', next);
    try {
      localStorage.setItem('agent-rsi-console-theme', next);
    } catch (_err) {
      // ignore storage errors in sandboxed frames
    }
  }

  function toggleTheme() {
    applyTheme(currentTheme() === 'dark' ? 'light' : 'dark');
  }

  async function callApi(path, method, bodyObj) {
    const opts = {
      method: method || 'GET',
      headers: { 'X-RSI-Token': apiToken },
      cache: 'no-store',
    };
    if (bodyObj !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(bodyObj);
    }
    const resp = await fetch(path, opts);
    let data = null;
    try {
      data = await resp.json();
    } catch (_err) {
      data = { ok: false, error: `HTTP ${resp.status}` };
    }
    if (!resp.ok || (data && data.ok === false)) {
      const err = new Error((data && data.error) || `请求失败 (${resp.status})`);
      err.payload = data;
      throw err;
    }
    return data;
  }

  function applyNewState(nextState) {
    if (!nextState || typeof nextState !== 'object') return;
    state = nextState;
    fileCache = Object.create(null);
    renderAll();
  }

  function switchTab(tabId) {
    activeTab = tabId;
    document.querySelectorAll('.tab-btn').forEach((btn) => {
      const sel = btn.getAttribute('data-tab') === tabId;
      btn.setAttribute('aria-selected', sel ? 'true' : 'false');
    });
    document.querySelectorAll('.tab-panel').forEach((panel) => {
      const match = panel.getAttribute('data-panel') === tabId;
      panel.hidden = !match;
      panel.classList.toggle('is-active', match);
    });
  }

  function renderTopbar() {
    const modeEl = document.getElementById('modeBadge');
    const subEl = document.getElementById('topSubtitle');
    const healthEl = document.getElementById('healthBadge');
    const refreshBtn = document.getElementById('refreshBtn');
    const shutdownBtn = document.getElementById('shutdownBtn');

    if (modeEl) {
      modeEl.textContent = isLive ? '本地实时交互 127.0.0.1' : '离线静态快照';
      modeEl.className = isLive ? 'pill mode-pill is-live' : 'pill mode-pill';
    }
    const git = state.git || {};
    const gitPart = git.isGitRepo
      ? `Git ${git.head || 'HEAD'} (${git.clean ? 'clean' : 'dirty'})`
      : 'Git 未关联';
    if (subEl) {
      subEl.textContent = `v${state.version || '2.1.0'} · ${gitPart} · 个人空间 ${state.rsiHome || '~/.agent-rsi'}`;
    }
    const st = state.selftest || {};
    if (healthEl) {
      const ok = Boolean(st.ok);
      const passed = Number(st.passed ?? 0);
      const total = Number(st.total ?? 6);
      healthEl.textContent = ok ? `Selftest ${passed}/${total} 全绿` : `Selftest ${passed}/${total} 待处理`;
      healthEl.className = ok ? 'pill health-pill is-ok' : 'pill health-pill is-warn';
    }
    if (refreshBtn) refreshBtn.hidden = !isLive;
    if (shutdownBtn) shutdownBtn.hidden = !isLive;
  }

  const AGENT_META = {
    agy: { label: 'Antigravity', mountHint: '~/.gemini/config/plugins/agent-rsi' },
    codex: { label: 'Codex', mountHint: '~/.agents/skills + ~/.codex/AGENTS.md' },
    claude: { label: 'Claude Code', mountHint: '~/.claude/skills + ~/.claude/CLAUDE.md' },
    cursor: { label: 'Cursor', mountHint: '~/.cursor/plugins/local/agent-rsi' },
  };

  function agentStateInfo(st) {
    if (st === 'installed') return { text: '已挂载', cls: 'is-ok' };
    if (st === 'split_brain') return { text: '链接分叉', cls: 'is-danger' };
    if (st === 'partial') return { text: '部分挂载', cls: 'is-warn' };
    return { text: '未安装', cls: '' };
  }

  function renderOverview() {
    const panel = document.getElementById('panel-overview');
    if (!panel) return;
    const st = state.selftest || { ok: false, passed: 0, total: 6, checks: [] };
    const git = state.git || {};
    const agents = state.agents || {};
    const catalog = state.catalog || {};
    const statusRep = state.status || {};
    const cm = statusRep.contextMode || {};
    const cmHosts = (cm.configured || []).map(k => k === 'claude' ? 'Claude Code' : 'Codex');
    const ps = statusRep.personalSpace || {};
    const pf = ps.stagedFunnel || {};
    const pc = ps.confirmedLedger || {};
    const budgets = state.budgets || {};

    const agentKeys = ['agy', 'codex', 'claude', 'cursor'];
    const installedList = agentKeys.filter((k) => agents[k] && agents[k].state === 'installed');
    const effSkills = catalog.effectiveSkills || [];
    const projCnt = effSkills.filter((s) => s.scope === 'project').length;
    const persCnt = effSkills.filter((s) => s.scope === 'personal').length;
    const engCnt = effSkills.filter((s) => s.scope === 'engine').length;

    const allSkills = []
      .concat(statusRep.skills || [])
      .concat(ps.personalSkills || []);
    const maxLines = allSkills.reduce((m, s) => Math.max(m, Number(s.lines || 0)), 0);
    const ruleBytes = Number(budgets.combinedRuleBytes || 0);
    const ruleLimit = Number(budgets.ruleByteLimit || 24000);

    const kpi1Cls = st.ok ? 'is-ok' : 'is-warn';
    let kpi5Cls = 'is-ok';
    if (ruleBytes > ruleLimit || maxLines > 150) {
      kpi5Cls = 'is-danger';
    } else if (maxLines > 120) {
      kpi5Cls = 'is-warn';
    }
    const cleanText = git.clean ? '工作区干净' : '存在本地改动';
    const gitDesc = git.isGitRepo ? `HEAD ${git.head || '-'} · ${cleanText}` : '非 Git 目录副本';
    const cfgList = (state.configuredAgents || []).join(', ') || '未初始化';

    const agentCardsHtml = agentKeys.map((key) => {
      const info = agents[key] || { state: 'not_installed' };
      const meta = AGENT_META[key];
      const badge = agentStateInfo(info.state);
      const mountPath = info.mountPath || meta.mountHint;
      let rulesTag = '<span class="pill">规则未写入</span>';
      if (key === 'agy') {
        if (info.pluginLinked && info.configEnabled) {
          rulesTag = `<span class="pill is-ok">${info.rulesSynced ? '插件直连 + 个人规则已同步' : '插件直连规则'}</span>`;
        } else if (info.rulesSynced) {
          rulesTag = '<span class="pill is-ok">规则围栏已同步</span>';
        } else {
          rulesTag = '<span class="pill">规则未挂载</span>';
        }
      } else if (key === 'cursor') {
        rulesTag = info.pluginLinked
          ? '<span class="pill is-ok">插件直连规则</span>'
          : '<span class="pill">规则未挂载</span>';
      } else if (info.rulesSynced) {
        rulesTag = '<span class="pill is-ok">规则围栏已同步</span>';
      }
      const splits = (info.splitBrain && info.splitBrain.length)
        || (info.skills && info.skills.splitBrain && info.skills.splitBrain.length) || 0;
      const splitTag = splits > 0 ? `<span class="pill is-danger">分叉 ${splits}</span>` : '';
      return `<div class="agent-card">
        <div class="agent-card-top">
          <strong>${esc(meta.label)}</strong>
          <span class="pill ${badge.cls}">${esc(badge.text)}</span>
        </div>
        <div class="agent-path">${esc(mountPath)}</div>
        <div class="agent-meta-row">${rulesTag}${splitTag}</div>
      </div>`;
    }).join('');

    const checksHtml = (st.checks || []).map((c) => `<div class="check-row">
      <span class="check-dot ${c.ok ? 'is-ok' : 'is-fail'}">${c.ok ? '✓' : '!'}</span>
      <div class="check-body">
        <strong>${esc(c.name)}</strong>
        <span>${esc(c.detail)}</span>
        ${!c.ok && c.remediation ? `<div class="check-remedy">修复建议：${esc(c.remediation)}</div>` : ''}
      </div>
    </div>`).join('');

    const projInfo = catalog.project || {};
    const projRoot = projInfo.root || projInfo.projectRoot || '';
    const instrFiles = projInfo.instructionFiles || [];
    let projBanner = '<div class="panel-sub">未传入 <code>--project</code>，当前展示个人空间与官方底座两层生效技能。</div>';
    if (projInfo.provided && projInfo.exists === false) {
      projBanner = `<div class="panel-sub">目标项目目录不存在：<code>${esc(projRoot)}</code></div>`;
    } else if (projInfo.provided) {
      const instrNote = instrFiles.length
        ? ` · 检测到项目规范：${instrFiles.map((f) => `<code>${esc(f.path)}</code>`).join('、')}`
        : ' · 未检出额外项目规范文件';
      projBanner = `<div class="panel-sub">目标项目：<code>${esc(projRoot)}</code>${projInfo.isEngineRepo ? '（引擎源码仓）' : ''}${instrNote}</div>`;
    }

    const skillRowsHtml = effSkills.map((s) => {
      let tierBadge = '<span class="pill">Tier 3 官方</span>';
      if (s.scope === 'project') tierBadge = '<span class="pill is-accent">Tier 1 项目</span>';
      if (s.scope === 'personal') tierBadge = '<span class="pill is-indigo">Tier 2 个人</span>';
      const ov = (s.overrides && s.overrides.length)
        ? `<span class="pill is-warn">覆盖 ${esc(s.overrides.join(', '))}</span>`
        : '<span class="mono">—</span>';
      return `<tr>
        <td><code>${esc(s.id)}</code></td>
        <td>${tierBadge}</td>
        <td>${ov}</td>
        <td class="mono">${esc(s.lines)} / 120</td>
        <td class="desc-cell">${esc(s.description)}</td>
      </tr>`;
    }).join('');

    panel.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">引擎与隔离自检</div>
          <div class="kpi-val ${kpi1Cls}">${esc(st.passed)}/${esc(st.total)}</div>
          <div class="kpi-sub">${esc(gitDesc)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">已接通客户端</div>
          <div class="kpi-val">${installedList.length}/4</div>
          <div class="kpi-sub">已记录装配：${esc(cfgList)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">三层生效技能</div>
          <div class="kpi-val">${effSkills.length}</div>
          <div class="kpi-sub">项目 ${projCnt} · 个人 ${persCnt} · 官方 ${engCnt}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">个人经验台账</div>
          <div class="kpi-val">${esc(pc.total ?? 0)}</div>
          <div class="kpi-sub">待确认 ${esc(pf.pending ?? 0)}（高频重复 ${esc(pf.recurring ?? 0)}）</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">规则与技能水位</div>
          <div class="kpi-val ${kpi5Cls}">${fmtBytes(ruleBytes)}</div>
          <div class="kpi-sub">上限 ${ruleLimit} B · 技能峰值 ${maxLines}/120 行</div>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>本机客户端挂载拓扑与端到端自检</h2>
            <p class="panel-sub">只读引擎 + <code>~/.agent-rsi</code> 个人扩展统一合并挂载至各客户端，保留原有配置不覆盖。</p>
          </div>
          <div class="action-row">
            <button class="btn btn-accent" type="button" id="actSyncBtn">一键全端同步 (Sync)</button>
            <button class="btn" type="button" id="actSelftestBtn">重跑端到端自检 (Selftest)</button>
          </div>
        </div>
        <div class="agent-grid">${agentCardsHtml}</div>
        <div class="check-list">${checksHtml}</div>
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>Context Mode</h2>
            <p class="panel-sub">CLI ${esc(cm.version || (cm.cli ? '已发现' : '未发现'))} · ${cmHosts.length ? '检测到配置 ' + cmHosts.join('、') : '未发现用户级配置'}</p>
          </div>
          <div class="action-row">
            <button class="btn" type="button" id="cmDoctor">诊断命令</button>
            <button class="btn" type="button" id="cmStats">统计口令</button>
          </div>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>当前项目三层技能与规范叠加表（项目 &gt; 个人 &gt; 官方）</h2>
            ${projBanner}
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>技能 ID</th><th>生效层级</th><th>同名覆盖</th><th>行数</th><th>能力说明</th></tr></thead>
            <tbody>${skillRowsHtml || '<tr><td colspan="5">暂无技能</td></tr>'}</tbody>
          </table>
        </div>
      </div>`;

    document.getElementById('cmDoctor').addEventListener('click', () => {
      const targets = cmHosts.length ? ' --agents ' + cm.configured.join(',') : '';
      if (cm.cli) {
        showCliHint('在终端检查 MCP 和 Hooks', `python "${state.engineRoot}/scripts/rsi.py" integration status --check${targets}`);
      } else {
        showCliHint('在启用插件的客户端中运行', '/ctx-doctor');
      }
    });
    document.getElementById('cmStats').addEventListener('click', () => {
      showCliHint('在启用插件的客户端中查看上下文节省量', '/ctx-stats');
    });
    const syncBtn = document.getElementById('actSyncBtn');
    const selfBtn = document.getElementById('actSelftestBtn');
    if (syncBtn) {
      syncBtn.addEventListener('click', async () => {
        if (!isLive) {
          showCliHint('在终端运行全端同步：', `python "${state.engineRoot || '.'}/scripts/rsi.py" sync --agents auto`);
          return;
        }
        syncBtn.disabled = true;
        try {
          const res = await callApi('/api/sync', 'POST', {});
          applyNewState(res.state);
          showToast(`同步完成（${(res.actions || []).length} 项更新）`, false);
        } catch (err) {
          showToast(err.message, true);
        } finally {
          syncBtn.disabled = false;
        }
      });
    }
    if (selfBtn) {
      selfBtn.addEventListener('click', async () => {
        if (!isLive) {
          showCliHint('在终端运行端到端自检：', `python "${state.engineRoot || '.'}/scripts/rsi.py" selftest`);
          return;
        }
        selfBtn.disabled = true;
        try {
          const res = await callApi('/api/selftest', 'POST', {});
          applyNewState(res.state);
          showToast(res.ok ? '端到端自检 6/6 全部通过' : '自检发现待修复项，请查看列表', !res.ok);
        } catch (err) {
          showToast(err.message, true);
        } finally {
          selfBtn.disabled = false;
        }
      });
    }
  }

  function allListedFiles() {
    const f = state.files || {};
    return [].concat(f.personal || []).concat(f.engine || []);
  }

  function fileKeyOf(item) {
    return `${item.scope}:${item.path}`;
  }

  function ensureSelectedFile() {
    const list = allListedFiles();
    if (!list.length) {
      selectedFileKey = '';
      return null;
    }
    const found = list.find((it) => fileKeyOf(it) === selectedFileKey);
    if (found) return found;
    const preferred = list.find((it) => it.scope === 'personal' && it.path === 'rules/personal.md') || list[0];
    selectedFileKey = fileKeyOf(preferred);
    return preferred;
  }

  function parseJsonlRows(rawText) {
    return String(rawText || '')
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
      .map((l) => {
        try {
          return JSON.parse(l);
        } catch (_err) {
          return { _raw: l };
        }
      });
  }

  async function loadFileContent(item) {
    const key = fileKeyOf(item);
    if (Object.prototype.hasOwnProperty.call(fileCache, key)) {
      return fileCache[key];
    }
    if (!isLive) {
      const entry = {
        content: String(item.preview ?? ''),
        truncated: Boolean(item.previewTruncated),
      };
      fileCache[key] = entry;
      return entry;
    }
    try {
      const q = `scope=${encodeURIComponent(item.scope)}&path=${encodeURIComponent(item.path)}`;
      const res = await callApi(`/api/file?${q}`, 'GET');
      const entry = {
        content: String(res.content ?? ''),
        truncated: Boolean(res.truncated),
      };
      fileCache[key] = entry;
      return entry;
    } catch (_err) {
      return {
        content: String(item.preview ?? ''),
        truncated: Boolean(item.previewTruncated),
      };
    }
  }

  async function renderInspector(item) {
    const box = document.getElementById('fileInspectorBox');
    if (!box) return;
    if (!item) {
      box.innerHTML = '<div class="empty-state">当前没有可预览的文件；运行 bootstrap 初始化 ~/.agent-rsi 后可浏览完整个人空间资产。</div>';
      return;
    }

    const loaded = await loadFileContent(item);
    if (fileKeyOf(item) !== selectedFileKey) return;
    const isPersonalRule = item.scope === 'personal' && item.path === 'rules/personal.md';
    const scopePill = item.scope === 'personal'
      ? `<span class="pill ${item.writable ? 'is-accent' : 'is-indigo'}">${item.writable ? '个人可写' : '个人空间'}</span>`
      : '<span class="pill">引擎只读</span>';

    let controlsHtml = '';
    if (isPersonalRule && isLive) {
      controlsHtml = `<button class="btn ${personalEditMode ? '' : 'btn-accent'} btn-sm" type="button" id="toggleRuleEditBtn">${personalEditMode ? '返回预览' : '在线编辑个人偏好'}</button>`;
    } else if (item.kind === 'jsonl') {
      controlsHtml = `<button class="btn btn-sm" type="button" id="toggleJsonlModeBtn">${jsonlViewMode === 'cards' ? '查看原始行' : '切换结构化卡片'}</button>`;
    } else if (item.kind === 'sandbox_html' && isLive) {
      const fname = item.path.split('/').pop() || '';
      const url = `/sandbox/${encodeURIComponent(fname)}?token=${encodeURIComponent(apiToken)}`;
      controlsHtml = `<a class="btn btn-accent btn-sm" href="${esc(url)}" target="_blank" rel="noopener">新标签页打开回放交互沙盘</a>`;
    }

    let bodyHtml = '';
    if (isPersonalRule && personalEditMode && isLive) {
      const draft = personalDraft !== null ? personalDraft : loaded.content;
      const bytes = utf8Bytes(draft);
      const limit = Number((state.budgets && state.budgets.ruleByteLimit) || 24000);
      bodyHtml = `
        <textarea class="editor-area" id="personalRuleEditor" spellcheck="false">${esc(draft)}</textarea>
        <div class="editor-footer">
          <span class="mono" id="personalByteCounter">${bytes} / ${limit} Bytes</span>
          <div class="action-row">
            <button class="btn btn-accent" type="button" id="savePersonalRuleBtn">保存并同步到全部客户端</button>
          </div>
        </div>`;
    } else if (item.kind === 'jsonl' && jsonlViewMode === 'cards') {
      const rows = parseJsonlRows(loaded.content);
      if (!rows.length) {
        bodyHtml = '<div class="empty-state">当前账本文件为空（0 条记录）。</div>';
      } else {
        const cards = rows.map((r) => {
          if (r._raw) {
            return `<div class="jsonl-card"><code class="path-code">${esc(r._raw)}</code></div>`;
          }
          const landed = r.promoted_to ? ` · 落点 <code>${esc(r.promoted_to)}</code>` : '';
          return `<div class="jsonl-card">
              <div class="jsonl-card-top">
                <strong><code>${esc(r.id || '-')}</code> · ${esc(r.category || '')}</strong>
                <div class="agent-meta-row">
                  <span class="pill">${esc(r.signal_type || '')}</span>
                  <span class="pill">hit=${esc(r.hit_count ?? 1)}</span>
                  <span class="pill is-accent">${esc(r.status_label || r.status || '')}</span>
                </div>
              </div>
              <div>${esc(r.scenario || '')}</div>
              <div class="panel-sub">建议动作：${esc(r.action || '')}${landed}</div>
            </div>`;
        }).join('');
        bodyHtml = `<div class="jsonl-list">${cards}</div>`;
      }
    } else if (item.kind === 'sandbox_html') {
      if (isLive) {
        const fname = item.path.split('/').pop() || '';
        const url = `/sandbox/${encodeURIComponent(fname)}?token=${encodeURIComponent(apiToken)}`;
        bodyHtml = `<iframe class="sandbox-frame" sandbox="allow-scripts" src="${esc(url)}" title="${esc(fname)}"></iframe>`;
      } else if (loaded.content && !loaded.truncated) {
        bodyHtml = `<iframe class="sandbox-frame" sandbox="allow-scripts" srcdoc="${esc(loaded.content)}" title="${esc(item.path)}"></iframe>`;
      } else {
        bodyHtml = `<div class="panel-sub">静态快照模式仅内嵌文本摘要；启动实时控制台（<code>rsi.py console</code>）可直接在沙盒页签中完整回放历史交互沙盘。</div><pre class="code-viewer">${esc(loaded.content)}</pre>`;
      }
    } else {
      const hint = isPersonalRule && !isLive
        ? '<div class="panel-sub">当前为离线静态快照只读预览；运行 <code>rsi.py console --detach</code> 可在线编辑并一键同步到全部客户端。</div>'
        : '';
      const truncNote = loaded.truncated ? '<div class="panel-sub">（文件体积较大，当前仅展示前段预览）</div>' : '';
      bodyHtml = `${hint}${truncNote}<pre class="code-viewer">${esc(loaded.content)}</pre>`;
    }

    box.innerHTML = `
      <div class="inspector-head">
        <div class="inspector-title">
          <code>${esc(item.path)}</code>
          <div class="inspector-meta">${scopePill}<span>${fmtBytes(item.sizeBytes)}</span><span>更新于 ${esc(item.mtime || '-')}</span></div>
        </div>
        <div class="action-row">${controlsHtml}</div>
      </div>
      ${bodyHtml}`;

    const editBtn = document.getElementById('toggleRuleEditBtn');
    if (editBtn) {
      editBtn.addEventListener('click', () => {
        personalEditMode = !personalEditMode;
        personalDraft = personalEditMode ? loaded.content : null;
        renderInspector(item);
      });
    }
    const jsonlBtn = document.getElementById('toggleJsonlModeBtn');
    if (jsonlBtn) {
      jsonlBtn.addEventListener('click', () => {
        jsonlViewMode = jsonlViewMode === 'cards' ? 'raw' : 'cards';
        renderInspector(item);
      });
    }
    const editorEl = document.getElementById('personalRuleEditor');
    const counterEl = document.getElementById('personalByteCounter');
    const saveBtn = document.getElementById('savePersonalRuleBtn');
    if (editorEl && counterEl && saveBtn) {
      const limit = Number((state.budgets && state.budgets.ruleByteLimit) || 24000);
      editorEl.addEventListener('input', () => {
        personalDraft = editorEl.value;
        const b = utf8Bytes(personalDraft);
        counterEl.textContent = `${b} / ${limit} Bytes`;
        saveBtn.disabled = b > limit;
      });
      saveBtn.addEventListener('click', async () => {
        saveBtn.disabled = true;
        try {
          const res = await callApi('/api/personal-rules', 'POST', {
            content: editorEl.value,
            autoSync: true,
          });
          personalEditMode = false;
          personalDraft = null;
          applyNewState(res.state);
          showToast(`已保存 rules/personal.md (${res.bytes} B) 并同步客户端`, false);
        } catch (err) {
          showToast(err.message, true);
          saveBtn.disabled = false;
        }
      });
    }
  }

  function renderFiles() {
    const panel = document.getElementById('panel-files');
    if (!panel) return;
    const files = state.files || { personal: [], engine: [] };
    const current = ensureSelectedFile();

    const renderGroup = (list) => {
      if (!list.length) return '<div class="panel-sub">暂无文件</div>';
      return `<div class="file-tree-list">${list.map((f) => {
        const key = fileKeyOf(f);
        const sel = key === selectedFileKey ? 'is-selected' : '';
        return `<button class="file-item-btn ${sel}" type="button" data-fkey="${esc(key)}">
          <span class="file-item-path">${esc(f.path)}</span>
          <span class="file-item-meta"><span>${fmtBytes(f.sizeBytes)}</span><span>${esc(f.badge || f.kind)}</span></span>
        </button>`;
      }).join('')}</div>`;
    };

    panel.innerHTML = `<div class="explorer-layout">
      <aside class="file-sidebar">
        <div class="file-group-head"><span>个人进化空间 (~/.agent-rsi · 读写)</span><span>${(files.personal || []).length}</span></div>
        ${renderGroup(files.personal || [])}
        <div class="file-group-head"><span>只读引擎底座 (&lt;engine&gt; · 只读)</span><span>${(files.engine || []).length}</span></div>
        ${renderGroup(files.engine || [])}
      </aside>
      <section class="file-inspector" id="fileInspectorBox"></section>
    </div>`;

    panel.querySelectorAll('.file-item-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectedFileKey = btn.getAttribute('data-fkey') || '';
        personalEditMode = false;
        personalDraft = null;
        renderFiles();
      });
    });
    renderInspector(current);
  }

  function isStaleCandidate(row) {
    const hits = Number(row.hit_count ?? 1);
    if (hits > 1 || row.status !== 'observed') return false;
    const raw = String(row.last_seen || row.date || '');
    const ts = Date.parse(raw);
    if (Number.isNaN(ts)) return false;
    const days = (Date.now() - ts) / 86400000;
    return days > Number((state.budgets && state.budgets.staleDays) || 30);
  }

  function buildBarChartSvg(items, accentColor) {
    if (!items.length) return '<div class="empty-state">暂无经验统计数据</div>';
    const maxVal = items.reduce((m, it) => Math.max(m, it.count), 1);
    const rowH = 28;
    const h = items.length * rowH + 8;
    const bars = items.map((it, i) => {
      const y = 6 + i * rowH;
      const w = Math.max(4, Math.round((it.count / maxVal) * 210));
      return `<g transform="translate(0,${y})">
        <text x="0" y="15" fill="currentColor" font-size="11.5" font-family="var(--mono)">${esc(it.label.slice(0, 14))}</text>
        <rect x="116" y="4" width="210" height="14" rx="4" fill="currentColor" fill-opacity="0.08" />
        <rect x="116" y="4" width="${w}" height="14" rx="4" fill="${accentColor}" />
        <text x="334" y="15" fill="currentColor" font-size="11.5" font-weight="700" font-family="var(--mono)">${it.count}</text>
      </g>`;
    }).join('');
    return `<svg class="svg-chart" viewBox="0 0 365 ${h}" role="img" aria-label="统计分布图">${bars}</svg>`;
  }

  function scopedConfirmedRows() {
    const led = state.ledgers || {};
    const pers = (led.personalConfirmed || []).map((r) => Object.assign({}, r, { _origin: 'personal' }));
    const eng = (led.enginePublic || []).map((r) => Object.assign({}, r, { _origin: 'engine' }));
    if (chartScope === 'personal') return pers;
    if (chartScope === 'engine') return eng;
    const seen = new Set(pers.map((r) => r.id));
    return pers.concat(eng.filter((r) => !seen.has(r.id)));
  }

  function buildDestOptions(selected) {
    const statusRep = state.status || {};
    const ps = statusRep.personalSpace || {};
    const opts = [
      ['confirmed', '个人经验库 (observations.jsonl)'],
      ['rules/personal.md', '个人协作偏好 (rules/personal.md)'],
    ];
    (ps.personalSkills || []).forEach((s) => {
      opts.push([`skills/${s.id}/SKILL.md`, `个人技能 · ${s.id}`]);
    });
    (statusRep.skills || []).forEach((s) => {
      opts.push([`skills/${s.id}/SKILL.md`, `官方技能血缘 · ${s.id}`]);
    });
    opts.push(['local_only', '仅保留暂存区 (local_only)']);
    opts.push(['archived', '归档淘汰 (archived)']);
    return opts.map(([val, lbl]) => {
      const sel = val === selected ? ' selected' : '';
      return `<option value="${esc(val)}"${sel}>${esc(lbl)}</option>`;
    }).join('');
  }

  function buildSnapshotBatchText(pendingList) {
    const cli = [];
    const chat = [];
    pendingList.forEach((c, idx) => {
      const dest = snapshotDecisions[c.id];
      if (!dest) return;
      const n = idx + 1;
      if (dest === 'confirmed') {
        cli.push(`python "${state.engineRoot || '.'}/scripts/rsi.py" promote ${c.id} --status confirmed`);
        chat.push(`沉淀 ${n}`);
      } else if (dest === 'local_only' || dest === 'archived') {
        cli.push(`python "${state.engineRoot || '.'}/scripts/rsi.py" promote ${c.id} --status ${dest}`);
        chat.push(`${dest === 'local_only' ? '仅本地' : '归档'} ${n}`);
      } else {
        cli.push(`python "${state.engineRoot || '.'}/scripts/rsi.py" promote ${c.id} --status promoted --promoted-to ${dest}`);
        chat.push(`沉淀 ${n} -> ${dest}`);
      }
    });
    if (!cli.length) return '# 在上方候选中点选「加入批处理回执」后，此处自动生成 CLI 命令与聊天回复口令。';
    return `# 终端执行\n${cli.join('\n')}\n\n# 或直接粘贴发给 Agent\n${chat.join('；')}`;
  }

  function renderExperience() {
    const panel = document.getElementById('panel-experience');
    if (!panel) return;
    const led = state.ledgers || {};
    const allPending = (led.personalStaged || []).filter(
      (r) => r.status === 'observed' || r.status === 'recurring'
    );
    const kw = candSearch.trim().toLowerCase();
    const filteredPending = allPending.filter((r) => {
      if (candSignal !== 'all' && r.signal_type !== candSignal) return false;
      if (!kw) return true;
      const hay = `${r.id || ''} ${r.category || ''} ${r.scenario || ''} ${r.action || ''}`.toLowerCase();
      return hay.includes(kw);
    });

    let candHtml = '<div class="empty-state">当前没有匹配的待确认候选（staged.jsonl）。日常协作捕获新信号后将在此处呈现。</div>';
    if (filteredPending.length) {
      const itemsHtml = filteredPending.map((c) => {
        const hits = Number(c.hit_count ?? 1);
        const stale = isStaleCandidate(c);
        let cardCls = 'cand-card';
        if (hits >= 2) {
          cardCls = 'cand-card is-recurring';
        } else if (stale) {
          cardCls = 'cand-card is-stale';
        }
        const defDest = snapshotDecisions[c.id] || defaultDestForCandidate(c);
        const sigKey = String(c.signal_type || '');
        const sigLbl = SIGNAL_LABELS[sigKey] || sigKey;
        const targetKey = String(c.target || (sigKey === 'correction' ? 'rule' : 'inbox')).toLowerCase();
        const targetLbl = TARGET_LABELS[targetKey] || c.target || '记入经验备忘';
        const priv = Array.isArray(c.private_refs) && c.private_refs.length
          ? `<div class="private-note">私有线索（仅本地可见，沉淀时自动剥离）：${esc(c.private_refs.join('；'))}</div>`
          : '';
        const errBox = candErrorMap[c.id]
          ? `<div class="inline-error">${esc(candErrorMap[c.id])}</div>`
          : '';
        return `<div class="${cardCls}" data-obs-card="${esc(c.id)}">
          <div class="cand-head">
            <strong><code>${esc(c.id)}</code> · ${esc(c.category || '')}</strong>
            <div class="agent-meta-row">
              <span class="pill">${esc(sigLbl)}</span>
              <span class="pill">拟去向：${esc(targetLbl)}</span>
              <span class="pill ${hits >= 2 ? 'is-accent' : ''}">hit=${hits}${hits >= 2 ? ' 高频重复' : ''}</span>
              ${stale ? '<span class="pill is-warn">&gt;30d 单次待清理</span>' : ''}
            </div>
          </div>
          <div class="cand-scenario">起因：${esc(c.scenario || '')}</div>
          <div class="cand-action">后续做法：${esc(c.action || '')}</div>
          ${priv}${errBox}
          <div class="cand-controls">
            <select class="select-field" data-dest-for="${esc(c.id)}">${buildDestOptions(defDest)}</select>
            <button class="btn btn-accent btn-sm" type="button" data-promote-id="${esc(c.id)}">${isLive ? '确认执行' : '加入批处理回执'}</button>
          </div>
        </div>`;
      }).join('');
      candHtml = `<div class="cand-list">${itemsHtml}</div>`;
    }

    const rowsForStats = scopedConfirmedRows();
    const sigCounts = ['correction', 'decision', 'blindspot', 'ritual'].map((sig) => ({
      label: sig,
      count: rowsForStats.filter((r) => r.signal_type === sig).length,
    }));
    const catMap = new Map();
    rowsForStats.forEach((r) => {
      const k = String(r.category || '未分类');
      catMap.set(k, (catMap.get(k) || 0) + 1);
    });
    const topCats = Array.from(catMap.entries())
      .map(([label, count]) => ({ label, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 6);

    const lineageMap = new Map();
    rowsForStats.forEach((r) => {
      if (!r.promoted_to) return;
      const target = String(r.promoted_to);
      if (!lineageMap.has(target)) lineageMap.set(target, []);
      lineageMap.get(target).push(r);
    });
    const lineageHtml = lineageMap.size
      ? `<div class="lineage-grid">${Array.from(lineageMap.entries()).map(([target, list]) => `<div class="lineage-card">
          <div class="lineage-obs-wrap">${list.map((o) => `<button class="obs-chip" type="button" data-jump-obs="${esc(o.id)}" title="${esc(o.scenario || '')}">${esc(o.id)}</button>`).join('')}</div>
          <div class="lineage-arrow" aria-hidden="true">→</div>
          <div class="lineage-target"><code>${esc(target)}</code><span class="pill is-accent">${list.length} 条血缘</span></div>
        </div>`).join('')}</div>`
      : '<div class="empty-state">当前范围内尚无记录了落点路径（promoted_to）的进化血缘条目。</div>';

    const cKw = confirmedSearch.trim().toLowerCase();
    const filteredObs = rowsForStats.filter((o) => {
      if (confirmedSignal !== 'all' && o.signal_type !== confirmedSignal) return false;
      if (!cKw) return true;
      const hay = `${o.id || ''} ${o.category || ''} ${o.scenario || ''} ${o.action || ''} ${o.promoted_to || ''}`.toLowerCase();
      return hay.includes(cKw);
    });

    const snapshotBox = !isLive
      ? `<pre class="code-viewer" id="snapshotBatchBox">${esc(buildSnapshotBatchText(allPending))}</pre>
         <div class="action-row"><button class="btn btn-accent btn-sm" type="button" id="copySnapshotBatchBtn">复制批处理命令与聊天口令</button></div>`
      : '';

    panel.innerHTML = `
      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>待确认经验候选批阅（~/.agent-rsi/learning/staged.jsonl）</h2>
            <p class="panel-sub">共 ${allPending.length} 条待裁决；沉淀时自动执行敏感词防泄密扫描并剥离本地 private_refs。</p>
          </div>
          <div class="filter-bar">
            <input class="input-field" type="search" id="candSearchInput" placeholder="筛选待确认候选..." value="${esc(candSearch)}" />
            <select class="select-field" id="candSignalSelect">
              <option value="all"${candSignal === 'all' ? ' selected' : ''}>全部信号</option>
              <option value="correction"${candSignal === 'correction' ? ' selected' : ''}>correction</option>
              <option value="decision"${candSignal === 'decision' ? ' selected' : ''}>decision</option>
              <option value="blindspot"${candSignal === 'blindspot' ? ' selected' : ''}>blindspot</option>
              <option value="ritual"${candSignal === 'ritual' ? ' selected' : ''}>ritual</option>
            </select>
          </div>
        </div>
        ${candHtml}
        ${snapshotBox}
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>信号分布与「观察 → 规则/技能」进化血缘图谱</h2>
            <p class="panel-sub">追踪每一条高信噪比经验最终塑造了哪份协作规则或技能资产。</p>
          </div>
          <div class="chip-group">
            <button class="chip-btn" type="button" data-scope="combined" aria-pressed="${chartScope === 'combined' ? 'true' : 'false'}">个人空间 + 官方基线</button>
            <button class="chip-btn" type="button" data-scope="personal" aria-pressed="${chartScope === 'personal' ? 'true' : 'false'}">仅看个人空间</button>
            <button class="chip-btn" type="button" data-scope="engine" aria-pressed="${chartScope === 'engine' ? 'true' : 'false'}">仅看官方基线</button>
          </div>
        </div>
        <div class="chart-grid">
          <div class="chart-box"><h3>采样信号分布 (${rowsForStats.length})</h3>${buildBarChartSvg(sigCounts, 'var(--accent)')}</div>
          <div class="chart-box"><h3>高频类别 Top 6</h3>${buildBarChartSvg(topCats, 'var(--accent-2)')}</div>
        </div>
        ${lineageHtml}
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <h2>已确认经验检索表 (${filteredObs.length}/${rowsForStats.length})</h2>
          <div class="filter-bar">
            <input class="input-field" type="search" id="obsSearchInput" placeholder="按编号、类别、场景、动作或落点检索..." value="${esc(confirmedSearch)}" />
            <select class="select-field" id="obsSignalSelect">
              <option value="all"${confirmedSignal === 'all' ? ' selected' : ''}>全部信号</option>
              <option value="correction"${confirmedSignal === 'correction' ? ' selected' : ''}>correction</option>
              <option value="decision"${confirmedSignal === 'decision' ? ' selected' : ''}>decision</option>
              <option value="blindspot"${confirmedSignal === 'blindspot' ? ' selected' : ''}>blindspot</option>
              <option value="ritual"${confirmedSignal === 'ritual' ? ' selected' : ''}>ritual</option>
            </select>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>编号 / 来源</th><th>类别 / 信号</th><th>脱敏场景</th><th>建议动作与进化落点</th></tr></thead>
            <tbody>${filteredObs.map((o) => `<tr>
              <td class="mono"><code>${esc(o.id)}</code><br/><span class="pill">${o._origin === 'personal' ? '个人' : '官方'}</span></td>
              <td>${esc(o.category || '')}<br/><span class="pill">${esc(o.signal_type || '')}</span></td>
              <td class="desc-cell">${esc(o.scenario || '')}</td>
              <td class="desc-cell">${esc(o.action || '')}${o.promoted_to ? `<br/><code>→ ${esc(o.promoted_to)}</code>` : ''}</td>
            </tr>`).join('') || '<tr><td colspan="4">无匹配记录</td></tr>'}</tbody>
          </table>
        </div>
      </div>`;

    bindExperienceEvents(panel, allPending);
  }

  function bindExperienceEvents(panel, allPending) {
    const cInput = document.getElementById('candSearchInput');
    const cSel = document.getElementById('candSignalSelect');
    const oInput = document.getElementById('obsSearchInput');
    const oSel = document.getElementById('obsSignalSelect');

    if (cInput) {
      cInput.addEventListener('input', () => {
        candSearch = cInput.value;
        renderExperience();
      });
    }
    if (cSel) {
      cSel.addEventListener('change', () => {
        candSignal = cSel.value;
        renderExperience();
      });
    }
    if (oInput) {
      oInput.addEventListener('input', () => {
        confirmedSearch = oInput.value;
        renderExperience();
      });
    }
    if (oSel) {
      oSel.addEventListener('change', () => {
        confirmedSignal = oSel.value;
        renderExperience();
      });
    }

    panel.querySelectorAll('.chip-btn[data-scope]').forEach((btn) => {
      btn.addEventListener('click', () => {
        chartScope = btn.getAttribute('data-scope') || 'combined';
        renderExperience();
      });
    });

    panel.querySelectorAll('.obs-chip[data-jump-obs]').forEach((chip) => {
      chip.addEventListener('click', () => {
        confirmedSearch = chip.getAttribute('data-jump-obs') || '';
        renderExperience();
      });
    });

    panel.querySelectorAll('[data-promote-id]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const obsId = btn.getAttribute('data-promote-id') || '';
        const selEl = panel.querySelector(`[data-dest-for="${CSS.escape(obsId)}"]`);
        const dest = selEl ? selEl.value : 'confirmed';
        if (!isLive) {
          snapshotDecisions[obsId] = dest;
          const box = document.getElementById('snapshotBatchBox');
          if (box) box.textContent = buildSnapshotBatchText(allPending);
          showToast(`已将 ${obsId} 加入批处理回执`, false);
          return;
        }
        let statusVal = 'confirmed';
        let promotedTo = null;
        if (dest === 'local_only' || dest === 'archived') {
          statusVal = dest;
        } else if (dest !== 'confirmed') {
          statusVal = 'promoted';
          promotedTo = dest;
        }
        btn.disabled = true;
        delete candErrorMap[obsId];
        try {
          const res = await callApi('/api/promote', 'POST', {
            obsId,
            status: statusVal,
            promotedTo,
          });
          applyNewState(res.state);
          showToast(`已完成裁决：${obsId} → ${statusVal}`, false);
        } catch (err) {
          candErrorMap[obsId] = err.message;
          if (err.payload && err.payload.state) {
            state = err.payload.state;
          }
          renderExperience();
          showToast('操作被防泄密或状态校验拦截，请查看卡片提示', true);
        }
      });
    });

    const copyBtn = document.getElementById('copySnapshotBatchBtn');
    if (copyBtn) {
      copyBtn.addEventListener('click', () => {
        copyText(buildSnapshotBatchText(allPending), '已复制批处理命令与聊天口令');
      });
    }
  }

  function budgetMeterInfo(val, softLimit, hardLimit) {
    if (val > hardLimit) return { label: '超限告警', pillCls: 'is-danger', barCls: 'is-danger' };
    if (val > softLimit) return { label: '超过软上限', pillCls: 'is-warn', barCls: 'is-warn' };
    if (val >= softLimit * 0.85) return { label: '接近软上限', pillCls: 'is-warn', barCls: 'is-warn' };
    return { label: '健康', pillCls: 'is-ok', barCls: '' };
  }

  function renderBudgets() {
    const panel = document.getElementById('panel-budgets');
    if (!panel) return;
    const budgets = state.budgets || {};
    const statusRep = state.status || {};
    const ps = statusRep.personalSpace || {};
    const pf = ps.stagedFunnel || {};

    const ruleLimit = Number(budgets.ruleByteLimit || 24000);
    const engBytes = Number(budgets.engineRuleBytes || 0);
    const persBytes = Number(budgets.personalRuleActiveBytes || 0);
    const totalRuleBytes = Number(budgets.combinedRuleBytes || (engBytes + persBytes));
    const rulePct = Math.min(100, Math.round((totalRuleBytes / ruleLimit) * 100));
    const ruleHealth = budgetMeterInfo(totalRuleBytes, Math.round(ruleLimit * 0.85), ruleLimit);

    const softLine = Number(budgets.skillSoftLineLimit || 120);
    const hardLine = Number(budgets.skillHardLineLimit || 150);
    const allSkills = []
      .concat((ps.personalSkills || []).map((s) => Object.assign({}, s, { _tier: '个人技能' })))
      .concat((statusRep.skills || []).map((s) => Object.assign({}, s, { _tier: '官方引擎' })));

    const skillBarsHtml = allSkills.map((s) => {
      const lines = Number(s.lines || 0);
      const pct = Math.min(100, Math.round((lines / hardLine) * 100));
      const info = budgetMeterInfo(lines, softLine, hardLine);
      const refs = Array.isArray(s.references) ? s.references.length : 0;
      const lin = Number(s.promotedCount || 0);
      return `<div class="budget-row">
        <div class="budget-row-top">
          <div><strong><code>${esc(s.id)}</code></strong> <span class="pill">${esc(s._tier)}</span></div>
          <div class="agent-meta-row">
            <span class="mono">${lines} / ${softLine} 行 (硬上限 ${hardLine})</span>
            <span class="pill">refs=${refs}</span>
            <span class="pill">血缘=${lin}</span>
            <span class="pill ${info.pillCls}">${info.label}</span>
          </div>
        </div>
        <div class="meter-track"><div class="meter-fill ${info.barCls}" style="width:${pct}%"></div></div>
      </div>`;
    }).join('');

    const staleCnt = Number(pf.staleOver30d || 0);
    const staleCls = staleCnt > 0 ? 'is-warn' : 'is-ok';

    panel.innerHTML = `
      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>全局协作规则体积预算（上限 ${ruleLimit} Bytes）</h2>
            <p class="panel-sub">控制常驻上下文体积，避免协作规则膨胀挤占业务推理空间。</p>
          </div>
          <span class="pill ${ruleHealth.pillCls}">${ruleHealth.label} · ${rulePct}%</span>
        </div>
        <div class="budget-row">
          <div class="budget-row-top">
            <span>官方 <code>rules/AGENTS.md</code> (${fmtBytes(engBytes)}) + 个人有效偏好 <code>rules/personal.md</code> (${fmtBytes(persBytes)})</span>
            <strong class="mono">${totalRuleBytes} / ${ruleLimit} Bytes</strong>
          </div>
          <div class="meter-track"><div class="meter-fill ${ruleHealth.barCls}" style="width:${rulePct}%"></div></div>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>技能文件行数水位（软上限 ${softLine} 行 · 硬上限 ${hardLine} 行）</h2>
            <p class="panel-sub">超限时应将长参考材料拆入同目录 <code>references/</code> 按需加载。</p>
          </div>
        </div>
        <div class="budget-list">${skillBarsHtml || '<div class="empty-state">暂无技能数据</div>'}</div>
      </div>

      <div class="panel-card">
        <div class="panel-head">
          <div>
            <h2>暂存观察防腐化巡检（超过 ${Number(budgets.staleDays || 30)} 天单次命中）</h2>
            <p class="panel-sub">长期未重现的单次偶发观察建议定期归档，保持复盘高信噪比。</p>
          </div>
          <span class="pill ${staleCls}">${staleCnt === 0 ? '0 条陈旧项 · 清爽' : `${staleCnt} 条待归档`}</span>
        </div>
      </div>`;
  }

  function renderAll() {
    renderTopbar();
    renderOverview();
    renderFiles();
    renderExperience();
    renderBudgets();
    switchTab(activeTab);
  }

  function init() {
    try {
      const saved = localStorage.getItem('agent-rsi-console-theme');
      if (saved === 'light' || saved === 'dark') {
        document.documentElement.setAttribute('data-theme', saved);
      }
    } catch (_err) {
      // ignore storage errors
    }

    if (isLive && window.history && typeof window.history.replaceState === 'function') {
      try {
        const cleanUrl = new URL(window.location.href);
        if (cleanUrl.searchParams.has('token')) {
          cleanUrl.searchParams.delete('token');
          const nextHref = cleanUrl.pathname + (cleanUrl.search || '') + (cleanUrl.hash || '');
          window.history.replaceState(null, '', nextHref);
        }
      } catch (_err) {
        // ignore URL cleanup errors
      }
    }

    document.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        switchTab(btn.getAttribute('data-tab') || 'overview');
      });
    });

    const themeBtn = document.getElementById('themeToggleBtn');
    if (themeBtn) themeBtn.addEventListener('click', toggleTheme);

    document.addEventListener('keydown', (ev) => {
      if (ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : '';
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || (ev.target && ev.target.isContentEditable)) {
        return;
      }
      if (ev.key === 'd' || ev.key === 'D') {
        toggleTheme();
      }
    });

    const hintCopyBtn = document.getElementById('cliHintCopyBtn');
    const hintCloseBtn = document.getElementById('cliHintCloseBtn');
    if (hintCopyBtn) {
      hintCopyBtn.addEventListener('click', () => {
        const codeEl = document.getElementById('cliHintCode');
        copyText(codeEl ? codeEl.textContent : '', '命令已复制');
      });
    }
    if (hintCloseBtn) {
      hintCloseBtn.addEventListener('click', () => {
        const bar = document.getElementById('cliHintBar');
        if (bar) bar.hidden = true;
      });
    }

    const refreshBtn = document.getElementById('refreshBtn');
    if (refreshBtn) {
      refreshBtn.addEventListener('click', async () => {
        if (!isLive) return;
        refreshBtn.disabled = true;
        try {
          const fresh = await callApi('/api/state', 'GET');
          applyNewState(fresh.state || fresh);
          showToast('状态已刷新', false);
        } catch (err) {
          showToast(err.message, true);
        } finally {
          refreshBtn.disabled = false;
        }
      });
    }

    const shutdownBtn = document.getElementById('shutdownBtn');
    if (shutdownBtn) {
      shutdownBtn.addEventListener('click', async () => {
        if (!isLive) return;
        shutdownBtn.disabled = true;
        try {
          await callApi('/api/shutdown', 'POST', {});
          const modeEl = document.getElementById('modeBadge');
          if (modeEl) {
            modeEl.textContent = '本地服务已关闭';
            modeEl.className = 'pill mode-pill';
          }
          showToast('本地控制台服务已安全退出', false);
        } catch (err) {
          showToast(err.message, true);
          shutdownBtn.disabled = false;
        }
      });
    }

    if (isLive) {
      setInterval(() => {
        callApi('/api/heartbeat', 'POST', {}).catch(() => {});
      }, 45000);
    }

    renderAll();
  }

  init();
})();
