/* AgentRSI Theme Controller — light/dark toggle, <kbd>D</kbd> shortcut & toast */
(() => {
  const STORAGE_KEY = "agent-rsi-theme";
  const root = document.documentElement;

  function detectInitialTheme() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") return saved;
    } catch (_) {
      // Ignore storage access errors in restricted environments
    }
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  }

  let toastTimer = null;
  function showToast(message) {
    const el = document.getElementById("global-toast");
    if (!el) return;
    el.textContent = message;
    el.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("is-visible"), 2200);
  }

  function applyTheme(theme, announce) {
    const next = theme === "dark" ? "dark" : "light";
    root.setAttribute("data-theme", next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch (_) {
      // Ignore storage failures
    }
    document.querySelectorAll("[data-theme-option]").forEach((btn) => {
      const active = btn.getAttribute("data-theme-option") === next;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
    window.dispatchEvent(new CustomEvent("agent-rsi:theme", { detail: { theme: next } }));
    if (announce) {
      showToast(next === "dark" ? "已切换到深色" : "已切换到浅色");
    }
  }

  // Apply immediately before paint to prevent theme flash
  applyTheme(detectInitialTheme(), false);

  window.AgentRSIToast = showToast;
  window.AgentRSITheme = {
    get: () => root.getAttribute("data-theme") || "light",
    set: (theme, announce = true) => applyTheme(theme, announce),
    toggle: (announce = true) => applyTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark", announce),
  };

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(root.getAttribute("data-theme") || "light", false);
    document.querySelectorAll("[data-theme-option]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const chosen = btn.getAttribute("data-theme-option");
        if (chosen && chosen !== window.AgentRSITheme.get()) {
          applyTheme(chosen, true);
        }
      });
    });

    document.addEventListener("keydown", (event) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key !== "d" && event.key !== "D") return;
      const target = event.target;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (document.querySelector("[role='dialog'][aria-modal='true']")) return;
      window.AgentRSITheme.toggle(true);
    });
  });
})();
