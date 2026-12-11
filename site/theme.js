/* AgentRSI Theme Controller — light/dark switch, <kbd>D</kbd> shortcut & toast */
(function () {
  'use strict';

  const STORAGE_KEY = 'agent-rsi-theme';
  const root = document.documentElement;
  const schemeMeta = document.querySelector('meta[name="color-scheme"]');
  let toastTimer = null;

  function detectInitialTheme() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === 'light' || saved === 'dark') return saved;
    } catch (_) {
      // Ignore storage access restrictions
    }
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark';
    }
    return 'light';
  }

  function showToast(message, isError) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.dataset.tone = isError ? 'err' : 'ok';
    el.innerHTML =
      (isError
        ? '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>'
        : '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M 4 12.5 L 9 17.5 L 20 6.5"/></svg>') +
      '<span></span>';
    const label = el.querySelector('span');
    if (label) label.textContent = message;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.classList.remove('show');
    }, 2200);
  }

  function syncThemeButtons(theme) {
    const lightBtn = document.getElementById('themeLight');
    const darkBtn = document.getElementById('themeDark');
    if (lightBtn) lightBtn.setAttribute('aria-pressed', String(theme === 'light'));
    if (darkBtn) darkBtn.setAttribute('aria-pressed', String(theme === 'dark'));
  }

  function applyTheme(theme, announce) {
    const next = theme === 'dark' ? 'dark' : 'light';
    root.setAttribute('data-theme', next);
    const meta = schemeMeta || document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = next;
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch (_) {
      // Ignore storage write errors
    }
    syncThemeButtons(next);
    window.dispatchEvent(new CustomEvent('agent-rsi:theme', { detail: { theme: next } }));
    if (announce) {
      showToast(next === 'dark' ? '已切换到深色' : '已切换到浅色');
    }
  }

  // Apply immediately before first paint to avoid theme flicker
  applyTheme(detectInitialTheme(), false);

  window.AgentRSIToast = showToast;
  window.AgentRSITheme = {
    get() {
      return root.getAttribute('data-theme') || 'light';
    },
    set(theme, announce) {
      applyTheme(theme, announce !== false);
    },
    toggle(announce) {
      const cur = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      applyTheme(cur, announce !== false);
    },
  };

  document.addEventListener('DOMContentLoaded', () => {
    syncThemeButtons(window.AgentRSITheme.get());

    const lightBtn = document.getElementById('themeLight');
    const darkBtn = document.getElementById('themeDark');
    if (lightBtn) {
      lightBtn.addEventListener('click', () => {
        if (window.AgentRSITheme.get() !== 'light') applyTheme('light', true);
      });
    }
    if (darkBtn) {
      darkBtn.addEventListener('click', () => {
        if (window.AgentRSITheme.get() !== 'dark') applyTheme('dark', true);
      });
    }

    document.addEventListener('keydown', (event) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key !== 'd' && event.key !== 'D') return;
      const target = event.target;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }
      const scrim = document.getElementById('promptModal');
      if (scrim && (!scrim.hidden || scrim.classList.contains('open'))) return;
      window.AgentRSITheme.toggle(true);
    });
  });
})();
