#!/usr/bin/env python3
"""AgentRSI 2.2 cross-platform CLI.

Stdlib-only Python 3.10+ tooling with physical isolation between the read-only
engine repo and the user's personal evolution space (~/.agent-rsi/), covering
bootstrap, end-to-end selftest, dual-layer RSI ledgers, privacy/budget doctor,
zero-backend OpenUI sandbox rendering, triage dashboard, and multi-agent sync.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import html as html_lib
import http.server
import io
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants & Policy Caps
# ---------------------------------------------------------------------------

STATUS_LABELS: dict[str, str] = {
    "observed": "单次观察",
    "recurring": "重复观察",
    "confirmed": "已确认",
    "promoted": "已沉淀",
    "local_only": "仅本地",
    "archived": "已归档",
}
SIGNAL_LABELS: dict[str, str] = {
    "correction": "显式纠偏",
    "decision": "方案拍板",
    "blindspot": "排障/审查盲区",
    "ritual": "高频交付仪式",
}
TARGET_LABELS: dict[str, str] = {
    "rule": "写入个人全局规矩",
    "skill": "提炼为个人技能",
    "local": "写入当前项目约定",
    "inbox": "记入经验备忘",
}

VERSION = "2.2.0"
RSI_HOME_ENV = "AGENT_RSI_HOME"
CANONICAL_AGENTS: tuple[str, ...] = ("agy", "codex", "claude", "cursor")
VALID_SIGNALS: tuple[str, ...] = ("correction", "decision", "blindspot", "ritual")
RULE_BYTE_LIMIT = 24_000
SKILL_SOFT_LINE_LIMIT = 120
SKILL_HARD_LINE_LIMIT = 150
STALE_DAYS = 30
CORE_ENGINE_SKILLS: tuple[str, ...] = (
    "ask-agent-rsi",
    "rsi-console",
    "rsi-steward",
    "openui-workbench",
    "jira-issue-delivery",
    "design-director",
)
ENGINE_CATALOG_REL = "skills/ask-agent-rsi/references/engine-catalog.md"
CORE_OUI_TEMPLATES: tuple[str, ...] = (
    "architecture-tradeoff.oui",
    "ui-refactor-sandbox.oui",
    "rsi-batch-review.oui",
)
CORE_CONSOLE_ASSETS: tuple[str, ...] = (
    "index.html",
    "console.css",
    "console.js",
)

PLUGIN_NAME = "agent-rsi"
LEGACY_PLUGIN_NAME = "agent-toolbox"
FENCE_BEGIN = "<!-- agent-rsi:begin -->"
FENCE_END = "<!-- agent-rsi:end -->"
LEGACY_FENCE_BEGIN = "<!-- agent-toolbox:begin -->"
LEGACY_FENCE_END = "<!-- agent-toolbox:end -->"
LEGACY_SECTION_HEADING = "## 工作习惯与经验沉淀"

TICKET_ALLOWLIST: frozenset[str] = frozenset(
    {
        "OBS",
        "UTF",
        "SHA",
        "ISO",
        "RFC",
        "CVE",
        "HTTP",
        "CSS",
        "JDK",
        "PEP",
        "IEEE",
        "ANSI",
        "ASCII",
        "AES",
        "RSA",
        "ECDSA",
        "TLS",
        "WSL",
        "API",
        "CLI",
        "MCP",
        "ADR",
        "RSI",
        "UI",
        "SKU",
        "L1",
        "L2",
        "L3",
    }
)

RE_TICKET = re.compile(r"\b([A-Z]{2,10})-(\d+)\b")
RE_WIN_PATH = re.compile(r"(?:[Cc]:\\Users\\|[Dd]:\\dev\\)[^\s\"'`<>]*")
RE_POSIX_PATH = re.compile(
    r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9._-]+(?:/[^\s\"'`<>]*)?"
)
RE_PRIVATE_IP = re.compile(
    r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
)
RE_INTERNAL_HOST = re.compile(
    r"\b[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:internal|corp)\b",
    re.IGNORECASE,
)
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("secret-sk-th", re.compile(r"\bsk-th-[A-Za-z0-9_-]{12,}\b")),
    ("secret-sk", re.compile(r"\bsk-[A-Za-z0-9]{16,}\b")),
    ("secret-ghp", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("secret-aws", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("secret-privkey", re.compile(r"-{5}BEGIN [A-Z ]*PRIVATE KEY-{5}")),
)
LEAK_KINDS: frozenset[str] = frozenset(
    {
        "ticket_key",
        "local_path",
        "private_ip",
        "internal_host",
        "tracked_local_file",
    }
    | {rule_id for rule_id, _ in SECRET_PATTERNS}
)

RSI_HOME_GITIGNORE = """# AgentRSI 个人进化空间默认忽略项
engine/
catalog.md
sandboxes/*.html
learning/dashboard.html
learning/console.html
*.tmp
.selftest-*
.console-*
.DS_Store
Thumbs.db
"""

RSI_HOME_README = """# AgentRSI 个人进化空间（`~/.agent-rsi/`）

本目录与只读的 `agent-rsi` 开源引擎彻底隔离，专门保存仅属于你的个人协作偏好、日常经验与专属技能，不会污染开源引擎仓库或任何业务代码仓。

## 目录分工

- `rules/personal.md`：追加你的个人协作偏好，`bootstrap` / `sync` 时自动合并进已接入客户端的托管规则围栏。
- `skills/<skill-name>/SKILL.md`：存放你新沉淀的个人专属技能，自动跨客户端挂载共享。
- `learning/staged.jsonl`：日常任务中静默暂存的待确认观察，可保留私有排障线索。
- `learning/observations.jsonl`：经你确认的个人经验台账；`learning/inbox.md` 与 `learning/dashboard.html` 为自动派生视图。
- `sandboxes/`：`render-ui` 默认输出的离线交互拍板沙盘 HTML（已被 `.gitignore` 忽略）。
- `catalog.md`：由 `bootstrap` / `update` / `sync` 自动刷新的本机能力与技能目录快照（已被 `.gitignore` 忽略）。
- `config.json`：记录引擎路径与已装配客户端清单。

## 可选：关联你自己的私有 Git 仓库跨电脑同步

如需在多台电脑间同步个人偏好与技能，可将本目录初始化为**私有** Git 仓库（`engine/` 已被默认忽略）：

```sh
cd ~/.agent-rsi
git init
git add .
git commit -m "chore: 初始化个人 AgentRSI 空间"
git remote add origin <your-private-git-repo-url>
git push -u origin main
```
"""

RSI_HOME_PERSONAL_RULES = """<!-- AgentRSI 个人协作偏好（仅保留在本机 ~/.agent-rsi/rules/personal.md）
在此注释下方追加你的个人规则，运行 bootstrap 或 sync 时会自动合并到各客户端的托管规则围栏中。

示例：
- 回复默认使用简洁中文，优先给出结论与验证命令。
- 涉及接口或数据结构演进时，先确认历史数据兼容边界再动手。
-->
"""

SKIP_DIRS: frozenset[str] = frozenset(
    {".git", "__pycache__", "node_modules", "dist", ".pytest_cache"}
)
LOCAL_SUFFIXES: tuple[str, ...] = (
    ".local.md",
    ".local.jsonl",
    ".local.json",
    ".local.html",
    ".local.oui",
)
PREFERRED_SKILL_ORDER: tuple[str, ...] = (
    "ask-agent-rsi",
    "rsi-console",
    "rsi-steward",
    "openui-workbench",
    "jira-issue-delivery",
    "design-director",
)

# ---------------------------------------------------------------------------
# Helpers: IO, Frontmatter, JSONL, Links
# ---------------------------------------------------------------------------


def configure_stdio() -> None:
    """Ensure UTF-8 output on Windows consoles without crashing."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def norm_resolved_path(path: Path) -> Path:
    return Path(os.path.normcase(os.path.realpath(path)))


def is_same_or_subpath(child: Path, parent: Path) -> bool:
    c = norm_resolved_path(child)
    p = norm_resolved_path(parent)
    return c == p or p in c.parents


def validate_rsi_home(engine_root: Path, rsi_home: Path) -> str | None:
    """Reject rsi_home located inside (or equal to) engine_root.

    The reverse layout (engine_root nested inside rsi_home, e.g. ~/.agent-rsi/engine)
    is the standard user installation layout and is explicitly allowed.
    """
    if is_same_or_subpath(rsi_home, engine_root):
        return (
            f"隔离边界校验失败：个人进化空间 rsi_home ({rsi_home}) 不能位于只读引擎目录 "
            f"({engine_root}) 内部或与其重合，请使用 ~/.agent-rsi 等独立路径。"
        )
    return None


def resolve_home_dir(args: argparse.Namespace) -> Path:
    home_arg = getattr(args, "home", None)
    if home_arg:
        return Path(home_arg).expanduser().resolve()
    return Path.home().resolve()


def resolve_rsi_home(args: argparse.Namespace, home_dir: Path | None = None) -> Path:
    cli_val = getattr(args, "rsi_home", None)
    if cli_val:
        return Path(cli_val).expanduser().resolve()
    env_val = os.environ.get(RSI_HOME_ENV, "").strip()
    if env_val:
        return Path(env_val).expanduser().resolve()
    base_home = home_dir if home_dir is not None else resolve_home_dir(args)
    return (base_home / ".agent-rsi").resolve()


def strip_html_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for idx, raw in enumerate(read_text(path).splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{idx}: invalid JSON ({exc})") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"{path}:{idx}: expected JSON object")
        rows.append(obj)
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    lines = [json.dumps(row, ensure_ascii=False) for row in rows]
    text = ("\n".join(lines) + "\n") if lines else ""
    write_text(path, text)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse minimal YAML frontmatter (single-line keys & block scalars >, >-, |, |-)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, text

    meta: dict[str, str] = {}
    fm_lines = lines[1:end_idx]
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        if not line.strip() or line.lstrip().startswith("#") or line[0].isspace():
            i += 1
            continue
        if ":" not in line:
            i += 1
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            i += 1
            continue

        if val in (">", ">-", ">+", "|", "|-", "|+"):
            is_folded = val.startswith(">")
            block_lines: list[str] = []
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if nxt == "" or nxt.isspace():
                    block_lines.append("")
                    i += 1
                elif nxt[0].isspace():
                    block_lines.append(nxt)
                    i += 1
                else:
                    break
            while block_lines and block_lines[-1] == "":
                block_lines.pop()
            non_empty = [bl for bl in block_lines if bl.strip()]
            min_indent = (
                min(len(bl) - len(bl.lstrip(" ")) for bl in non_empty)
                if non_empty
                else 0
            )
            dedented = [
                bl[min_indent:] if len(bl) >= min_indent else ""
                for bl in block_lines
            ]
            if is_folded:
                paragraphs: list[str] = []
                cur_para: list[str] = []
                for dl in dedented:
                    if dl == "":
                        if cur_para:
                            paragraphs.append(" ".join(cur_para))
                            cur_para = []
                    else:
                        cur_para.append(dl.strip())
                if cur_para:
                    paragraphs.append(" ".join(cur_para))
                meta[key] = "\n\n".join(paragraphs)
            else:
                meta[key] = "\n".join(dedented)
            continue

        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        meta[key] = val
        i += 1

    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return meta, body


def is_local_private_file(path: Path) -> bool:
    name = path.name.lower()
    if name == ".env" or name.startswith(".env."):
        return True
    return any(name.endswith(sfx) for sfx in LOCAL_SUFFIXES)


def is_link_or_junction(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return False
    # Windows junction / reparse point check
    reparse_tag = getattr(st, "st_reparse_tag", 0)
    if reparse_tag:
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & 0x0400)  # FILE_ATTRIBUTE_REPARSE_POINT


def resolve_link_target(path: Path) -> Path | None:
    try:
        return Path(os.path.realpath(path))
    except OSError:
        return None


def same_resolved_path(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(
            os.path.realpath(b)
        )
    except OSError:
        return False


def remove_link_only(link_path: Path) -> None:
    """Remove a symlink or Windows junction without touching target contents."""
    if os.name == "nt":
        is_dir_attr = False
        try:
            is_dir_attr = bool(
                getattr(os.lstat(link_path), "st_file_attributes", 0) & 0x10
            )
        except OSError:
            pass
        if not link_path.is_symlink() or is_dir_attr:
            try:
                os.rmdir(link_path)
                return
            except NotADirectoryError:
                pass
    link_path.unlink()


def create_dir_link(link_path: Path, target_path: Path) -> None:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"mklink /J failed ({link_path} -> {target_path}): "
                f"{(proc.stderr or proc.stdout).strip()}"
            )
    else:
        os.symlink(target_path, link_path, target_is_directory=True)


# ---------------------------------------------------------------------------
# Leak Scanner & Budget Inspector
# ---------------------------------------------------------------------------


def scan_text_for_leaks(text: str, source_label: str) -> list[dict[str, Any]]:
    """Return a list of leak findings in plain text."""
    findings: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for match in RE_TICKET.finditer(line):
            prefix = match.group(1)
            if prefix not in TICKET_ALLOWLIST:
                findings.append(
                    {
                        "kind": "ticket_key",
                        "file": source_label,
                        "line": lineno,
                        "sample": match.group(0),
                        "message": f"疑似内部工单号: {match.group(0)}",
                    }
                )
        for match in RE_WIN_PATH.finditer(line):
            findings.append(
                {
                    "kind": "local_path",
                    "file": source_label,
                    "line": lineno,
                    "sample": match.group(0),
                    "message": f"疑似本机绝对路径: {match.group(0)}",
                }
            )
        for match in RE_POSIX_PATH.finditer(line):
            findings.append(
                {
                    "kind": "local_path",
                    "file": source_label,
                    "line": lineno,
                    "sample": match.group(0),
                    "message": f"疑似本机用户路径: {match.group(0)}",
                }
            )
        for match in RE_PRIVATE_IP.finditer(line):
            findings.append(
                {
                    "kind": "private_ip",
                    "file": source_label,
                    "line": lineno,
                    "sample": match.group(0),
                    "message": f"疑似私网 IP 字面量: {match.group(0)}",
                }
            )
        for match in RE_INTERNAL_HOST.finditer(line):
            findings.append(
                {
                    "kind": "internal_host",
                    "file": source_label,
                    "line": lineno,
                    "sample": match.group(0),
                    "message": f"疑似内网域名: {match.group(0)}",
                }
            )
        for rule_id, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(line):
                redacted = match.group(0)[:8] + "..."
                findings.append(
                    {
                        "kind": rule_id,
                        "file": source_label,
                        "line": lineno,
                        "sample": redacted,
                        "message": f"疑似密钥或私钥内容 ({rule_id})",
                    }
                )
    return findings


def collect_skills_from_dir(
    skills_dir: Path, observations: list[dict[str, Any]], scope: str = "engine"
) -> list[dict[str, Any]]:
    if not skills_dir.exists():
        return []
    found: dict[str, dict[str, Any]] = {}
    for child in sorted(skills_dir.iterdir()):
        if not child.is_dir():
            continue
        skill_md = child / "SKILL.md"
        if not skill_md.exists():
            continue
        raw = read_text(skill_md)
        meta, _ = parse_frontmatter(raw)
        lines = len(raw.splitlines())
        byte_size = len(raw.encode("utf-8"))
        if lines > SKILL_HARD_LINE_LIMIT:
            health = "over"
        elif lines > SKILL_SOFT_LINE_LIMIT:
            health = "warn"
        else:
            health = "ok"
        rel_dir = f"skills/{child.name}/"
        refs_dir = child / "references"
        refs: list[str] = []
        if refs_dir.exists():
            refs = [
                f"skills/{child.name}/references/{p.name}"
                for p in sorted(refs_dir.iterdir())
                if p.is_file() and not is_local_private_file(p)
            ]
        promoted_ids = [
            obs["id"]
            for obs in observations
            if isinstance(obs.get("promoted_to"), str)
            and obs["promoted_to"].startswith(rel_dir)
        ]
        entry: dict[str, Any] = {
            "id": child.name,
            "name": meta.get("name", child.name),
            "path": f"skills/{child.name}/SKILL.md",
            "description": meta.get("description", ""),
            "lines": lines,
            "bytes": byte_size,
            "softLimit": SKILL_SOFT_LINE_LIMIT,
            "hardLimit": SKILL_HARD_LINE_LIMIT,
            "status": health,
            "references": refs,
            "promotedIds": promoted_ids,
            "promotedCount": len(promoted_ids),
            "frontmatterOk": bool(meta.get("name") and meta.get("description")),
        }
        if scope != "engine":
            entry["scope"] = scope
        found[child.name] = entry

    ordered: list[dict[str, Any]] = []
    for name in PREFERRED_SKILL_ORDER:
        if name in found:
            ordered.append(found.pop(name))
    for name in sorted(found):
        ordered.append(found[name])
    return ordered


def collect_skills(
    repo_root: Path, observations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    return collect_skills_from_dir(repo_root / "skills", observations, scope="engine")


def collect_skill_sources(
    engine_root: Path, rsi_home: Path | None
) -> tuple[dict[str, Path], dict[str, Path], dict[str, Path], list[str]]:
    """Return (engine_skills, personal_skills, merged_skills, overridden_names)."""
    engine_skills: dict[str, Path] = {}
    eng_dir = engine_root / "skills"
    if eng_dir.exists():
        for child in sorted(eng_dir.iterdir()):
            if child.is_dir() and (child / "SKILL.md").exists():
                engine_skills[child.name] = child.resolve()

    personal_skills: dict[str, Path] = {}
    if rsi_home is not None:
        pers_dir = rsi_home / "skills"
        if pers_dir.exists():
            for child in sorted(pers_dir.iterdir()):
                if child.is_dir() and (child / "SKILL.md").exists():
                    personal_skills[child.name] = child.resolve()

    merged: dict[str, Path] = dict(engine_skills)
    overridden: list[str] = []
    for name, path in personal_skills.items():
        if name in merged:
            overridden.append(name)
        merged[name] = path
    return engine_skills, personal_skills, merged, overridden


def collect_personal_rules(rsi_home: Path | None) -> list[tuple[str, str]]:
    """Return list of (filename, active_text) for non-comment rules in rsi_home/rules/*.md."""
    if rsi_home is None:
        return []
    rules_dir = rsi_home / "rules"
    if not rules_dir.exists():
        return []
    items: list[tuple[str, str]] = []
    for path in sorted(rules_dir.glob("*.md")):
        if not path.is_file():
            continue
        cleaned = strip_html_comments(read_text(path))
        if cleaned:
            items.append((path.name, cleaned))
    return items


def collect_rules(
    repo_root: Path, observations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    rules_dir = repo_root / "rules"
    if not rules_dir.exists():
        return []
    result: list[dict[str, Any]] = []
    for path in sorted(rules_dir.glob("*.md")):
        if is_local_private_file(path):
            continue
        raw = read_text(path)
        meta, _ = parse_frontmatter(raw)
        byte_size = len(raw.encode("utf-8"))
        rel = f"rules/{path.name}"
        promoted_ids = [
            obs["id"] for obs in observations if obs.get("promoted_to") == rel
        ]
        result.append(
            {
                "path": rel,
                "description": meta.get("description", ""),
                "lines": len(raw.splitlines()),
                "bytes": byte_size,
                "byteLimit": RULE_BYTE_LIMIT,
                "status": "ok" if byte_size <= RULE_BYTE_LIMIT else "over",
                "promotedIds": promoted_ids,
                "promotedCount": len(promoted_ids),
            }
        )
    return result


# ---------------------------------------------------------------------------
# Render: observations.jsonl -> inbox.md & site/ledger-data.js
# ---------------------------------------------------------------------------


def validate_observation(obs: dict[str, Any], index: int) -> None:
    required = (
        "id",
        "date",
        "category",
        "signal_type",
        "scenario",
        "action",
        "status",
        "status_label",
        "hit_count",
        "promoted_to",
    )
    for key in required:
        if key not in obs:
            raise ValueError(f"observation #{index} missing required field '{key}'")
    if obs["signal_type"] not in VALID_SIGNALS:
        raise ValueError(
            f"observation {obs['id']}: invalid signal_type '{obs['signal_type']}'"
        )
    if obs["status"] not in STATUS_LABELS:
        raise ValueError(f"observation {obs['id']}: invalid status '{obs['status']}'")
    if not isinstance(obs["hit_count"], int) or obs["hit_count"] < 1:
        raise ValueError(f"observation {obs['id']}: hit_count must be >= 1")


def escape_md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\r\n", " ").replace("\n", " ").strip()


def build_inbox_markdown(
    observations: list[dict[str, Any]], personal: bool = False
) -> str:
    if personal:
        header = [
            "# 个人经验收件箱",
            "",
            "本文件由 `python scripts/rsi.py render` 根据个人进化空间中的 `learning/observations.jsonl` 自动生成，存放仅属于本机的已确认经验摘要。",
            "",
            "| 日期 | 类别 | 场景和依据 | 建议动作及适用范围 | 状态 |",
            "| --- | --- | --- | --- | --- |",
        ]
    else:
        header = [
            "# 经验收件箱",
            "",
            "本文件随 AgentRSI 公开。记录可复用、可公开的观察摘要。记录规则见[经验沉淀说明](README.md)。",
            "",
            "| 日期 | 类别 | 场景和依据 | 建议动作及适用范围 | 状态 |",
            "| --- | --- | --- | --- | --- |",
        ]
    rows = [
        "| {date} | {cat} | {scenario} | {action} | {status} |".format(
            date=escape_md_cell(str(obs["date"])),
            cat=escape_md_cell(str(obs["category"])),
            scenario=escape_md_cell(str(obs["scenario"])),
            action=escape_md_cell(str(obs["action"])),
            status=escape_md_cell(str(obs["status_label"])),
        )
        for obs in observations
    ]
    return "\n".join(header + rows) + "\n"


def build_ledger_data_js(
    repo_root: Path, observations: list[dict[str, Any]]
) -> str:
    skills = collect_skills(repo_root, observations)
    rules = collect_rules(repo_root, observations)

    by_status: dict[str, int] = {}
    by_category: dict[str, int] = {}
    by_signal: dict[str, int] = {}
    promoted_with_lineage = 0

    public_obs: list[dict[str, Any]] = []
    for obs in observations:
        st_label = str(obs["status_label"])
        cat = str(obs["category"])
        sig = str(obs["signal_type"])
        by_status[st_label] = by_status.get(st_label, 0) + 1
        by_category[cat] = by_category.get(cat, 0) + 1
        by_signal[sig] = by_signal.get(sig, 0) + 1
        if obs.get("promoted_to"):
            promoted_with_lineage += 1
        public_obs.append(
            {
                "id": obs["id"],
                "date": obs["date"],
                "category": cat,
                "signalType": sig,
                "scenario": obs["scenario"],
                "action": obs["action"],
                "status": obs["status"],
                "statusLabel": st_label,
                "hitCount": obs["hit_count"],
                "promotedTo": obs.get("promoted_to"),
            }
        )

    latest_date = max((str(o["date"]) for o in observations), default="2026-12-11")
    total = len(observations)
    rule_bytes = sum(r["bytes"] for r in rules)

    payload = {
        "generatedAt": latest_date,
        "version": VERSION,
        "stats": {
            "total": total,
            "byStatus": by_status,
            "byCategory": by_category,
            "bySignal": by_signal,
            "promotedWithLineage": promoted_with_lineage,
            "lineageRatio": round(promoted_with_lineage / total, 3) if total else 0.0,
            "skillCount": len(skills),
            "ruleBytes": rule_bytes,
            "ruleByteLimit": RULE_BYTE_LIMIT,
        },
        "rules": rules,
        "skills": skills,
        "observations": public_obs,
    }
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    return (
        "// Auto-generated by `python scripts/rsi.py render --engine` — DO NOT EDIT MANUALLY.\n"
        f"window.AGENT_RSI_DATA = {serialized};\n"
    )


def collect_openui_templates(engine_root: Path) -> list[dict[str, Any]]:
    tpl_dir = engine_root / "templates" / "openui"
    if not tpl_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(tpl_dir.glob("*.oui")):
        if not path.is_file() or is_local_private_file(path):
            continue
        raw = read_text(path)
        summary = ""
        for line in raw.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("//"):
                summary = stripped[2:].strip()
                break
            if stripped.startswith("#"):
                summary = stripped[1:].strip()
                break
            break
        items.append(
            {
                "name": path.name,
                "path": f"templates/openui/{path.name}",
                "lines": len(raw.splitlines()),
                "summary": summary,
            }
        )
    return items


def _format_subparser_usage(cmd_name: str, subp: argparse.ArgumentParser) -> str:
    parts = [f"rsi.py {cmd_name}"]
    for act in subp._actions:  # noqa: SLF001
        if isinstance(act, argparse._HelpAction) or act.help == argparse.SUPPRESS:  # noqa: SLF001
            continue
        if not act.option_strings:
            label = str(act.metavar or act.dest)
            parts.append(f"<{label}>")
        else:
            opt = act.option_strings[-1]
            if act.nargs == 0:
                parts.append(f"[{opt}]")
            else:
                meta = str(act.metavar or act.dest).lower()
                parts.append(f"[{opt} <{meta}>]")
    return " ".join(parts)


def collect_cli_commands() -> list[dict[str, str]]:
    """Introspect build_parser() subcommands deterministically for catalog generation."""
    parser = build_parser()
    commands: list[dict[str, str]] = []
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            help_map: dict[str, str] = {}
            for choice_action in getattr(action, "_choices_actions", []):
                help_map[choice_action.dest] = str(choice_action.help or "").strip()
            for cmd_name, subp in action.choices.items():
                summary = help_map.get(cmd_name) or str(subp.description or "").strip()
                commands.append(
                    {
                        "name": cmd_name,
                        "usage": _format_subparser_usage(cmd_name, subp),
                        "help": summary,
                    }
                )
            break
    return commands


def build_engine_catalog_markdown(
    engine_root: Path, observations: list[dict[str, Any]]
) -> str:
    skills = collect_skills(engine_root, observations)
    rules = collect_rules(engine_root, observations)
    templates = collect_openui_templates(engine_root)
    cli_commands = collect_cli_commands()

    lines: list[str] = [
        "# AgentRSI 官方能力目录（自动同步）",
        "",
        "> Auto-generated by `python scripts/rsi.py render --engine` — DO NOT EDIT MANUALLY.",
        f"> Engine Version: `{VERSION}` · 每次执行 `python scripts/rsi.py update` 升级只读引擎时，本能力目录随引擎自动同步进化。",
        "",
        "## 1. 官方内置技能矩阵",
        "",
        "| Skill ID | 入口文件 | 行数 | 参考文档 | 血缘条数 | 触发与能力说明 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for skill in skills:
        refs = list(skill["references"])
        if skill["id"] == "ask-agent-rsi":
            refs = sorted(set(refs) | {ENGINE_CATALOG_REL})
        refs_cell = ", ".join(f"`{r}`" for r in refs) if refs else "—"
        lines.append(
            "| `{sid}` | `{path}` | {line_cnt} | {refs} | {lineage} | {desc} |".format(
                sid=escape_md_cell(str(skill["id"])),
                path=escape_md_cell(str(skill["path"])),
                line_cnt=skill["lines"],
                refs=escape_md_cell(refs_cell),
                lineage=skill["promotedCount"],
                desc=escape_md_cell(str(skill["description"])),
            )
        )

    lines.extend(
        [
            "",
            "## 2. 官方协作规则基线",
            "",
            "| 规则文件 | 行数 | 体积 / 上限 | 血缘条数 | 说明 |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for rule in rules:
        lines.append(
            "| `{path}` | {line_cnt} | {bsize} / {blimit} B | {lineage} | {desc} |".format(
                path=escape_md_cell(str(rule["path"])),
                line_cnt=rule["lines"],
                bsize=rule["bytes"],
                blimit=rule["byteLimit"],
                lineage=rule["promotedCount"],
                desc=escape_md_cell(str(rule["description"])),
            )
        )

    lines.extend(
        [
            "",
            "## 3. 内置交互拍板沙盘模板（`templates/openui/`）",
            "",
            "| 模板文件 | 路径 | 行数 | 用途摘要 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for tpl in templates:
        lines.append(
            "| `{name}` | `{path}` | {line_cnt} | {summary} |".format(
                name=escape_md_cell(str(tpl["name"])),
                path=escape_md_cell(str(tpl["path"])),
                line_cnt=tpl["lines"],
                summary=escape_md_cell(str(tpl["summary"] or "—")),
            )
        )

    lines.extend(
        [
            "",
            "## 4. CLI 子命令全景速查",
            "",
            "| 子命令 | 用法 | 说明 |",
            "| --- | --- | --- |",
        ]
    )
    for cmd in cli_commands:
        lines.append(
            "| `{name}` | `{usage}` | {help_text} |".format(
                name=escape_md_cell(cmd["name"]),
                usage=escape_md_cell(cmd["usage"]),
                help_text=escape_md_cell(cmd["help"]),
            )
        )

    return "\n".join(lines) + "\n"


def render_personal_inbox(rsi_home: Path) -> dict[str, Any]:
    obs_path = rsi_home / "learning" / "observations.jsonl"
    observations = read_jsonl(obs_path)
    for idx, obs in enumerate(observations, start=1):
        validate_observation(obs, idx)
    inbox_md = build_inbox_markdown(observations, personal=True)
    inbox_path = rsi_home / "learning" / "inbox.md"
    write_text(inbox_path, inbox_md)
    return {
        "count": len(observations),
        "inbox": str(inbox_path),
    }


def render_engine_artifacts(engine_root: Path) -> dict[str, Any]:
    obs_path = engine_root / "learning" / "observations.jsonl"
    observations = read_jsonl(obs_path)
    for idx, obs in enumerate(observations, start=1):
        validate_observation(obs, idx)

    # Write engine-catalog.md FIRST so site/ledger-data.js includes it in
    # ask-agent-rsi's references list on the very first run (fixed-point idempotence).
    catalog_md = build_engine_catalog_markdown(engine_root, observations)
    catalog_path = engine_root / ENGINE_CATALOG_REL
    write_text(catalog_path, catalog_md)

    inbox_md = build_inbox_markdown(observations, personal=False)
    ledger_js = build_ledger_data_js(engine_root, observations)

    inbox_path = engine_root / "learning" / "inbox.md"
    site_js_path = engine_root / "site" / "ledger-data.js"
    write_text(inbox_path, inbox_md)
    write_text(site_js_path, ledger_js)
    return {
        "count": len(observations),
        "inbox": str(inbox_path),
        "siteData": str(site_js_path),
        "engineCatalog": str(catalog_path),
    }


render_artifacts = render_engine_artifacts


def ensure_rsi_home(
    engine_root: Path,
    rsi_home: Path,
    agents: list[str] | None = None,
    dry_run: bool = False,
    home_dir: Path | None = None,
    defer_version: bool = False,
) -> list[str]:
    """Initialize ~/.agent-rsi directory structure without overwriting existing user files."""
    actions: list[str] = []
    prefix = "[dry-run] " if dry_run else ""

    dirs = (
        rsi_home,
        rsi_home / "rules",
        rsi_home / "skills",
        rsi_home / "learning",
        rsi_home / "sandboxes",
    )
    for d in dirs:
        if not d.exists():
            actions.append(f"{prefix}create dir: {d}")
            if not dry_run:
                d.mkdir(parents=True, exist_ok=True)

    starter_files: tuple[tuple[Path, str], ...] = (
        (rsi_home / ".gitignore", RSI_HOME_GITIGNORE),
        (rsi_home / "README.md", RSI_HOME_README),
        (rsi_home / "rules" / "personal.md", RSI_HOME_PERSONAL_RULES),
        (rsi_home / "learning" / "staged.jsonl", ""),
        (rsi_home / "learning" / "observations.jsonl", ""),
    )
    for fpath, content in starter_files:
        if not fpath.exists():
            actions.append(f"{prefix}create starter file: {fpath}")
            if not dry_run:
                write_text(fpath, content)
        else:
            actions.append(f"keep existing file: {fpath}")

    inbox_path = rsi_home / "learning" / "inbox.md"
    if not inbox_path.exists():
        actions.append(f"{prefix}render personal inbox: {inbox_path}")
        if not dry_run:
            render_personal_inbox(rsi_home)
    else:
        actions.append(f"keep existing file: {inbox_path}")

    cfg_path = rsi_home / "config.json"
    cfg: dict[str, Any] = {}
    if cfg_path.exists():
        try:
            loaded = json.loads(read_text(cfg_path))
            if isinstance(loaded, dict):
                cfg = loaded
        except ValueError:
            cfg = {}
    if not defer_version:
        cfg["version"] = VERSION
    cfg["engineRoot"] = str(engine_root.resolve())
    existing_agents = [
        str(a).strip().lower()
        for a in (cfg.get("agents") if isinstance(cfg.get("agents"), list) else [])
        if isinstance(a, str) and str(a).strip().lower() in CANONICAL_AGENTS
    ]
    if agents is not None:
        incoming = {str(a).strip().lower() for a in agents}
        cfg["agents"] = [
            a for a in CANONICAL_AGENTS if a in existing_agents or a in incoming
        ]
    elif "agents" not in cfg:
        cfg["agents"] = []
    cfg["updatedAt"] = (
        dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    )
    actions.append(
        f"{prefix}{'update' if cfg_path.exists() else 'create'} config: {cfg_path}"
    )
    if not dry_run:
        write_text(cfg_path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")

    catalog_path = rsi_home / "catalog.md"
    actions.append(
        f"{prefix}{'refresh' if catalog_path.exists() else 'create'} personal catalog: {catalog_path}"
    )
    if not dry_run:
        effective_home = home_dir if home_dir is not None else rsi_home.parent
        refresh_personal_catalog(engine_root, effective_home, rsi_home)

    return actions


# ---------------------------------------------------------------------------
# Subcommand: add & promote
# ---------------------------------------------------------------------------


def next_observation_id(
    today: dt.date, existing: list[dict[str, Any]]
) -> str:
    prefix = f"OBS-{today.strftime('%Y%m%d')}-"
    max_seq = 0
    for row in existing:
        oid = str(row.get("id", ""))
        if oid.startswith(prefix):
            tail = oid[len(prefix) :]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    return f"{prefix}{max_seq + 1:02d}"


def resolve_effective_target(entry: dict[str, Any]) -> str:
    raw = str(entry.get("target") or "").strip().lower()
    if raw:
        return raw
    if entry.get("signal_type") == "correction":
        return "rule"
    return "inbox"


def format_target_label(target: str | None, signal_type: str | None = None) -> str:
    raw = (target or "").strip()
    key = raw.lower()
    if not key:
        key = "rule" if signal_type == "correction" else "inbox"
    return TARGET_LABELS.get(key, f"自定义去向（{raw}）" if raw else TARGET_LABELS["inbox"])


def should_surface_l1_hint(entry: dict[str, Any]) -> bool:
    """Return True only when a staged candidate warrants an L1 end-of-reply prompt.

    Single-occurrence `inbox` observations (`hit_count < 2`) remain silent in
    `staged.jsonl` so users are not bothered by low-context code details.
    """
    hits = int(entry.get("hit_count", 1) or 1)
    if resolve_effective_target(entry) == "inbox" and hits < 2:
        return False
    return True


def format_l1_cli_guidance(entry: dict[str, Any]) -> str:
    hits = int(entry.get("hit_count", 1) or 1)
    eff_target = resolve_effective_target(entry)
    label = format_target_label(eff_target, str(entry.get("signal_type") or ""))
    if not should_surface_l1_hint(entry):
        return (
            f"[L1 静默暂存] 单次备忘观察（拟去向：{label}, hit={hits}）："
            "本轮请勿在回复末尾附加 L1 尾注打扰用户，待重现或 /learn 时集中复盘。"
        )
    return (
        "[L1 提示指引] 请结合当轮具体上下文用大白话（禁生造缩写黑话与英文枚举）在末尾附尾注："
        f"💡 [RSI 候选] ① 因<当轮具体起因> → 后续<大白话可执行做法>（拟去向：{label}）。"
        "回复「沉淀 1」入库，忽略则暂存个人空间。"
    )


def cmd_add(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2

    staged_path = rsi_home / "learning" / "staged.jsonl"
    confirmed_path = rsi_home / "learning" / "observations.jsonl"
    staged_rows = read_jsonl(staged_path)
    confirmed_rows = read_jsonl(confirmed_path)
    today_str = dt.date.today().isoformat()

    if args.bump:
        target_id = args.bump.strip()
        for row in staged_rows:
            if row.get("id") == target_id:
                row["hit_count"] = int(row.get("hit_count", 1)) + 1
                if row.get("status") == "observed" and row["hit_count"] >= 2:
                    row["status"] = "recurring"
                    row["status_label"] = STATUS_LABELS["recurring"]
                row["last_seen"] = today_str
                if args.target:
                    row["target"] = args.target
                if args.private_ref:
                    refs = list(row.get("private_refs") or [])
                    refs.extend(args.private_ref)
                    row["private_refs"] = refs
                write_jsonl(staged_path, staged_rows)
                print(
                    f"[add --bump] {target_id} hit_count={row['hit_count']} "
                    f"status={row['status']} ({staged_path})"
                )
                print(format_l1_cli_guidance(row))
                return 0
        for row in confirmed_rows:
            if row.get("id") == target_id:
                staged = {
                    **row,
                    "hit_count": int(row.get("hit_count", 1)) + 1,
                    "status": "recurring"
                    if row.get("status") == "observed"
                    else row.get("status", "recurring"),
                    "status_label": STATUS_LABELS["recurring"]
                    if row.get("status") == "observed"
                    else row.get("status_label", STATUS_LABELS["recurring"]),
                    "last_seen": today_str,
                    "visibility": "local",
                }
                if args.target:
                    staged["target"] = args.target
                if args.private_ref:
                    staged["private_refs"] = list(args.private_ref)
                staged_rows.append(staged)
                write_jsonl(staged_path, staged_rows)
                print(
                    f"[add --bump] {target_id} staged in personal space with hit_count={staged['hit_count']}"
                )
                print(format_l1_cli_guidance(staged))
                return 0
        print(f"Error: observation ID '{target_id}' not found.", file=sys.stderr)
        return 1

    missing = [
        flag
        for flag, val in (
            ("--category", args.category),
            ("--signal", args.signal),
            ("--scenario", args.scenario),
            ("--action", args.action),
        )
        if not val
    ]
    if missing:
        print(
            f"Error: missing required arguments: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 2

    obs_id = next_observation_id(dt.date.today(), staged_rows + confirmed_rows)
    entry: dict[str, Any] = {
        "id": obs_id,
        "date": today_str,
        "category": args.category.strip(),
        "signal_type": args.signal,
        "scenario": args.scenario.strip(),
        "action": args.action.strip(),
        "status": "observed",
        "status_label": STATUS_LABELS["observed"],
        "hit_count": 1,
        "promoted_to": None,
        "visibility": "local",
    }
    if args.target:
        entry["target"] = args.target.strip()
    if args.private_ref:
        entry["private_refs"] = [r.strip() for r in args.private_ref if r.strip()]

    staged_rows.append(entry)
    write_jsonl(staged_path, staged_rows)
    print(f"[add] staged {obs_id} -> {staged_path}")
    print(format_l1_cli_guidance(entry))
    return 0


def cmd_promote(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2

    staged_path = rsi_home / "learning" / "staged.jsonl"
    confirmed_path = rsi_home / "learning" / "observations.jsonl"
    staged_rows = read_jsonl(staged_path)
    confirmed_rows = read_jsonl(confirmed_path)

    obs_id = args.obs_id.strip()
    target_status = args.status or ("promoted" if args.promoted_to else "confirmed")
    promoted_to = args.promoted_to.strip() if args.promoted_to else None

    staged_match = next((r for r in staged_rows if r.get("id") == obs_id), None)
    confirmed_match = next((r for r in confirmed_rows if r.get("id") == obs_id), None)
    source = staged_match or confirmed_match
    if source is None:
        print(
            f"Error: observation '{obs_id}' not found in personal staged or confirmed ledger.",
            file=sys.stderr,
        )
        return 1

    if target_status in ("confirmed", "promoted"):
        leaks = scan_text_for_leaks(str(source.get("scenario", "")), f"{obs_id}:scenario")
        leaks += scan_text_for_leaks(str(source.get("action", "")), f"{obs_id}:action")
        if leaks:
            print(
                f"Error: refused to promote {obs_id} due to potential sensitive leak(s):",
                file=sys.stderr,
            )
            for item in leaks:
                print(f"  - [{item['kind']}] {item['message']}", file=sys.stderr)
            return 1

        confirmed_entry: dict[str, Any] = {
            "id": source["id"],
            "date": source["date"],
            "category": source["category"],
            "signal_type": source["signal_type"],
            "scenario": source["scenario"],
            "action": source["action"],
            "status": target_status,
            "status_label": STATUS_LABELS[target_status],
            "hit_count": max(
                int(source.get("hit_count", 1)),
                2 if target_status == "promoted" else 1,
            ),
            "promoted_to": promoted_to
            if promoted_to is not None
            else source.get("promoted_to"),
            "visibility": "public",
        }
        if confirmed_match is not None:
            idx = confirmed_rows.index(confirmed_match)
            confirmed_rows[idx] = confirmed_entry
        else:
            confirmed_rows.append(confirmed_entry)
        write_jsonl(confirmed_path, confirmed_rows)

        if staged_match is not None:
            staged_match["status"] = target_status
            staged_match["status_label"] = STATUS_LABELS[target_status]
            staged_match["promoted_to"] = confirmed_entry["promoted_to"]
            write_jsonl(staged_path, staged_rows)

        render_personal_inbox(rsi_home)
        print(
            f"[promote] {obs_id} -> {target_status}"
            + (
                f" ({confirmed_entry['promoted_to']})"
                if confirmed_entry["promoted_to"]
                else ""
            )
            + f" & rendered {rsi_home / 'learning' / 'inbox.md'}"
        )
        return 0

    # local_only or archived
    if target_status == "local_only":
        if staged_match is not None:
            staged_match["status"] = "local_only"
            staged_match["status_label"] = STATUS_LABELS["local_only"]
            write_jsonl(staged_path, staged_rows)
            print(f"[promote] {obs_id} kept in personal staged ledger -> local_only")
            return 0
        print(
            f"Error: cannot set confirmed-only observation '{obs_id}' to 'local_only'.",
            file=sys.stderr,
        )
        return 1

    # archived
    updated = False
    if staged_match is not None:
        staged_match["status"] = "archived"
        staged_match["status_label"] = STATUS_LABELS["archived"]
        write_jsonl(staged_path, staged_rows)
        updated = True
    if confirmed_match is not None:
        confirmed_match["status"] = "archived"
        confirmed_match["status_label"] = STATUS_LABELS["archived"]
        write_jsonl(confirmed_path, confirmed_rows)
        render_personal_inbox(rsi_home)
        updated = True
    if updated:
        print(f"[promote] {obs_id} -> archived in personal space")
        return 0

    print(f"Error: observation '{obs_id}' could not be updated.", file=sys.stderr)
    return 1


# ---------------------------------------------------------------------------
# Subcommand: publish (Maintainer explicit upstream into engine_root)
# ---------------------------------------------------------------------------


def cmd_publish(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2

    target = args.target.strip()
    personal_obs_path = rsi_home / "learning" / "observations.jsonl"
    personal_staged_path = rsi_home / "learning" / "staged.jsonl"
    personal_obs = read_jsonl(personal_obs_path)
    obs_match = next((r for r in personal_obs if r.get("id") == target), None)

    if obs_match is not None:
        leaks = scan_text_for_leaks(str(obs_match.get("scenario", "")), f"{target}:scenario")
        leaks += scan_text_for_leaks(str(obs_match.get("action", "")), f"{target}:action")
        leaks += scan_text_for_leaks(str(obs_match.get("category", "")), f"{target}:category")
        if leaks:
            print(
                f"Error: refused to publish {target} into engine repo due to leak finding(s):",
                file=sys.stderr,
            )
            for item in leaks:
                print(f"  - [{item['kind']}] {item['message']}", file=sys.stderr)
            return 1

        clean_entry: dict[str, Any] = {
            "id": obs_match["id"],
            "date": obs_match["date"],
            "category": obs_match["category"],
            "signal_type": obs_match["signal_type"],
            "scenario": obs_match["scenario"],
            "action": obs_match["action"],
            "status": obs_match.get("status", "confirmed"),
            "status_label": STATUS_LABELS.get(
                str(obs_match.get("status", "confirmed")),
                str(obs_match.get("status_label", STATUS_LABELS["confirmed"])),
            ),
            "hit_count": max(1, int(obs_match.get("hit_count", 1))),
            "promoted_to": obs_match.get("promoted_to"),
            "visibility": "public",
        }
        try:
            validate_observation(clean_entry, 1)
        except ValueError as exc:
            print(f"Error: invalid observation schema: {exc}", file=sys.stderr)
            return 1

        if not args.yes:
            print(
                f"publish will upstream observation {target} into {engine_root / 'learning' / 'observations.jsonl'},\n"
                f"re-render learning/inbox.md + site/ledger-data.js, and run doctor.\n"
                f"Preview: [{clean_entry['category']}] {clean_entry['scenario']}\n"
                f"Re-run with --yes to confirm."
            )
            return 1

        engine_obs_path = engine_root / "learning" / "observations.jsonl"
        engine_inbox_path = engine_root / "learning" / "inbox.md"
        engine_js_path = engine_root / "site" / "ledger-data.js"
        engine_catalog_path = engine_root / ENGINE_CATALOG_REL
        backups = {
            p: p.read_bytes() if p.exists() else None
            for p in (
                engine_obs_path,
                engine_inbox_path,
                engine_js_path,
                engine_catalog_path,
            )
        }

        engine_rows = read_jsonl(engine_obs_path)
        existing_idx = next(
            (i for i, r in enumerate(engine_rows) if r.get("id") == target), None
        )
        if existing_idx is not None:
            engine_rows[existing_idx] = clean_entry
        else:
            engine_rows.append(clean_entry)
        write_jsonl(engine_obs_path, engine_rows)
        render_engine_artifacts(engine_root)
        doc = run_doctor(engine_root)
        if not doc["ok"]:
            for p, raw in backups.items():
                if raw is None:
                    if p.exists():
                        p.unlink()
                else:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(raw)
            print(
                f"Error: doctor check failed after publishing {target}; rolled back engine files:",
                file=sys.stderr,
            )
            for err in doc["errors"]:
                print(f"  - [{err['kind']}] {err['file']}: {err['message']}", file=sys.stderr)
            return 1

        print(
            f"[publish] upstreamed {target} -> {engine_obs_path} "
            f"(rendered inbox.md, site/ledger-data.js & {ENGINE_CATALOG_REL}, doctor PASS)"
        )
        return 0

    # Try personal skill directory
    skill_name = target
    if skill_name.startswith("skills/"):
        skill_name = skill_name[len("skills/") :]
    if skill_name.endswith("/"):
        skill_name = skill_name[:-1]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", skill_name):
        print(
            f"Error: invalid skill or target name '{target}'; "
            f"expected pattern [A-Za-z0-9][A-Za-z0-9._-]*.",
            file=sys.stderr,
        )
        return 1

    src_skill_dir = rsi_home / "skills" / skill_name
    if skill_name and src_skill_dir.is_dir() and (src_skill_dir / "SKILL.md").exists():
        leaks: list[dict[str, Any]] = []
        files_to_copy: list[Path] = []
        for root_dir, dirs, filenames in os.walk(src_skill_dir):
            dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
            for fname in sorted(filenames):
                fpath = Path(root_dir) / fname
                if is_local_private_file(fpath):
                    continue
                files_to_copy.append(fpath)
                raw = fpath.read_bytes()
                if b"\x00" in raw:
                    continue
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    print(
                        f"Error: file is not valid UTF-8: {fpath}",
                        file=sys.stderr,
                    )
                    return 1
                rel_lbl = f"skills/{skill_name}/{fpath.relative_to(src_skill_dir).as_posix()}"
                leaks.extend(scan_text_for_leaks(text, rel_lbl))
        if leaks:
            print(
                f"Error: refused to publish skill '{skill_name}' due to leak finding(s):",
                file=sys.stderr,
            )
            for item in leaks:
                print(f"  - [{item['kind']}] {item['file']}: {item['message']}", file=sys.stderr)
            return 1

        skill_raw = read_text(src_skill_dir / "SKILL.md")
        meta, _ = parse_frontmatter(skill_raw)
        if not (meta.get("name") and meta.get("description")):
            print(
                f"Error: skills/{skill_name}/SKILL.md missing required frontmatter name/description.",
                file=sys.stderr,
            )
            return 1
        if len(skill_raw.splitlines()) > SKILL_HARD_LINE_LIMIT:
            print(
                f"Error: skills/{skill_name}/SKILL.md exceeds hard limit ({SKILL_HARD_LINE_LIMIT} lines).",
                file=sys.stderr,
            )
            return 1

        if not args.yes:
            print(
                f"publish will copy {len(files_to_copy)} file(s) from {src_skill_dir} "
                f"to {engine_root / 'skills' / skill_name}, re-render engine artifacts, and run doctor.\n"
                f"Re-run with --yes to confirm."
            )
            return 1

        dest_skill_dir = engine_root / "skills" / skill_name
        engine_inbox_path = engine_root / "learning" / "inbox.md"
        engine_js_path = engine_root / "site" / "ledger-data.js"
        engine_catalog_path = engine_root / ENGINE_CATALOG_REL
        file_backups = {
            p: p.read_bytes() if p.exists() else None
            for p in (engine_inbox_path, engine_js_path, engine_catalog_path)
        }
        dest_existed = dest_skill_dir.exists()
        dest_backup: dict[Path, bytes] = {}
        dest_empty_dirs: list[Path] = []
        if dest_existed:
            for r_dir, d_names, f_names in os.walk(dest_skill_dir):
                r_path = Path(r_dir)
                if not d_names and not f_names:
                    dest_empty_dirs.append(r_path)
                for fn in f_names:
                    fp = r_path / fn
                    dest_backup[fp] = fp.read_bytes()

        def _rollback_skill_publish() -> None:
            for p, raw in file_backups.items():
                if raw is None:
                    if p.exists():
                        p.unlink()
                else:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(raw)
            if dest_skill_dir.exists():
                shutil.rmtree(dest_skill_dir)
            if dest_existed:
                dest_skill_dir.mkdir(parents=True, exist_ok=True)
                for ed in dest_empty_dirs:
                    ed.mkdir(parents=True, exist_ok=True)
                for fp, raw in dest_backup.items():
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_bytes(raw)

        try:
            dest_skill_dir.mkdir(parents=True, exist_ok=True)
            for src_file in files_to_copy:
                rel = src_file.relative_to(src_skill_dir)
                dst_file = dest_skill_dir / rel
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)

            render_engine_artifacts(engine_root)
            doc = run_doctor(engine_root)
        except Exception:
            _rollback_skill_publish()
            raise

        if not doc["ok"]:
            _rollback_skill_publish()
            print(
                f"Error: doctor check failed after publishing skill '{skill_name}'; rolled back engine files:",
                file=sys.stderr,
            )
            for err in doc["errors"]:
                print(f"  - [{err['kind']}] {err['file']}: {err['message']}", file=sys.stderr)
            return 1

        print(
            f"[publish] upstreamed skill '{skill_name}' ({len(files_to_copy)} files) -> "
            f"{dest_skill_dir} (doctor PASS)"
        )
        return 0

    staged_rows = read_jsonl(personal_staged_path)
    if any(r.get("id") == target for r in staged_rows):
        print(
            f"Error: '{target}' is still in staged.jsonl; run `rsi.py promote {target}` "
            f"to confirm & desensitize it in your personal space before publishing.",
            file=sys.stderr,
        )
        return 1

    print(
        f"Error: target '{target}' not found in personal observations ({personal_obs_path}) "
        f"or personal skills ({rsi_home / 'skills'}).",
        file=sys.stderr,
    )
    return 1


# ---------------------------------------------------------------------------
# Subcommand: status (Personal Space + Engine Repo + Multi-Agent Diagnostics)
# ---------------------------------------------------------------------------


def diagnose_agents(
    engine_root: Path, home_dir: Path, rsi_home: Path | None = None
) -> dict[str, Any]:
    effective_rsi_home = (
        rsi_home if rsi_home is not None else (home_dir / ".agent-rsi").resolve()
    )
    _, personal_skills, merged_skills, _ = collect_skill_sources(
        engine_root, effective_rsi_home
    )
    has_personal_rules = bool(collect_personal_rules(effective_rsi_home))

    def check_skill_map(
        base_dir: Path, expected_map: dict[str, Path]
    ) -> dict[str, Any]:
        linked: list[str] = []
        missing: list[str] = []
        split_brain: list[dict[str, str]] = []
        non_link_conflicts: list[str] = []
        for sname, expected in expected_map.items():
            entry = base_dir / sname
            if not entry.exists() and not is_link_or_junction(entry):
                missing.append(sname)
            elif is_link_or_junction(entry):
                if same_resolved_path(entry, expected):
                    linked.append(sname)
                else:
                    split_brain.append(
                        {
                            "skill": sname,
                            "link": str(entry),
                            "pointsTo": str(resolve_link_target(entry) or "broken"),
                        }
                    )
            else:
                non_link_conflicts.append(sname)
        return {
            "linked": linked,
            "missing": missing,
            "splitBrain": split_brain,
            "nonLinkConflicts": non_link_conflicts,
        }

    # AGY
    agy_plugin = home_dir / ".gemini" / "config" / "plugins" / PLUGIN_NAME
    legacy_agy_plugin = home_dir / ".gemini" / "config" / "plugins" / LEGACY_PLUGIN_NAME
    agy_cfg_path = home_dir / ".gemini" / "config" / "config.json"
    agy_enabled = False
    agy_legacy_cfg = False
    if agy_cfg_path.exists():
        try:
            cfg = json.loads(read_text(agy_cfg_path))
            plugins_cfg = cfg.get("plugins")
            if isinstance(plugins_cfg, dict):
                agy_enabled = bool(
                    isinstance(plugins_cfg.get(PLUGIN_NAME), dict)
                    and plugins_cfg[PLUGIN_NAME].get("enabled")
                )
                agy_legacy_cfg = LEGACY_PLUGIN_NAME in plugins_cfg
        except (ValueError, OSError):
            agy_enabled = False
    agy_linked = is_link_or_junction(agy_plugin) and same_resolved_path(
        agy_plugin, engine_root
    )
    agy_skills_dir = home_dir / ".gemini" / "config" / "skills"
    agy_all_check = check_skill_map(agy_skills_dir, merged_skills)
    agy_personal_check = check_skill_map(agy_skills_dir, personal_skills)
    codex_skills = check_skill_map(home_dir / ".agents" / "skills", merged_skills)
    agy_split = list(agy_all_check["splitBrain"]) + list(codex_skills["splitBrain"])
    if is_link_or_junction(agy_plugin) and not agy_linked:
        agy_split.append(
            {
                "skill": f"plugin:{PLUGIN_NAME}",
                "link": str(agy_plugin),
                "pointsTo": str(resolve_link_target(agy_plugin) or "broken"),
            }
        )
    if is_link_or_junction(legacy_agy_plugin):
        agy_split.append(
            {
                "skill": f"plugin:{LEGACY_PLUGIN_NAME}",
                "link": str(legacy_agy_plugin),
                "pointsTo": str(resolve_link_target(legacy_agy_plugin) or "broken"),
            }
        )
    agy_gemini_md = home_dir / ".gemini" / "config" / "GEMINI.md"
    agy_gemini_text = read_text(agy_gemini_md) if agy_gemini_md.exists() else ""
    agy_rules_synced = (
        FENCE_BEGIN in agy_gemini_text and FENCE_END in agy_gemini_text
    )
    agy_has_legacy_fence = (
        LEGACY_FENCE_BEGIN in agy_gemini_text and LEGACY_FENCE_END in agy_gemini_text
    )
    if agy_split:
        agy_state = "split_brain"
    elif (
        agy_linked
        and agy_enabled
        and not agy_legacy_cfg
        and not agy_has_legacy_fence
        and not agy_personal_check["missing"]
        and not agy_personal_check["nonLinkConflicts"]
        and (not has_personal_rules or agy_rules_synced)
    ):
        agy_state = "installed"
    elif (
        agy_linked
        or agy_enabled
        or agy_legacy_cfg
        or agy_has_legacy_fence
        or agy_personal_check["linked"]
    ):
        agy_state = "partial"
    else:
        agy_state = "not_installed"

    # Codex
    codex_agents_md = home_dir / ".codex" / "AGENTS.md"
    codex_rules_synced = (
        codex_agents_md.exists()
        and FENCE_BEGIN in read_text(codex_agents_md)
        and FENCE_END in read_text(codex_agents_md)
    )
    if codex_skills["splitBrain"]:
        codex_state = "split_brain"
    elif (
        not codex_skills["missing"]
        and not codex_skills["nonLinkConflicts"]
        and codex_rules_synced
    ):
        codex_state = "installed"
    elif codex_skills["linked"] or codex_rules_synced:
        codex_state = "partial"
    else:
        codex_state = "not_installed"

    # Claude Code
    claude_skills = check_skill_map(home_dir / ".claude" / "skills", merged_skills)
    claude_md = home_dir / ".claude" / "CLAUDE.md"
    claude_rules_synced = (
        claude_md.exists()
        and FENCE_BEGIN in read_text(claude_md)
        and FENCE_END in read_text(claude_md)
    )
    if claude_skills["splitBrain"]:
        claude_state = "split_brain"
    elif (
        not claude_skills["missing"]
        and not claude_skills["nonLinkConflicts"]
        and claude_rules_synced
    ):
        claude_state = "installed"
    elif claude_skills["linked"] or claude_rules_synced:
        claude_state = "partial"
    else:
        claude_state = "not_installed"

    # Cursor
    cursor_plugin = home_dir / ".cursor" / "plugins" / "local" / PLUGIN_NAME
    legacy_cursor_plugin = (
        home_dir / ".cursor" / "plugins" / "local" / LEGACY_PLUGIN_NAME
    )
    cursor_linked = is_link_or_junction(cursor_plugin) and same_resolved_path(
        cursor_plugin, engine_root
    )
    cursor_skills_dir = home_dir / ".cursor" / "skills"
    cursor_all_check = check_skill_map(cursor_skills_dir, merged_skills)
    cursor_personal_check = check_skill_map(cursor_skills_dir, personal_skills)
    cursor_split = list(cursor_all_check["splitBrain"])
    if is_link_or_junction(cursor_plugin) and not cursor_linked:
        cursor_split.append(
            {
                "skill": f"plugin:{PLUGIN_NAME}",
                "link": str(cursor_plugin),
                "pointsTo": str(resolve_link_target(cursor_plugin) or "broken"),
            }
        )
    if is_link_or_junction(legacy_cursor_plugin):
        cursor_split.append(
            {
                "skill": f"plugin:{LEGACY_PLUGIN_NAME}",
                "link": str(legacy_cursor_plugin),
                "pointsTo": str(resolve_link_target(legacy_cursor_plugin) or "broken"),
            }
        )
    if cursor_split:
        cursor_state = "split_brain"
    elif (
        cursor_linked
        and not cursor_personal_check["missing"]
        and not cursor_personal_check["nonLinkConflicts"]
    ):
        cursor_state = "installed"
    elif cursor_linked or cursor_personal_check["linked"]:
        cursor_state = "partial"
    else:
        cursor_state = "not_installed"

    return {
        "agy": {
            "state": agy_state,
            "pluginLinked": agy_linked,
            "configEnabled": agy_enabled,
            "personalSkills": agy_personal_check,
            "rulesSynced": agy_rules_synced,
            "splitBrain": agy_split,
        },
        "codex": {
            "state": codex_state,
            "skills": codex_skills,
            "rulesSynced": codex_rules_synced,
        },
        "claude": {
            "state": claude_state,
            "skills": claude_skills,
            "rulesSynced": claude_rules_synced,
        },
        "cursor": {
            "state": cursor_state,
            "pluginLinked": cursor_linked,
            "personalSkills": cursor_personal_check,
            "splitBrain": cursor_split,
            "cursorDirExists": (home_dir / ".cursor").exists(),
        },
    }


def _summarize_observations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    promoted_lineage = 0
    for row in rows:
        st = str(row.get("status", "observed"))
        by_status[st] = by_status.get(st, 0) + 1
        if row.get("promoted_to"):
            promoted_lineage += 1
    total = len(rows)
    return {
        "total": total,
        "byStatus": by_status,
        "promotedWithLineage": promoted_lineage,
        "lineageRatio": round(promoted_lineage / total, 3) if total else 0.0,
    }


def _summarize_funnel(rows: list[dict[str, Any]]) -> dict[str, Any]:
    today = dt.date.today()
    observed = 0
    recurring = 0
    stale_30d = 0
    pending = 0
    for row in rows:
        st = str(row.get("status", "observed"))
        hits = int(row.get("hit_count", 1))
        if st == "observed":
            observed += 1
            pending += 1
        elif st == "recurring" or (st in ("observed", "recurring") and hits >= 2):
            recurring += 1
            pending += 1
        date_str = str(row.get("last_seen") or row.get("date") or "")
        try:
            d = dt.date.fromisoformat(date_str)
            if (today - d).days > STALE_DAYS and hits <= 1 and st in ("observed",):
                stale_30d += 1
        except ValueError:
            pass
    return {
        "total": len(rows),
        "pending": pending,
        "observed": observed,
        "recurring": recurring,
        "staleOver30d": stale_30d,
        "reviewRecommended": pending >= 5 or recurring > 0,
    }


def build_status_report(
    engine_root: Path, home_dir: Path, rsi_home: Path | None = None
) -> dict[str, Any]:
    effective_rsi_home = (
        rsi_home if rsi_home is not None else (home_dir / ".agent-rsi").resolve()
    )
    engine_public_rows = read_jsonl(engine_root / "learning" / "observations.jsonl")
    engine_skills = collect_skills(engine_root, engine_public_rows)
    engine_rules = collect_rules(engine_root, engine_public_rows)

    personal_staged_rows = read_jsonl(effective_rsi_home / "learning" / "staged.jsonl")
    personal_confirmed_rows = read_jsonl(
        effective_rsi_home / "learning" / "observations.jsonl"
    )
    personal_skills = collect_skills_from_dir(
        effective_rsi_home / "skills", personal_confirmed_rows, scope="personal"
    )
    personal_rules = [
        {"name": name, "bytes": len(content.encode("utf-8"))}
        for name, content in collect_personal_rules(effective_rsi_home)
    ]

    engine_pub_summary = _summarize_observations(engine_public_rows)
    personal_confirmed_summary = _summarize_observations(personal_confirmed_rows)
    personal_funnel_summary = _summarize_funnel(personal_staged_rows)
    isolation_err = validate_rsi_home(engine_root, effective_rsi_home)

    return {
        "version": VERSION,
        "repoRoot": str(engine_root),
        "engineRoot": str(engine_root),
        "rsiHome": str(effective_rsi_home),
        "isolationOk": isolation_err is None,
        "personalSpace": {
            "initialized": (effective_rsi_home / "config.json").exists(),
            "stagedFunnel": personal_funnel_summary,
            "confirmedLedger": personal_confirmed_summary,
            "personalSkills": personal_skills,
            "personalRules": personal_rules,
        },
        "engineRepo": {
            "publicLedger": engine_pub_summary,
            "rules": engine_rules,
            "skills": engine_skills,
        },
        "publicLedger": engine_pub_summary,
        "localFunnel": personal_funnel_summary,
        "rules": engine_rules,
        "skills": engine_skills,
        "contextMode": context_mode_status(home_dir),
        "agents": diagnose_agents(engine_root, home_dir, effective_rsi_home),
    }


def cmd_status(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    home_dir = resolve_home_dir(args)
    report = build_status_report(engine_root, home_dir, rsi_home)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    ps = report["personalSpace"]
    pf = ps["stagedFunnel"]
    pc = ps["confirmedLedger"]
    eng = report["engineRepo"]
    pub = eng["publicLedger"]

    print(f"=== AgentRSI v{VERSION} Status ===")
    print(context_mode_summary(report["contextMode"]))
    print(f"Engine Repo (RO) : {report['engineRoot']}")
    print(
        f"Personal RSI (RW): {report['rsiHome']} "
        f"[{'initialized' if ps['initialized'] else 'not initialized'}]"
    )
    print(
        f"\nPersonal Space (~/.agent-rsi):\n"
        f"  Staged Funnel  : total={pf['total']} | pending={pf['pending']} "
        f"(observed={pf['observed']}, recurring={pf['recurring']}, stale>30d={pf['staleOver30d']})\n"
        f"  Confirmed Obs  : {pc['total']} entries | lineage={pc['promotedWithLineage']} "
        f"({pc['lineageRatio'] * 100:.1f}%) | breakdown={pc['byStatus']}\n"
        f"  Personal Ext   : skills={len(ps['personalSkills'])}, active_rules={len(ps['personalRules'])}"
    )
    print(
        f"\nEngine Repo Public Ledger:\n"
        f"  Public Obs     : {pub['total']} entries | lineage={pub['promotedWithLineage']} "
        f"({pub['lineageRatio'] * 100:.1f}%) | breakdown={pub['byStatus']}"
    )
    print("\nEngine Rules Budget (cap 24,000 bytes):")
    for r in eng["rules"]:
        print(
            f"  - {r['path']}: {r['lines']} lines, {r['bytes']} bytes [{r['status'].upper()}] "
            f"(lineage={r['promotedCount']})"
        )
    print("\nSkills Budget (soft <=120 lines, hard <=150 lines):")
    for s in eng["skills"]:
        print(
            f"  - [engine] {s['id']}: {s['lines']} lines, {s['bytes']} bytes [{s['status'].upper()}] "
            f"(refs={len(s['references'])}, lineage={s['promotedCount']})"
        )
    for s in ps["personalSkills"]:
        print(
            f"  - [personal] {s['id']}: {s['lines']} lines, {s['bytes']} bytes [{s['status'].upper()}] "
            f"(refs={len(s['references'])})"
        )
    print("\nMulti-Agent Sync Diagnostics:")
    for agent_name, info in report["agents"].items():
        extra = ""
        if info.get("splitBrain"):
            extra = f" | split-brain={len(info['splitBrain'])}"
        elif isinstance(info.get("skills"), dict) and info["skills"].get("splitBrain"):
            extra = f" | split-brain={len(info['skills']['splitBrain'])}"
        print(f"  - {agent_name:<7}: {info['state']}{extra}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: catalog (3-Tier Panoramic Discovery & Personal Snapshot)
# ---------------------------------------------------------------------------


def _read_text_lossy(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _extract_skill_description(meta: dict[str, str], body: str) -> str:
    desc = (meta.get("description") or "").strip()
    if desc:
        return desc
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("---"):
            continue
        return stripped[:140]
    return ""


def collect_project_context(
    project_dir: Path | None, engine_root: Path
) -> dict[str, Any]:
    if project_dir is None:
        return {
            "provided": False,
            "exists": False,
            "root": None,
            "isEngineRepo": False,
            "instructionFiles": [],
            "skills": [],
        }

    proj_resolved = project_dir.expanduser().resolve()
    if not proj_resolved.exists() or not proj_resolved.is_dir():
        return {
            "provided": True,
            "exists": False,
            "root": str(proj_resolved),
            "isEngineRepo": False,
            "instructionFiles": [],
            "skills": [],
        }

    is_engine_repo = same_resolved_path(proj_resolved, engine_root.resolve())

    # 1. Detect project instruction files (metadata only — never dump secret contents)
    instruction_files: list[dict[str, Any]] = []
    seen_instr: set[str] = set()

    def _add_instr_file(fpath: Path) -> None:
        if not fpath.is_file():
            return
        rel = fpath.relative_to(proj_resolved).as_posix()
        if rel in seen_instr:
            return
        seen_instr.add(rel)
        try:
            raw_bytes = fpath.read_bytes()
            text = raw_bytes.decode("utf-8", errors="replace")
            line_count: int | None = len(text.splitlines())
            byte_size: int | None = len(raw_bytes)
        except OSError:
            line_count = None
            byte_size = None
        instruction_files.append(
            {
                "path": rel,
                "lines": line_count,
                "bytes": byte_size,
            }
        )

    for rel_candidate in (
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
        ".cursorrules",
        ".github/copilot-instructions.md",
    ):
        _add_instr_file(proj_resolved / rel_candidate)

    for local_md in sorted(proj_resolved.glob("*.local.md")):
        _add_instr_file(local_md)

    cursor_rules_dir = proj_resolved / ".cursor" / "rules"
    if cursor_rules_dir.is_dir():
        for mdc in sorted(cursor_rules_dir.glob("*.mdc")):
            _add_instr_file(mdc)

    # 2. Scan project-local skill folders in precedence order
    scan_folders: list[str] = [
        ".agents/skills",
        ".claude/skills",
        ".cursor/skills",
        ".gemini/skills",
    ]
    if not is_engine_repo:
        scan_folders.append("skills")

    project_skills: list[dict[str, Any]] = []
    seen_skill_ids: set[str] = set()
    seen_skill_paths: set[Path] = set()

    for folder_rel in scan_folders:
        base_dir = proj_resolved / folder_rel
        if not base_dir.is_dir():
            continue
        try:
            children = sorted(base_dir.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            skill_md = child / "SKILL.md"
            if not skill_md.is_file():
                continue
            skill_id = child.name
            norm_md = norm_resolved_path(skill_md)
            if skill_id in seen_skill_ids or norm_md in seen_skill_paths:
                continue
            seen_skill_ids.add(skill_id)
            seen_skill_paths.add(norm_md)
            try:
                raw = _read_text_lossy(skill_md)
            except OSError:
                continue
            meta, body = parse_frontmatter(raw)
            project_skills.append(
                {
                    "id": skill_id,
                    "name": (meta.get("name") or skill_id).strip(),
                    "path": skill_md.relative_to(proj_resolved).as_posix(),
                    "sourceDir": folder_rel,
                    "description": _extract_skill_description(meta, body),
                    "lines": len(raw.splitlines()),
                    "scope": "project",
                }
            )

    return {
        "provided": True,
        "exists": True,
        "root": str(proj_resolved),
        "isEngineRepo": is_engine_repo,
        "instructionFiles": instruction_files,
        "skills": project_skills,
    }


def build_catalog_report(
    engine_root: Path,
    home_dir: Path,
    rsi_home: Path,
    project_dir: Path | None = None,
) -> dict[str, Any]:
    engine_resolved = engine_root.resolve()
    rsi_resolved = rsi_home.resolve()

    # Tier 3: Official Engine
    engine_public_rows = read_jsonl(engine_resolved / "learning" / "observations.jsonl")
    engine_skills = collect_skills(engine_resolved, engine_public_rows)
    engine_rules = collect_rules(engine_resolved, engine_public_rows)
    engine_templates = collect_openui_templates(engine_resolved)
    cli_commands = collect_cli_commands()
    engine_skill_ids = {s["id"] for s in engine_skills}

    # Tier 2: Personal Space (~/.agent-rsi)
    personal_staged_rows = read_jsonl(rsi_resolved / "learning" / "staged.jsonl")
    personal_confirmed_rows = read_jsonl(rsi_resolved / "learning" / "observations.jsonl")
    raw_personal_skills = collect_skills_from_dir(
        rsi_resolved / "skills", personal_confirmed_rows, scope="personal"
    )
    personal_skills: list[dict[str, Any]] = [
        {**s, "overridesEngine": s["id"] in engine_skill_ids}
        for s in raw_personal_skills
    ]
    personal_rules = [
        {"name": name, "bytes": len(content.encode("utf-8"))}
        for name, content in collect_personal_rules(rsi_resolved)
    ]
    personal_section: dict[str, Any] = {
        "rsiHome": str(rsi_resolved),
        "initialized": (rsi_resolved / "config.json").exists(),
        "personalRules": personal_rules,
        "personalSkills": personal_skills,
        "stagedFunnel": _summarize_funnel(personal_staged_rows),
        "confirmedTotal": len(personal_confirmed_rows),
    }

    # Tier 1: Current Business Project
    project_section = collect_project_context(project_dir, engine_resolved)

    # Effective merged resolution (Project > Personal > Engine)
    proj_by_id = {s["id"]: s for s in project_section["skills"]}
    pers_by_id = {s["id"]: s for s in personal_skills}
    eng_by_id = {s["id"]: s for s in engine_skills}
    all_ids = set(proj_by_id) | set(pers_by_id) | set(eng_by_id)

    proj_winners: list[dict[str, Any]] = []
    pers_winners: list[dict[str, Any]] = []
    eng_winners_map: dict[str, dict[str, Any]] = {}

    for sid in sorted(all_ids):
        in_proj = sid in proj_by_id
        in_pers = sid in pers_by_id
        in_eng = sid in eng_by_id
        if in_proj:
            winner = proj_by_id[sid]
            scope = "project"
            overrides = [
                tier
                for tier, present in (("personal", in_pers), ("engine", in_eng))
                if present
            ]
        elif in_pers:
            winner = pers_by_id[sid]
            scope = "personal"
            overrides = ["engine"] if in_eng else []
        else:
            winner = eng_by_id[sid]
            scope = "engine"
            overrides = []

        resolved_item: dict[str, Any] = {
            "id": sid,
            "name": winner["name"],
            "scope": scope,
            "path": winner["path"],
            "lines": winner["lines"],
            "description": winner["description"],
            "overrides": overrides,
        }
        if scope == "project":
            proj_winners.append(resolved_item)
        elif scope == "personal":
            pers_winners.append(resolved_item)
        else:
            eng_winners_map[sid] = resolved_item

    eng_winners: list[dict[str, Any]] = []
    for pref in PREFERRED_SKILL_ORDER:
        if pref in eng_winners_map:
            eng_winners.append(eng_winners_map.pop(pref))
    for sid in sorted(eng_winners_map):
        eng_winners.append(eng_winners_map[sid])

    effective_skills = proj_winners + pers_winners + eng_winners

    return {
        "version": VERSION,
        "priorityOrder": ["project", "personal", "engine"],
        "project": project_section,
        "personal": personal_section,
        "engine": {
            "version": VERSION,
            "engineRoot": str(engine_resolved),
            "skills": engine_skills,
            "rules": engine_rules,
            "templates": engine_templates,
            "cliCommands": cli_commands,
        },
        "effectiveSkills": effective_skills,
        "contextMode": context_mode_status(home_dir),
        "agents": diagnose_agents(engine_resolved, home_dir, rsi_resolved),
    }


def build_personal_catalog_markdown(report: dict[str, Any]) -> str:
    personal = report["personal"]
    engine = report["engine"]
    funnel = personal["stagedFunnel"]
    agents = report["agents"]

    installed_agents = [
        ag for ag, info in agents.items() if info.get("state") == "installed"
    ]
    agents_summary = ", ".join(installed_agents) if installed_agents else "none"

    lines: list[str] = [
        "# AgentRSI 本机能力目录快照（Personal + Engine）",
        "",
        "> Auto-generated by `bootstrap` / `update` / `sync` — DO NOT EDIT MANUALLY.",
        "> 本文件已被 `~/.agent-rsi/.gitignore` 默认忽略；如需叠加扫描当前业务项目的项目级技能与规范，请运行：",
        "> `python <engine>/scripts/rsi.py catalog --project .`",
        "",
        "## 环境概览",
        "",
        f"- **引擎版本**：`v{engine['version']}`",
        f"- **只读引擎目录**：`{engine['engineRoot']}`",
        f"- **个人进化空间**：`{personal['rsiHome']}`",
        f"- **已就绪客户端**：`{agents_summary}`",
        "- " + context_mode_summary(report["contextMode"]),
        f"- **个人经验漏斗**：待确认 `{funnel['pending']}` 条（重复观察 `{funnel['recurring']}` 条），已确认个人台账 `{personal['confirmedTotal']}` 条",
        "",
        "## 生效技能清单（Personal 优先于 Engine）",
        "",
        "| 生效层级 | Skill ID | 入口路径 | 行数 | 覆盖关系 | 说明 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for skill in report["effectiveSkills"]:
        ov_text = (
            f"覆盖 {', '.join(skill['overrides'])}" if skill["overrides"] else "—"
        )
        lines.append(
            "| `{scope}` | `{sid}` | `{path}` | {line_cnt} | {ov} | {desc} |".format(
                scope=escape_md_cell(str(skill["scope"])),
                sid=escape_md_cell(str(skill["id"])),
                path=escape_md_cell(str(skill["path"])),
                line_cnt=skill["lines"],
                ov=escape_md_cell(ov_text),
                desc=escape_md_cell(str(skill["description"] or "—")),
            )
        )

    lines.extend(["", "## 协作规则与交互沙盘模板", ""])
    if personal["personalRules"]:
        rule_items = ", ".join(
            f"`rules/{r['name']}` ({r['bytes']} B)" for r in personal["personalRules"]
        )
        lines.append(f"- **个人规则扩展**：{rule_items}")
    else:
        lines.append("- **个人规则扩展**：暂无启用的个人规则（可编辑 `rules/personal.md`）")

    eng_rule_items = ", ".join(
        f"`{r['path']}` ({r['bytes']}/{r['byteLimit']} B)" for r in engine["rules"]
    )
    lines.append(f"- **官方规则基线**：{eng_rule_items or '—'}")
    tpl_items = ", ".join(f"`{t['name']}`" for t in engine["templates"])
    lines.append(f"- **交互拍板沙盘模板**：{tpl_items or '—'}")

    lines.extend(
        [
            "",
            "## CLI 子命令速查",
            "",
            "| 子命令 | 用法 | 说明 |",
            "| --- | --- | --- |",
        ]
    )
    for cmd in engine["cliCommands"]:
        lines.append(
            "| `{name}` | `{usage}` | {help_text} |".format(
                name=escape_md_cell(cmd["name"]),
                usage=escape_md_cell(cmd["usage"]),
                help_text=escape_md_cell(cmd["help"]),
            )
        )

    return "\n".join(lines) + "\n"


def refresh_personal_catalog(
    engine_root: Path, home_dir: Path, rsi_home: Path
) -> Path:
    report = build_catalog_report(
        engine_root, home_dir, rsi_home, project_dir=None
    )
    catalog_md = build_personal_catalog_markdown(report)
    out_path = rsi_home / "catalog.md"
    write_text(out_path, catalog_md)
    return out_path


def cmd_catalog(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    home_dir = resolve_home_dir(args)
    project_dir = (
        Path(args.project).expanduser().resolve() if args.project else None
    )
    report = build_catalog_report(
        engine_root, home_dir, rsi_home, project_dir=project_dir
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    proj = report["project"]
    pers = report["personal"]
    eng = report["engine"]
    funnel = pers["stagedFunnel"]

    print("=== AgentRSI Panoramic Catalog ===")
    print("Priority         : Tier 1 Project > Tier 2 Personal (~/.agent-rsi) > Tier 3 Official Engine")
    print(f"Engine Repo (RO) : {eng['engineRoot']} (v{eng['version']})")
    print(
        f"Personal RSI (RW): {pers['rsiHome']} "
        f"[{'initialized' if pers['initialized'] else 'not initialized'}]"
    )

    print("\nTier 1 · Project Context:")
    if not proj["provided"]:
        print("  (not provided — pass `--project .` to scan current business project rules & skills)")
    elif not proj["exists"]:
        print(f"  [WARN] project directory not found: {proj['root']}")
    else:
        tag = " [engine repo — official skills kept in Tier 3]" if proj["isEngineRepo"] else ""
        print(f"  Root             : {proj['root']}{tag}")
        if proj["instructionFiles"]:
            instr_str = ", ".join(
                f"{f['path']} ({f['lines']}L)" if f["lines"] is not None else f["path"]
                for f in proj["instructionFiles"]
            )
            print(f"  Instruction Files: {instr_str}")
        else:
            print("  Instruction Files: (none)")
        if proj["skills"]:
            print(f"  Project Skills   : {len(proj['skills'])}")
            for sk in proj["skills"]:
                print(f"    - [project] {sk['id']} ({sk['lines']} lines) -> {sk['path']}")
        else:
            print("  Project Skills   : (none)")

    print("\nTier 2 · Personal Space (~/.agent-rsi):")
    print(
        f"  Ledger           : staged pending={funnel['pending']} (recurring={funnel['recurring']}), "
        f"confirmed={pers['confirmedTotal']}"
    )
    if pers["personalRules"]:
        pr_str = ", ".join(f"{r['name']} ({r['bytes']}B)" for r in pers["personalRules"])
        print(f"  Personal Rules   : {pr_str}")
    else:
        print("  Personal Rules   : (none active)")
    if pers["personalSkills"]:
        print(f"  Personal Skills  : {len(pers['personalSkills'])}")
        for sk in pers["personalSkills"]:
            ov = " [overrides engine]" if sk.get("overridesEngine") else ""
            print(f"    - [personal] {sk['id']} ({sk['lines']} lines){ov} -> {sk['path']}")
    else:
        print("  Personal Skills  : (none)")

    print("\nTier 3 · Official Engine:")
    print(
        f"  Built-in Assets  : {len(eng['skills'])} skills, {len(eng['rules'])} rules, "
        f"{len(eng['templates'])} OpenUI templates, {len(eng['cliCommands'])} CLI commands"
    )
    print(
        "  CLI Subcommands  : "
        + ", ".join(c["name"] for c in eng["cliCommands"])
    )

    print(f"\nEffective Skills ({len(report['effectiveSkills'])} resolved):")
    for sk in report["effectiveSkills"]:
        ov = f" (overrides: {', '.join(sk['overrides'])})" if sk["overrides"] else ""
        print(f"  - [{sk['scope']:<8}] {sk['id']} ({sk['lines']} lines) -> {sk['path']}{ov}")

    print(context_mode_summary(report["contextMode"]))
    print("\nConnected Agents:")
    for agent_name, info in report["agents"].items():
        print(f"  - {agent_name:<7}: {info['state']}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: doctor
# ---------------------------------------------------------------------------


def list_tracked_files(repo_root: Path) -> list[str]:
    if not (repo_root / ".git").exists():
        return []
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def iter_public_text_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    for root, dirs, filenames in os.walk(repo_root):
        dirs[:] = [d for d in sorted(dirs) if d not in SKIP_DIRS]
        root_path = Path(root)
        for fname in sorted(filenames):
            if fname == ".git":
                continue
            fpath = root_path / fname
            if is_local_private_file(fpath):
                continue
            files.append(fpath)
    return files


def run_doctor(repo_root: Path) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. Tracked *.local.* check
    for rel in list_tracked_files(repo_root):
        if is_local_private_file(Path(rel)):
            errors.append(
                {
                    "kind": "tracked_local_file",
                    "file": rel,
                    "message": f"私有本地文件被 Git 跟踪: {rel}",
                }
            )

    # 2-5. Leak scan across all public text files
    scanned_files = 0
    for fpath in iter_public_text_files(repo_root):
        rel = fpath.relative_to(repo_root).as_posix()
        try:
            raw = fpath.read_bytes()
        except OSError as exc:
            errors.append({"kind": "read_error", "file": rel, "message": str(exc)})
            continue
        if b"\x00" in raw:
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(
                {
                    "kind": "encoding_error",
                    "file": rel,
                    "message": "文件不是合法 UTF-8 编码",
                }
            )
            continue
        scanned_files += 1
        errors.extend(scan_text_for_leaks(text, rel))

    # 6. Budget & frontmatter checks
    obs_path = repo_root / "learning" / "observations.jsonl"
    observations: list[dict[str, Any]] = []
    try:
        observations = read_jsonl(obs_path)
        for idx, obs in enumerate(observations, start=1):
            validate_observation(obs, idx)
    except ValueError as exc:
        errors.append(
            {
                "kind": "ledger_schema",
                "file": "learning/observations.jsonl",
                "message": str(exc),
            }
        )

    for rule in collect_rules(repo_root, observations):
        if rule["bytes"] > RULE_BYTE_LIMIT:
            errors.append(
                {
                    "kind": "rule_budget",
                    "file": rule["path"],
                    "message": f"规则体积 {rule['bytes']} bytes 超过上限 {RULE_BYTE_LIMIT} bytes",
                }
            )

    for skill in collect_skills(repo_root, observations):
        if not skill["frontmatterOk"]:
            errors.append(
                {
                    "kind": "skill_frontmatter",
                    "file": skill["path"],
                    "message": "SKILL.md 缺少必填 frontmatter 字段 name 或 description",
                }
            )
        if skill["lines"] > SKILL_HARD_LINE_LIMIT:
            errors.append(
                {
                    "kind": "skill_budget",
                    "file": skill["path"],
                    "message": f"SKILL.md 行数 {skill['lines']} 超过硬上限 {SKILL_HARD_LINE_LIMIT}",
                }
            )
        elif skill["lines"] > SKILL_SOFT_LINE_LIMIT:
            warnings.append(
                {
                    "kind": "skill_budget_soft",
                    "file": skill["path"],
                    "message": f"SKILL.md 行数 {skill['lines']} 超过软上限 {SKILL_SOFT_LINE_LIMIT}，建议拆分至 references/",
                }
            )

    # 7. Drift check (inbox.md, site/ledger-data.js & skills/ask-agent-rsi/references/engine-catalog.md)
    if obs_path.exists() and not any(e["kind"] == "ledger_schema" for e in errors):
        expected_inbox = build_inbox_markdown(observations, personal=False)
        inbox_path = repo_root / "learning" / "inbox.md"
        if not inbox_path.exists() or read_text(inbox_path) != expected_inbox:
            errors.append(
                {
                    "kind": "render_drift",
                    "file": "learning/inbox.md",
                    "message": "learning/inbox.md 与 observations.jsonl 不一致，请运行 python scripts/rsi.py render --engine",
                }
            )

        expected_catalog = build_engine_catalog_markdown(repo_root, observations)
        catalog_path = repo_root / ENGINE_CATALOG_REL
        if not catalog_path.exists() or read_text(catalog_path) != expected_catalog:
            errors.append(
                {
                    "kind": "render_drift",
                    "file": ENGINE_CATALOG_REL,
                    "message": f"{ENGINE_CATALOG_REL} 与引擎能力清单不一致，请运行 python scripts/rsi.py render --engine",
                }
            )

        expected_js = build_ledger_data_js(repo_root, observations)
        site_js_path = repo_root / "site" / "ledger-data.js"
        if not site_js_path.exists() or read_text(site_js_path) != expected_js:
            errors.append(
                {
                    "kind": "render_drift",
                    "file": "site/ledger-data.js",
                    "message": "site/ledger-data.js 与 observations.jsonl 不一致，请运行 python scripts/rsi.py render --engine",
                }
            )

    return {
        "ok": len(errors) == 0,
        "scannedFiles": scanned_files,
        "errorCount": len(errors),
        "warningCount": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def cmd_doctor(args: argparse.Namespace, repo_root: Path) -> int:
    result = run_doctor(repo_root)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1

    print(
        f"=== AgentRSI Doctor ===\n"
        f"Scanned {result['scannedFiles']} public files | "
        f"errors={result['errorCount']} | warnings={result['warningCount']}"
    )
    for err in result["errors"]:
        loc = f"{err['file']}:{err['line']}" if "line" in err else err["file"]
        print(f"  [ERROR] {loc} ({err['kind']}): {err['message']}")
    for warn in result["warnings"]:
        print(f"  [WARN]  {warn['file']} ({warn['kind']}): {warn['message']}")
    if result["ok"] and result["warningCount"] == 0:
        print("PASS: 0 errors, 0 leak warnings, all budgets & renders in sync.")
    return 0 if result["ok"] else 1


# ---------------------------------------------------------------------------
# Subcommand: sync (Multi-Agent Canonical Mount & Fenced Rules)
# ---------------------------------------------------------------------------


def build_fenced_rules_block(
    engine_root: Path, rsi_home: Path | None = None
) -> str:
    rules_file = engine_root / "rules" / "AGENTS.md"
    if not rules_file.exists():
        raise FileNotFoundError(f"Missing {rules_file}")
    _, body = parse_frontmatter(read_text(rules_file))
    if rsi_home is not None:
        header_line = (
            f"> AgentRSI 引擎目录（只读）：`{engine_root.resolve()}` | "
            f"个人进化空间（读写）：`{rsi_home.resolve()}`"
        )
    else:
        header_line = f"> AgentRSI 引擎目录（只读）：`{engine_root.resolve()}`"

    parts = [
        FENCE_BEGIN,
        header_line,
        "",
        body.strip(),
    ]
    rules_dir = engine_root / "rules"
    for local_rule in sorted(rules_dir.glob("*.local.md")):
        local_text = strip_html_comments(read_text(local_rule))
        if local_text:
            parts.extend(["", f"<!-- local-overlay: {local_rule.name} -->", local_text])
    for name, personal_text in collect_personal_rules(rsi_home):
        parts.extend(["", f"<!-- personal-rules: {name} -->", personal_text])
    parts.append(FENCE_END)
    return "\n".join(parts) + "\n"


def merge_fenced_markdown(existing: str, block: str) -> str:
    block_clean = block.strip()
    if FENCE_BEGIN in existing and FENCE_END in existing:
        pattern = re.compile(
            re.escape(FENCE_BEGIN) + r".*?" + re.escape(FENCE_END),
            re.DOTALL,
        )
        updated = pattern.sub(lambda _: block_clean, existing, count=1)
        return updated.rstrip() + "\n"

    if LEGACY_FENCE_BEGIN in existing and LEGACY_FENCE_END in existing:
        pattern = re.compile(
            re.escape(LEGACY_FENCE_BEGIN) + r".*?" + re.escape(LEGACY_FENCE_END),
            re.DOTALL,
        )
        updated = pattern.sub(lambda _: block_clean, existing, count=1)
        return updated.rstrip() + "\n"

    lines = existing.splitlines()
    legacy_line_idx = None
    in_code_fence = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_fence = not in_code_fence
            continue
        if not in_code_fence and stripped == LEGACY_SECTION_HEADING:
            legacy_line_idx = idx
            break
    if legacy_line_idx is not None:
        end_line_idx = len(lines)
        in_code_fence = False
        for idx in range(legacy_line_idx + 1, len(lines)):
            stripped = lines[idx].strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_code_fence = not in_code_fence
                continue
            if not in_code_fence and (
                lines[idx].startswith("# ") or lines[idx].startswith("## ")
            ):
                end_line_idx = idx
                break
        prefix = "\n".join(lines[:legacy_line_idx]).rstrip()
        suffix = "\n".join(lines[end_line_idx:]).strip("\n").rstrip()
        parts = [p for p in (prefix, block_clean, suffix) if p]
        return "\n\n".join(parts) + "\n"

    if existing.strip():
        return existing.rstrip() + "\n\n" + block_clean + "\n"
    return block_clean + "\n"


def sync_dir_link(
    link_path: Path,
    target_path: Path,
    dry_run: bool,
    actions: list[str],
    warnings: list[str],
    repoint_if_link: bool = True,
) -> None:
    if is_link_or_junction(link_path):
        if same_resolved_path(link_path, target_path):
            actions.append(f"ok link: {link_path} -> {target_path}")
            return
        old_target = resolve_link_target(link_path)
        if repoint_if_link:
            actions.append(
                f"{'[dry-run] ' if dry_run else ''}repoint split-brain link: "
                f"{link_path} ({old_target} -> {target_path})"
            )
            if not dry_run:
                remove_link_only(link_path)
                create_dir_link(link_path, target_path)
            return
        warnings.append(
            f"existing link {link_path} points to {old_target} (expected {target_path})"
        )
        return

    if link_path.exists():
        warnings.append(
            f"skipped non-link path {link_path}; please back up or remove manually before linking"
        )
        return

    actions.append(
        f"{'[dry-run] ' if dry_run else ''}create link: {link_path} -> {target_path}"
    )
    if not dry_run:
        create_dir_link(link_path, target_path)


def sync_markdown_file(
    target_file: Path,
    fenced_block: str,
    dry_run: bool,
    actions: list[str],
) -> None:
    existing = read_text(target_file) if target_file.exists() else ""
    merged = merge_fenced_markdown(existing, fenced_block)
    if existing == merged:
        actions.append(f"ok rules: {target_file}")
        return
    actions.append(
        f"{'[dry-run] ' if dry_run else ''}sync fenced rules: {target_file}"
    )
    if not dry_run:
        write_text(target_file, merged)


def detect_installed_agents(home_dir: Path) -> list[str]:
    detected: list[str] = []
    if (home_dir / ".gemini" / "config").exists():
        detected.append("agy")
    if (home_dir / ".codex").exists() or (home_dir / ".agents").exists():
        detected.append("codex")
    if (home_dir / ".claude").exists():
        detected.append("claude")
    if (home_dir / ".cursor").exists():
        detected.append("cursor")
    return detected


def prune_stale_skill_links(
    skill_dirs: list[Path],
    merged_skills: dict[str, Path],
    canonical_root: Path,
    effective_rsi_home: Path,
    dry_run: bool,
    actions: list[str],
) -> None:
    """Prune retired skill links pointing into engine/skills or rsi_home/skills only."""
    engine_skills_root = canonical_root / "skills"
    personal_skills_root = effective_rsi_home / "skills"
    seen_dirs: set[Path] = set()
    for sdir in skill_dirs:
        if not sdir.is_dir():
            continue
        norm_dir = norm_resolved_path(sdir)
        if norm_dir in seen_dirs:
            continue
        seen_dirs.add(norm_dir)
        for name in sorted(os.listdir(sdir)):
            if name in merged_skills:
                continue
            entry = sdir / name
            if not is_link_or_junction(entry):
                continue
            target = resolve_link_target(entry)
            if target is None:
                continue
            if is_same_or_subpath(target, engine_skills_root) or is_same_or_subpath(
                target, personal_skills_root
            ):
                actions.append(
                    f"{'[dry-run] ' if dry_run else ''}prune retired skill link: {entry} -> {target}"
                )
                if not dry_run:
                    remove_link_only(entry)


def run_sync(
    engine_root: Path,
    home_dir: Path,
    agents: list[str],
    dry_run: bool,
    rsi_home: Path | None = None,
) -> dict[str, Any]:
    canonical_root = engine_root.resolve()
    effective_rsi_home = (
        rsi_home.resolve()
        if rsi_home is not None
        else (home_dir / ".agent-rsi").resolve()
    )
    _, personal_skills, merged_skills, overridden = collect_skill_sources(
        canonical_root, effective_rsi_home
    )
    fenced_block = build_fenced_rules_block(canonical_root, effective_rsi_home)
    has_personal_rules = bool(collect_personal_rules(effective_rsi_home))

    actions: list[str] = []
    warnings: list[str] = []
    for name in overridden:
        actions.append(
            f"note: personal skill '{name}' from {effective_rsi_home / 'skills' / name} "
            f"overrides engine skill"
        )

    explicit_all = agents == ["all"]
    selected = ["agy", "codex", "claude", "cursor"] if explicit_all else list(agents)

    if "agy" in selected:
        agy_plugins_dir = home_dir / ".gemini" / "config" / "plugins"
        agy_plugin = agy_plugins_dir / PLUGIN_NAME
        legacy_agy_plugin = agy_plugins_dir / LEGACY_PLUGIN_NAME
        sync_dir_link(agy_plugin, canonical_root, dry_run, actions, warnings)
        if is_link_or_junction(legacy_agy_plugin):
            actions.append(
                f"{'[dry-run] ' if dry_run else ''}migrate legacy plugin link: "
                f"remove {legacy_agy_plugin}"
            )
            if not dry_run:
                remove_link_only(legacy_agy_plugin)

        cfg_path = home_dir / ".gemini" / "config" / "config.json"
        cfg: dict[str, Any] = {}
        if cfg_path.exists():
            try:
                loaded = json.loads(read_text(cfg_path))
                if isinstance(loaded, dict):
                    cfg = loaded
            except ValueError:
                warnings.append(f"invalid JSON in {cfg_path}; refusing to overwrite")
                cfg = {}
        if not (cfg_path.exists() and not cfg):
            plugins_map = cfg.get("plugins")
            if not isinstance(plugins_map, dict):
                plugins_map = {}
            before = json.dumps(cfg, sort_keys=True)
            plugins_map[PLUGIN_NAME] = {"enabled": True}
            removed_legacy_cfg = plugins_map.pop(LEGACY_PLUGIN_NAME, None) is not None
            cfg["plugins"] = plugins_map
            after = json.dumps(cfg, sort_keys=True)
            if before == after and cfg_path.exists():
                actions.append(f"ok config: {cfg_path}")
            else:
                cfg_action = (
                    f"migrate plugin config ({LEGACY_PLUGIN_NAME} -> {PLUGIN_NAME}) in {cfg_path}"
                    if removed_legacy_cfg
                    else f"enable plugin in {cfg_path}"
                )
                actions.append(f"{'[dry-run] ' if dry_run else ''}{cfg_action}")
                if not dry_run:
                    write_text(
                        cfg_path,
                        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
                    )

        # Link personal skills into AGY skills dir so personal skills work in AGY
        agy_skills_dir = home_dir / ".gemini" / "config" / "skills"
        for sname, sdir in personal_skills.items():
            sync_dir_link(agy_skills_dir / sname, sdir, dry_run, actions, warnings)

        gemini_md_path = home_dir / ".gemini" / "config" / "GEMINI.md"
        gemini_text = read_text(gemini_md_path) if gemini_md_path.exists() else ""
        if has_personal_rules or (
            FENCE_BEGIN in gemini_text or LEGACY_FENCE_BEGIN in gemini_text
        ):
            sync_markdown_file(
                gemini_md_path,
                fenced_block,
                dry_run,
                actions,
            )

        # Auto-heal stale split-brain links in legacy skill mounts
        for legacy_root in (
            home_dir / ".gemini" / "config" / "skills",
            home_dir / ".agents" / "skills",
        ):
            if not legacy_root.exists():
                continue
            for sname, expected_dir in merged_skills.items():
                legacy_link = legacy_root / sname
                if is_link_or_junction(legacy_link) and not same_resolved_path(
                    legacy_link, expected_dir
                ):
                    sync_dir_link(
                        legacy_link, expected_dir, dry_run, actions, warnings
                    )

    if "codex" in selected:
        codex_skills_dir = home_dir / ".agents" / "skills"
        for sname, sdir in merged_skills.items():
            sync_dir_link(
                codex_skills_dir / sname, sdir, dry_run, actions, warnings
            )
        sync_markdown_file(
            home_dir / ".codex" / "AGENTS.md", fenced_block, dry_run, actions
        )

    if "claude" in selected:
        claude_skills_dir = home_dir / ".claude" / "skills"
        for sname, sdir in merged_skills.items():
            sync_dir_link(
                claude_skills_dir / sname, sdir, dry_run, actions, warnings
            )
        sync_markdown_file(
            home_dir / ".claude" / "CLAUDE.md", fenced_block, dry_run, actions
        )

    if "cursor" in selected:
        cursor_root = home_dir / ".cursor"
        if cursor_root.exists() or not explicit_all:
            cursor_plugins_dir = cursor_root / "plugins" / "local"
            cursor_plugin = cursor_plugins_dir / PLUGIN_NAME
            legacy_cursor_plugin = cursor_plugins_dir / LEGACY_PLUGIN_NAME
            sync_dir_link(cursor_plugin, canonical_root, dry_run, actions, warnings)
            if is_link_or_junction(legacy_cursor_plugin):
                actions.append(
                    f"{'[dry-run] ' if dry_run else ''}migrate legacy plugin link: "
                    f"remove {legacy_cursor_plugin}"
                )
                if not dry_run:
                    remove_link_only(legacy_cursor_plugin)
            cursor_skills_dir = cursor_root / "skills"
            for sname, sdir in personal_skills.items():
                sync_dir_link(
                    cursor_skills_dir / sname, sdir, dry_run, actions, warnings
                )
            if cursor_skills_dir.exists():
                for sname, expected_dir in merged_skills.items():
                    legacy_link = cursor_skills_dir / sname
                    if is_link_or_junction(legacy_link) and not same_resolved_path(
                        legacy_link, expected_dir
                    ):
                        sync_dir_link(
                            legacy_link, expected_dir, dry_run, actions, warnings
                        )
        else:
            actions.append(
                "skip cursor: ~/.cursor not detected (pass --agents cursor to force)"
            )

    prune_dirs: list[Path] = []
    if "agy" in selected:
        prune_dirs.extend(
            [
                home_dir / ".gemini" / "config" / "skills",
                home_dir / ".agents" / "skills",
            ]
        )
    if "codex" in selected:
        prune_dirs.append(home_dir / ".agents" / "skills")
    if "claude" in selected:
        prune_dirs.append(home_dir / ".claude" / "skills")
    if "cursor" in selected and ((home_dir / ".cursor").exists() or not explicit_all):
        prune_dirs.append(home_dir / ".cursor" / "skills")

    prune_stale_skill_links(
        prune_dirs,
        merged_skills,
        canonical_root,
        effective_rsi_home,
        dry_run,
        actions,
    )

    return {
        "dryRun": dry_run,
        "home": str(home_dir),
        "rsiHome": str(effective_rsi_home),
        "agents": selected,
        "actions": actions,
        "warnings": warnings,
    }


def _read_configured_agents(rsi_home: Path | None) -> list[str]:
    if rsi_home is None:
        return []
    cfg_path = rsi_home / "config.json"
    if not cfg_path.exists():
        return []
    try:
        loaded = json.loads(read_text(cfg_path))
    except (ValueError, OSError):
        return []
    if not isinstance(loaded, dict):
        return []
    raw_agents = loaded.get("agents")
    if not isinstance(raw_agents, list):
        return []
    valid = {str(a).strip().lower() for a in raw_agents if isinstance(a, str)}
    return [a for a in CANONICAL_AGENTS if a in valid]


def _merge_config_agents(rsi_home: Path, resolved_agents: list[str]) -> bool:
    """Merge resolved_agents into existing rsi_home/config.json without creating it."""
    cfg_path = rsi_home / "config.json"
    if not cfg_path.exists():
        return False
    try:
        loaded = json.loads(read_text(cfg_path))
    except (ValueError, OSError):
        return False
    if not isinstance(loaded, dict):
        return False
    existing_agents = _read_configured_agents(rsi_home)
    incoming = {str(a).strip().lower() for a in resolved_agents}
    merged = [a for a in CANONICAL_AGENTS if a in existing_agents or a in incoming]
    if loaded.get("agents") == merged:
        return False
    loaded["agents"] = merged
    loaded["updatedAt"] = (
        dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    )
    write_text(cfg_path, json.dumps(loaded, ensure_ascii=False, indent=2) + "\n")
    return True


def _parse_agent_targets(
    raw_spec: str,
    home_dir: Path,
    allow_auto: bool = True,
    rsi_home: Path | None = None,
) -> tuple[list[str], list[str], str | None]:
    """Parse --agents spec. Returns (sync_arg_agents, resolved_config_agents, note_or_error_is_none)."""
    tokens = [a.strip().lower() for a in raw_spec.split(",") if a.strip()]
    valid = {"all", *CANONICAL_AGENTS}
    if allow_auto:
        valid.add("auto")
    invalid = [a for a in tokens if a not in valid]
    if not tokens or invalid:
        return [], [], f"unsupported agent(s): {', '.join(invalid or [raw_spec])}"
    if "all" in tokens:
        configured = _read_configured_agents(rsi_home)
        resolved = ["agy", "codex", "claude"]
        if (
            (home_dir / ".cursor").exists()
            or "cursor" in tokens
            or "cursor" in configured
        ):
            resolved.append("cursor")
        if "cursor" in tokens or "cursor" in configured:
            return resolved, resolved, None
        return ["all"], resolved, None
    if "auto" in tokens:
        explicit = [t for t in tokens if t != "auto"]
        detected = detect_installed_agents(home_dir)
        configured = _read_configured_agents(rsi_home)
        combined = [
            a
            for a in CANONICAL_AGENTS
            if a in explicit or a in detected or a in configured
        ]
        if combined:
            return combined, combined, None
        fallback = ["codex", "claude"]
        return (
            fallback,
            fallback,
            "未检测到已有客户端配置目录，已按默认基线装配 codex, claude（可随时通过 --agents 追加 agy/cursor）。",
        )
    deduped = list(dict.fromkeys(tokens))
    return deduped, deduped, None


def cmd_sync(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2
    home_dir = resolve_home_dir(args)
    sync_agents, resolved_agents, note_or_err = _parse_agent_targets(
        args.agents, home_dir, allow_auto=True, rsi_home=rsi_home
    )
    if not sync_agents:
        print(f"Error: {note_or_err}", file=sys.stderr)
        return 2
    res = run_sync(engine_root, home_dir, sync_agents, args.dry_run, rsi_home=rsi_home)
    if (rsi_home / "config.json").exists() and not args.dry_run:
        if _merge_config_agents(rsi_home, resolved_agents):
            res["actions"].append(f"update config agents: {rsi_home / 'config.json'}")
        cat_path = refresh_personal_catalog(engine_root, home_dir, rsi_home)
        res["actions"].append(f"refresh personal catalog: {cat_path}")
    print(f"=== AgentRSI Sync {'(DRY-RUN) ' if res['dryRun'] else ''}===")
    if note_or_err:
        print(f"  [NOTE] {note_or_err}")
    for act in res["actions"]:
        print(f"  * {act}")
    for warn in res["warnings"]:
        print(f"  [WARN] {warn}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: bootstrap & selftest
# ---------------------------------------------------------------------------


# Context Mode owns its config, hook trust, index and diagnostics.
CM_AGENTS = {"codex": "codex", "claude": "claude-code"}
CM_PACKAGE = "context-mode@2.2.20"


def _cm_executable(name: str) -> str | None:
    # Python <3.12 on Windows prepends cwd for bare names and skips PATHEXT
    # for absolute paths. npm's extensionless shim is a POSIX shell script.
    suffixes = (".exe", ".cmd", ".bat", ".com") if os.name == "nt" else ("",)
    cwd = Path.cwd()
    for entry in os.get_exec_path():
        directory = Path(entry)
        if directory.is_absolute() and directory != cwd:
            for suffix in suffixes:
                candidate = directory / (name + suffix)
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    return str(candidate)
    return None


def _cm_config(home: Path, agent: str) -> Path:
    env, filename = ("CODEX_HOME", "config.toml") if agent == "codex" else ("CLAUDE_CONFIG_DIR", "settings.json")
    directory = home / f".{agent}"
    if home == Path.home().resolve() and os.environ.get(env):
        directory = Path(os.environ[env])
    return directory / filename


def _cm_targets(spec: str, home: Path) -> list[str]:
    # Shared skills, old mount records and RSI-created instruction files do not
    # establish that a client is installed. Decide before bootstrap writes files.
    tokens = {s.strip().lower() for s in spec.split(",")}
    return [
        a for a in CM_AGENTS
        if a in tokens or "all" in tokens or ("auto" in tokens and (
            _cm_config(home, a).is_file() or (home == Path.home().resolve() and _cm_executable(a))
        ))
    ]


def context_mode_status(home: Path) -> dict[str, Any]:
    """Passive hints only. Never run a client or read its session store here."""
    configured = []
    try:
        toml = read_text(_cm_config(home, "codex"))
        if re.search(r"""(?m)^\s*\[(?:mcp_servers\.["']?context-mode["']?|plugins\.["']context-mode@context-mode["'])\]""", toml):
            configured.append("codex")
    except (OSError, UnicodeError):
        pass
    try:
        settings = json.loads(read_text(_cm_config(home, "claude")))
        if settings.get("enabledPlugins", {}).get("context-mode@context-mode") is True:
            configured.append("claude")
    except (OSError, ValueError, AttributeError):
        pass
    cli = _cm_executable("context-mode")
    version = None
    if cli:
        # npm uses a .cmd shim on Windows and a symlink on POSIX.
        package = (Path(cli).parent / "node_modules/context-mode" if os.name == "nt"
                   else Path(cli).resolve().parent)
        try:
            meta = json.loads(read_text(package / "package.json"))
            if meta.get("name") == "context-mode" and re.fullmatch(r"\d+\.\d+\.\d+", str(meta.get("version"))):
                version = meta["version"]
        except (OSError, ValueError, AttributeError):
            pass
    return {"cli": bool(cli), "version": version, "configured": configured}


def context_mode_summary(info: dict[str, Any]) -> str:
    cli = info["version"] or ("已发现" if info["cli"] else "未发现")
    return f"Context Mode CLI {cli} · 检测到配置 {', '.join(info['configured']) or '无'}"


def run_context_mode(action: str, home: Path, agents: list[str], *,
                     dry_run: bool = False, as_json: bool = False) -> int:
    targets = [CM_AGENTS[a] for a in agents if a in CM_AGENTS]
    if not targets:
        print("Context Mode 仅适配 Codex / Claude Code，未选择支持的客户端。", file=sys.stderr)
        return 2
    ids = ",".join(targets)
    cli = _cm_executable("context-mode")
    setup = ["setup", "--agents", ids, "--yes"]
    if dry_run:
        if not cli:
            print(f"[dry-run] npm install -g {CM_PACKAGE}")
        print("[dry-run] context-mode", *setup)
        return 0
    if home != Path.home().resolve():
        print("外部安装和诊断不支持重定向 --home，请在目标用户环境中运行。", file=sys.stderr)
        return 2
    try:
        if action == "install":
            if not cli:
                npm = _cm_executable("npm")
                if not npm:
                    print("请先安装 Node.js >= 24.15 和 npm。", file=sys.stderr)
                    return 1
                result = subprocess.run([npm, "install", "-g", CM_PACKAGE], cwd=home, timeout=180)
                if result.returncode:
                    return result.returncode
                cli = _cm_executable("context-mode")
            if cli:
                return subprocess.run([cli, *setup], cwd=home, timeout=300).returncode
        if not cli:
            print("PATH 中未找到 context-mode CLI。插件用户可在客户端运行 /ctx-doctor。", file=sys.stderr)
            return 1
        result = subprocess.run(
            [cli, "doctor", "--agents", ids, "--json", "--no-input"],
            cwd=home, capture_output=True, text=True, encoding="utf-8", timeout=90,
        )
        # Raw reports include config diffs and local paths. Only expose check outcomes.
        report = context_mode_status(home)
        diagnostics = {}
        for row in json.loads(result.stdout)["agents"]:
            if row["id"] not in targets:
                continue
            checks = {"status": "PASS" if row["status"] == "PASS" else "FAIL"}
            for check in row["checks"]:
                if check["name"] in ("mcp", "hook", "hook-registered", "hook-enabled", "hook-runs", "hook-seen"):
                    checks[check["name"]] = (
                        "FAIL" if not check["ok"] else "WARN" if check.get("warn") else "PASS"
                    )
            diagnostics[row["id"]] = checks
        report["diagnostics"] = diagnostics
        if as_json:
            print(json.dumps(report, ensure_ascii=False))
        else:
            for name in targets:
                print(name, diagnostics.get(name, "未返回诊断结果"))
        return int(bool(result.returncode) or any(
            diagnostics.get(name, {}).get("status") != "PASS" for name in targets
        ))
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"Context Mode {action} 失败 ({type(exc).__name__})，请检查官方 CLI 和 Node 版本。", file=sys.stderr)
        return 1


def cmd_integration(args: argparse.Namespace, home: Path, rsi_home: Path) -> int:
    if args.action == "status" and not args.check:
        info = context_mode_status(home)
        print(json.dumps(info) if args.json else context_mode_summary(info))
        return 0
    _, agents, note = _parse_agent_targets(args.agents, home, rsi_home=rsi_home)
    if not agents:
        print(note, file=sys.stderr)
        return 2
    return run_context_mode(args.action, home, _cm_targets(args.agents, home), dry_run=getattr(args, "dry_run", False),
                            as_json=getattr(args, "json", False))


def cmd_bootstrap(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2

    home_dir = resolve_home_dir(args)
    sync_agents, resolved_agents, note_or_err = _parse_agent_targets(
        args.agents, home_dir, allow_auto=True, rsi_home=rsi_home
    )
    if not sync_agents:
        print(f"Error: {note_or_err}", file=sys.stderr)
        return 2

    cm_agents = _cm_targets(args.agents, home_dir) if args.with_context_mode else []
    init_actions = ensure_rsi_home(
        engine_root,
        rsi_home,
        agents=resolved_agents,
        dry_run=args.dry_run,
        home_dir=home_dir,
    )
    sync_res = run_sync(
        engine_root, home_dir, sync_agents, dry_run=args.dry_run, rsi_home=rsi_home
    )
    print(f"=== AgentRSI Bootstrap {'(DRY-RUN) ' if args.dry_run else ''}===")
    print(f"Engine Repo (RO) : {engine_root.resolve()}")
    print(f"Personal RSI (RW): {rsi_home.resolve()}")
    print(f"Target Agents    : {', '.join(resolved_agents)}")
    if note_or_err:
        print(f"  [NOTE] {note_or_err}")
    print("\n1. Personal Space Initialization:")
    for act in init_actions:
        print(f"  * {act}")
    print("\n2. Multi-Agent Mounts & Fenced Rules:")
    for act in sync_res["actions"]:
        print(f"  * {act}")
    for warn in sync_res["warnings"]:
        print(f"  [WARN] {warn}")
    code = 0
    if args.with_context_mode:
        print("\n3. Context Mode", flush=True)
        code = run_context_mode("install", home_dir, cm_agents, dry_run=args.dry_run)
        if code:
            print("Context Mode 未完成，AgentRSI 核心仍可独立使用。", file=sys.stderr)
    if not args.dry_run:
        refresh_personal_catalog(engine_root, home_dir, rsi_home)
    return code


def run_selftest(
    engine_root: Path, home_dir: Path, rsi_home: Path
) -> dict[str, Any]:
    """Run 6 non-destructive end-to-end verification checks."""
    checks: list[dict[str, Any]] = []
    boundary_err = validate_rsi_home(engine_root, rsi_home)

    # 1. engine_integrity
    missing_engine: list[str] = []
    if not (engine_root / "rules" / "AGENTS.md").exists():
        missing_engine.append("rules/AGENTS.md")
    for sk in CORE_ENGINE_SKILLS:
        if not (engine_root / "skills" / sk / "SKILL.md").exists():
            missing_engine.append(f"skills/{sk}/SKILL.md")
    for tpl in CORE_OUI_TEMPLATES:
        if not (engine_root / "templates" / "openui" / tpl).exists():
            missing_engine.append(f"templates/openui/{tpl}")
    for asset in CORE_CONSOLE_ASSETS:
        if not (engine_root / "templates" / "console" / asset).exists():
            missing_engine.append(f"templates/console/{asset}")
    tracked_local = [
        rel for rel in list_tracked_files(engine_root) if is_local_private_file(Path(rel))
    ]
    selftest_leaks = [
        p.name for p in engine_root.glob(".selftest-*")
    ] if engine_root.exists() else []

    if missing_engine or tracked_local or boundary_err or selftest_leaks:
        reasons: list[str] = []
        if missing_engine:
            reasons.append(f"缺少核心引擎文件: {', '.join(missing_engine)}")
        if tracked_local:
            reasons.append(f"引擎仓跟踪了私有文件: {', '.join(tracked_local)}")
        if boundary_err:
            reasons.append("rsi_home 落入引擎目录内，存在污染风险")
        if selftest_leaks:
            reasons.append(f"引擎目录残留自检临时项: {', '.join(selftest_leaks)}")
        checks.append(
            {
                "name": "engine_integrity",
                "ok": False,
                "detail": "；".join(reasons),
                "remediation": "请确认引擎仓库完整克隆自 vayneluo/agent-rsi 且个人目录位于引擎目录之外（如 ~/.agent-rsi）。",
            }
        )
    else:
        checks.append(
            {
                "name": "engine_integrity",
                "ok": True,
                "detail": (
                    f"只读引擎仓完整（规则、{len(CORE_ENGINE_SKILLS)} 项核心技能与 "
                    f"{len(CORE_OUI_TEMPLATES)} 套交互模板齐全，无隔离污染）。"
                ),
                "remediation": None,
            }
        )

    # 2. isolation_boundary
    iso_ok = False
    if boundary_err:
        checks.append(
            {
                "name": "isolation_boundary",
                "ok": False,
                "detail": boundary_err,
                "remediation": "请改用仓库外的个人目录（推荐默认 ~/.agent-rsi），重新运行 bootstrap。",
            }
        )
    else:
        required_personal = [
            rsi_home / "config.json",
            rsi_home / "rules" / "personal.md",
            rsi_home / "learning" / "observations.jsonl",
            rsi_home / "skills",
            rsi_home / "sandboxes",
        ]
        missing_personal = [
            str(p.relative_to(rsi_home).as_posix())
            for p in required_personal
            if not p.exists()
        ]
        if missing_personal:
            checks.append(
                {
                    "name": "isolation_boundary",
                    "ok": False,
                    "detail": f"个人空间尚未完整初始化，缺少: {', '.join(missing_personal)}",
                    "remediation": "请先运行 `python scripts/rsi.py bootstrap` 初始化 ~/.agent-rsi 目录。",
                }
            )
        else:
            probe = rsi_home / f".selftest-probe-{os.getpid()}-{time.time_ns()}.tmp"
            try:
                write_text(probe, "ok\n")
                probe.unlink()
                iso_ok = True
                checks.append(
                    {
                        "name": "isolation_boundary",
                        "ok": True,
                        "detail": f"个人进化空间 ({rsi_home}) 独立可写，与只读引擎仓物理隔离。",
                        "remediation": None,
                    }
                )
            except OSError as exc:
                checks.append(
                    {
                        "name": "isolation_boundary",
                        "ok": False,
                        "detail": f"个人空间不可写: {exc}",
                        "remediation": f"请检查 {rsi_home} 的目录读写权限后重试。",
                    }
                )
            finally:
                if probe.exists():
                    try:
                        probe.unlink()
                    except OSError:
                        pass

    # 3. ledger_roundtrip
    if not iso_ok:
        checks.append(
            {
                "name": "ledger_roundtrip",
                "ok": False,
                "detail": "因 isolation_boundary 未通过，已跳过记账闭环测试以避免写入错误目录。",
                "remediation": "先修复 isolation_boundary 后重跑 selftest。",
            }
        )
    else:
        tmp_dir = rsi_home / f".selftest-ledger-{os.getpid()}-{time.time_ns()}"
        try:
            tmp_dir.mkdir(parents=True, exist_ok=True)
            buf_out, buf_err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                rc_add = cmd_add(
                    argparse.Namespace(
                        bump=None,
                        category="协作与输出",
                        signal="ritual",
                        scenario="自检验证：日常复盘闭环在独立空间完成暂存与升级。",
                        action="验证后自动清理临时目录，保持真实账本零污染。",
                        target="inbox",
                        private_ref=["selftest-private-note"],
                    ),
                    engine_root,
                    tmp_dir,
                )
                staged = read_jsonl(tmp_dir / "learning" / "staged.jsonl")
                obs_id = staged[0]["id"] if staged else ""
                rc_bump = cmd_add(
                    argparse.Namespace(
                        bump=obs_id,
                        category=None,
                        signal=None,
                        scenario=None,
                        action=None,
                        target=None,
                        private_ref=[],
                    ),
                    engine_root,
                    tmp_dir,
                )
                staged_after_bump = read_jsonl(tmp_dir / "learning" / "staged.jsonl")

                # Leak block check using dynamically assembled synthetic string
                synth_ticket = "ACME" + "-" + "404"
                rc_add_leak = cmd_add(
                    argparse.Namespace(
                        bump=None,
                        category="排障与验证",
                        signal="blindspot",
                        scenario=f"处理 {synth_ticket} 时模拟触发敏感词拦截。",
                        action="确认 promote 会拒绝含疑似工单号的条目。",
                        target="inbox",
                        private_ref=[],
                    ),
                    engine_root,
                    tmp_dir,
                )
                staged_all = read_jsonl(tmp_dir / "learning" / "staged.jsonl")
                leak_id = staged_all[-1]["id"] if len(staged_all) >= 2 else ""
                rc_leak_blocked = cmd_promote(
                    argparse.Namespace(
                        obs_id=leak_id, status="confirmed", promoted_to=None
                    ),
                    engine_root,
                    tmp_dir,
                )
                rc_promote = cmd_promote(
                    argparse.Namespace(
                        obs_id=obs_id, status="confirmed", promoted_to=None
                    ),
                    engine_root,
                    tmp_dir,
                )
            confirmed = read_jsonl(tmp_dir / "learning" / "observations.jsonl")
            inbox_path = tmp_dir / "learning" / "inbox.md"
            inbox_ok = inbox_path.exists() and "自检验证：日常复盘闭环" in read_text(inbox_path)
            roundtrip_ok = (
                rc_add == 0
                and rc_bump == 0
                and rc_add_leak == 0
                and rc_leak_blocked != 0
                and rc_promote == 0
                and len(staged_after_bump) == 1
                and staged_after_bump[0]["hit_count"] == 2
                and staged_after_bump[0]["status"] == "recurring"
                and len(confirmed) == 1
                and "private_refs" not in confirmed[0]
                and inbox_ok
            )
            checks.append(
                {
                    "name": "ledger_roundtrip",
                    "ok": roundtrip_ok,
                    "detail": (
                        "临时沙盒验证通过：add -> bump -> 敏感词拦截 -> promote -> inbox.md 渲染全链路正常。"
                        if roundtrip_ok
                        else "经验账本闭环测试未达到预期状态。"
                    ),
                    "remediation": None
                    if roundtrip_ok
                    else "请检查 scripts/rsi.py 与 ~/.agent-rsi 读写权限后重跑 selftest。",
                }
            )
        except Exception as exc:  # noqa: BLE001
            checks.append(
                {
                    "name": "ledger_roundtrip",
                    "ok": False,
                    "detail": f"记账闭环测试异常: {exc}",
                    "remediation": "请检查 Python 3.10+ 运行环境及 ~/.agent-rsi 目录权限。",
                }
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    # 4. openui_sandbox
    if not iso_ok:
        checks.append(
            {
                "name": "openui_sandbox",
                "ok": False,
                "detail": "因 isolation_boundary 未通过，已跳过交互沙盘编译测试。",
                "remediation": "先修复 isolation_boundary 后重跑 selftest。",
            }
        )
    else:
        tmp_ui = rsi_home / f".selftest-ui-{os.getpid()}-{time.time_ns()}"
        try:
            tmp_ui.mkdir(parents=True, exist_ok=True)
            tpl_path = engine_root / "templates" / "openui" / "architecture-tradeoff.oui"
            source = read_text(tpl_path)
            syntax_issues = validate_oui_source(source)
            out_html = tmp_ui / "test.html"
            if syntax_issues:
                checks.append(
                    {
                        "name": "openui_sandbox",
                        "ok": False,
                        "detail": f"模板语法校验失败: {'; '.join(syntax_issues)}",
                        "remediation": "请更新引擎仓库获取完整的 templates/openui/*.oui 模板。",
                    }
                )
            else:
                html_text = build_sandbox_html(source, "Selftest Sandbox", orca_mode=False)
                write_text(out_html, html_text)
                rendered = read_text(out_html)
                ui_ok = (
                    "<!doctype html>" in rendered.lower()
                    and "拍板回执栏" in rendered
                    and "openui-bundle.min.js" in rendered
                )
                checks.append(
                    {
                        "name": "openui_sandbox",
                        "ok": ui_ok,
                        "detail": (
                            "离线交互拍板沙盘编译通过（HTML、拍板回执栏与 OpenUI 运行时完整）。"
                            if ui_ok
                            else "编译产物缺少必需的交互沙盘结构。"
                        ),
                        "remediation": None
                        if ui_ok
                        else "请检查 templates/openui/architecture-tradeoff.oui 与 render-ui 实现。",
                    }
                )
        except Exception as exc:  # noqa: BLE001
            checks.append(
                {
                    "name": "openui_sandbox",
                    "ok": False,
                    "detail": f"沙盘编译异常: {exc}",
                    "remediation": "请检查引擎 templates/openui 目录完整性与写入权限。",
                }
            )
        finally:
            shutil.rmtree(tmp_ui, ignore_errors=True)

    # 5. agent_mounts
    diag = diagnose_agents(engine_root, home_dir, rsi_home)
    all_splits: list[str] = []
    for ag_name, info in diag.items():
        splits = info.get("splitBrain") or (
            info["skills"].get("splitBrain")
            if isinstance(info.get("skills"), dict)
            else []
        )
        for sp in splits or []:
            all_splits.append(f"{ag_name}:{sp.get('skill', '?')}->{sp.get('pointsTo', '?')}")

    configured_agents = _read_configured_agents(rsi_home)

    installed_agents = [
        ag for ag, info in diag.items() if info.get("state") == "installed"
    ]
    missing_configured = [
        ag
        for ag in configured_agents
        if ag in diag and diag[ag].get("state") != "installed"
    ]
    if all_splits:
        checks.append(
            {
                "name": "agent_mounts",
                "ok": False,
                "detail": f"检测到旧路径分叉链接: {', '.join(all_splits)}",
                "remediation": "请运行 `python scripts/rsi.py sync --agents auto` 自动修复旧软链指向。",
            }
        )
    elif not installed_agents or missing_configured:
        detail = (
            f"已配置客户端尚未完成挂载: {', '.join(missing_configured)}"
            if missing_configured
            else "未检测到任何已完成挂载的客户端。"
        )
        checks.append(
            {
                "name": "agent_mounts",
                "ok": False,
                "detail": detail,
                "remediation": "请运行 `python scripts/rsi.py bootstrap` 完成技能挂载与规则围栏同步。",
            }
        )
    else:
        checks.append(
            {
                "name": "agent_mounts",
                "ok": True,
                "detail": f"客户端挂载健康（已就绪: {', '.join(installed_agents)}，0 个冲突/分叉链接）。",
                "remediation": None,
            }
        )

    # 6. privacy_guard
    synth_samples = "\n".join(
        [
            "ACME" + "-" + "901",
            "C:" + "\\Users\\" + "demo\\repo",
            "/Users/" + "demo/repo",
            "192." + "168." + "1.20",
            "sk-" + "selftest1234567890abcd",
        ]
    )
    caught_kinds = {f["kind"] for f in scan_text_for_leaks(synth_samples, "selftest")}
    required_kinds = {"ticket_key", "local_path", "private_ip", "secret-sk"}
    missing_kinds = sorted(required_kinds - caught_kinds)

    doc_report = run_doctor(engine_root)
    engine_leaks = [e for e in doc_report["errors"] if e.get("kind") in LEAK_KINDS]

    if missing_kinds or engine_leaks:
        parts_err: list[str] = []
        if missing_kinds:
            parts_err.append(f"隐私拦截器漏检类型: {', '.join(missing_kinds)}")
        if engine_leaks:
            parts_err.append(f"引擎目录检出 {len(engine_leaks)} 条疑似泄密项")
        checks.append(
            {
                "name": "privacy_guard",
                "ok": False,
                "detail": "；".join(parts_err),
                "remediation": "请运行 `python scripts/rsi.py doctor` 查看详情并清理引擎目录中的敏感内容。",
            }
        )
    else:
        checks.append(
            {
                "name": "privacy_guard",
                "ok": True,
                "detail": f"隐私体检防线有效（合成敏感样本全拦截，引擎仓 {doc_report['scannedFiles']} 个文件 0 泄密）。",
                "remediation": None,
            }
        )

    passed = sum(1 for c in checks if c["ok"])
    total = len(checks)
    return {
        "ok": passed == total,
        "passed": passed,
        "total": total,
        "engineRoot": str(engine_root.resolve()),
        "rsiHome": str(rsi_home.resolve()),
        "checks": checks,
    }


def cmd_selftest(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    home_dir = resolve_home_dir(args)
    report = run_selftest(engine_root, home_dir, rsi_home)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    print(f"=== AgentRSI Selftest ({report['passed']}/{report['total']}) ===")
    print(f"Engine Repo (RO) : {report['engineRoot']}")
    print(f"Personal RSI (RW): {report['rsiHome']}")
    for chk in report["checks"]:
        tag = "PASS" if chk["ok"] else "FAIL"
        print(f"  [{tag}] {chk['name']}: {chk['detail']}")
        if not chk["ok"] and chk.get("remediation"):
            print(f"         -> 修复建议: {chk['remediation']}")
    if report["ok"]:
        print(f"SELFTEST PASS ({report['passed']}/{report['total']})")
        return 0
    print(f"SELFTEST FAIL ({report['passed']}/{report['total']})")
    return 1


# ---------------------------------------------------------------------------
# Subcommand: update (Atomic Git FF + Re-exec + Sync + Prune + Selftest)
# ---------------------------------------------------------------------------


def _parse_wininet_proxy_server(raw_server: str) -> str | None:
    text = (raw_server or "").strip()
    if not text:
        return None

    def _normalize_url(val: str, default_scheme: str = "http") -> str | None:
        cleaned = val.strip().rstrip("/")
        if not cleaned or any(ch.isspace() for ch in cleaned):
            return None
        if "://" in cleaned:
            return cleaned
        return f"{default_scheme}://{cleaned}"

    if "=" in text:
        proto_map: dict[str, str] = {}
        for part in re.split(r"[;\r\n]+", text):
            item = part.strip()
            if "=" not in item:
                continue
            k, v = item.split("=", 1)
            key = k.strip().lower()
            val = v.strip()
            if key and val:
                proto_map[key] = val
        for proto, scheme in (
            ("https", "http"),
            ("http", "http"),
            ("socks5", "socks5"),
            ("socks", "socks5"),
        ):
            if proto in proto_map:
                parsed = _normalize_url(proto_map[proto], scheme)
                if parsed:
                    return parsed
        return None

    return _normalize_url(text, "http")


def _read_wininet_proxy_settings() -> tuple[int, str] | None:
    if os.name != "nt":
        return None
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
            return int(enabled), str(server or "")
    except (ImportError, OSError, ValueError, TypeError):
        return None


def _detect_windows_system_proxy() -> str | None:
    settings = _read_wininet_proxy_settings()
    if not settings:
        return None
    enabled, raw_server = settings
    if enabled != 1:
        return None
    return _parse_wininet_proxy_server(raw_server)


def _has_explicit_proxy_env() -> bool:
    for env_key in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    ):
        if os.environ.get(env_key, "").strip():
            return True
    return False


def _run_git(engine_root: Path, git_args: list[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(engine_root), *git_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except OSError as exc:
        return 127, "", str(exc)


def _context_mode_upgrade_offer(
    engine: Path, home: Path, rsi_home: Path, spec: str
) -> dict[str, Any] | None:
    # Read before ensure_rsi_home updates the version, including after a 2.1 re-exec.
    try:
        cfg = json.loads(read_text(rsi_home / "config.json"))
        version = tuple(int(v) for v in cfg["version"].split(".")[:2])
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None
    if len(version) != 2 or version >= (2, 2):
        return None
    configured = context_mode_status(home)["configured"]
    targets = [a for a in _cm_targets(spec, home) if a not in configured]
    if not targets:
        return None
    argv = ["python" if os.name == "nt" else sys.executable, str(engine / "scripts/rsi.py"), "integration", "install",
            "context-mode", "--agents", ",".join(targets)]
    notice = "可选安装 Context Mode。会按需全局安装官方 CLI、信任客户端 Hooks，并在本机记录会话。未选择则不安装。"
    if home != Path.home().resolve():
        notice += "当前为 --home 预览，请仅在目标用户环境执行安装命令。"
    return {
        "agents": targets,
        "command": subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv),
        "notice": notice,
    }


def cmd_update(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2

    home_dir = resolve_home_dir(args)
    sync_agents, resolved_agents, note_or_err = _parse_agent_targets(
        args.agents, home_dir, allow_auto=True, rsi_home=rsi_home
    )
    if not sync_agents:
        print(f"Error: {note_or_err}", file=sys.stderr)
        return 2

    git_info: dict[str, Any] = {
        "isGitRepo": False,
        "skipped": False,
        "pulled": False,
        "dirty": False,
        "beforeHead": None,
        "afterHead": None,
        "changed": False,
        "reexeced": False,
        "note": None,
        "warnings": [],
        "output": "",
    }

    def _emit_error(message: str) -> int:
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "dryRun": bool(args.dry_run),
                        "engineRoot": str(engine_root.resolve()),
                        "rsiHome": str(rsi_home.resolve()),
                        "home": str(home_dir),
                        "agents": resolved_agents,
                        "error": message,
                        "git": git_info,
                        "initActions": [],
                        "sync": None,
                        "selftest": None,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(f"Error: {message}", file=sys.stderr)
        return 1

    if args.skip_pull:
        git_info["isGitRepo"] = (engine_root / ".git").exists()
        git_info["skipped"] = True
        git_info["note"] = "skip git pull: --skip-pull specified"
    elif (engine_root / ".git").exists():
        git_info["isGitRepo"] = True
        rc_st, out_st, err_st = _run_git(engine_root, ["status", "--porcelain"])
        if rc_st != 0:
            return _emit_error(
                f"git status failed in {engine_root}: {(err_st or out_st).strip()}"
            )
        if out_st.strip():
            git_info["dirty"] = True
            if args.dry_run:
                git_info["skipped"] = True
                git_info["warnings"].append(
                    f"只读引擎目录 ({engine_root}) 存在未提交的本地修改，非 dry-run 执行 update（不带 --skip-pull）时将拒绝拉取。"
                )
                git_info["note"] = (
                    f"[dry-run] dirty engine worktree detected in {engine_root}; would refuse pull"
                )
            else:
                git_info["note"] = "refused git pull: engine worktree is dirty"
                return _emit_error(
                    f"只读引擎目录 ({engine_root}) 存在未提交的本地修改，已拒绝执行 git pull --ff-only。"
                    f"请先运行 `git -C \"{engine_root}\" status` 检查，或传入 `--skip-pull` 跳过拉取仅同步当前引擎。"
                )
        else:
            rc_rem, out_rem, err_rem = _run_git(engine_root, ["remote"])
            if rc_rem != 0:
                return _emit_error(
                    f"git remote failed in {engine_root}: {(err_rem or out_rem).strip()}"
                )
            remotes = [line.strip() for line in out_rem.splitlines() if line.strip()]
            if remotes:
                rc_h1, out_h1, _ = _run_git(
                    engine_root, ["rev-parse", "--short", "HEAD"]
                )
                before_head = (
                    out_h1.strip() if rc_h1 == 0 and out_h1.strip() else None
                )
                git_info["beforeHead"] = before_head
                rsi_script_path = engine_root / "scripts" / "rsi.py"
                rsi_script_before = (
                    rsi_script_path.read_bytes() if rsi_script_path.exists() else None
                )
                if args.dry_run:
                    git_info["note"] = f"[dry-run] git -C {engine_root} pull --ff-only"
                else:
                    used_proxy: str | None = None
                    rc_pull, out_pull, err_pull = _run_git(
                        engine_root, ["pull", "--ff-only"]
                    )
                    if rc_pull != 0 and not _has_explicit_proxy_env():
                        sys_proxy = _detect_windows_system_proxy()
                        if sys_proxy:
                            rc_retry, out_retry, err_retry = _run_git(
                                engine_root,
                                [
                                    "-c",
                                    f"http.proxy={sys_proxy}",
                                    "-c",
                                    f"https.proxy={sys_proxy}",
                                    "pull",
                                    "--ff-only",
                                ],
                            )
                            if rc_retry == 0:
                                rc_pull, out_pull, err_pull = rc_retry, out_retry, err_retry
                                used_proxy = sys_proxy
                            else:
                                out_pull = "\n".join(
                                    p.strip() for p in (out_pull, out_retry) if p.strip()
                                )
                                err_pull = "\n".join(
                                    p.strip() for p in (err_pull, err_retry) if p.strip()
                                )
                    pull_output = "\n".join(
                        part.strip() for part in (out_pull, err_pull) if part.strip()
                    )
                    git_info["output"] = pull_output
                    if rc_pull != 0:
                        return _emit_error(
                            f"git pull --ff-only failed in {engine_root}: "
                            f"{pull_output or f'exit {rc_pull}'}"
                        )
                    rc_h2, out_h2, _ = _run_git(
                        engine_root, ["rev-parse", "--short", "HEAD"]
                    )
                    after_head = (
                        out_h2.strip() if rc_h2 == 0 and out_h2.strip() else None
                    )
                    git_info["pulled"] = True
                    git_info["afterHead"] = after_head
                    git_info["changed"] = bool(
                        before_head and after_head and before_head != after_head
                    )
                    proxy_suffix = (
                        f" (via Windows system proxy {used_proxy})"
                        if used_proxy
                        else ""
                    )
                    if used_proxy:
                        git_info["proxyFallback"] = used_proxy
                    if git_info["changed"]:
                        git_info["note"] = (
                            f"fast-forwarded engine: {before_head} -> {after_head}{proxy_suffix}"
                        )
                    else:
                        git_info["note"] = (
                            f"engine already up to date ({after_head or before_head or 'HEAD'}){proxy_suffix}"
                        )

                    rsi_script_after = (
                        rsi_script_path.read_bytes()
                        if rsi_script_path.exists()
                        else None
                    )
                    if (
                        rsi_script_after is not None
                        and rsi_script_after != rsi_script_before
                    ):
                        reexec_cmd = [
                            sys.executable,
                            str(rsi_script_path),
                            "--root",
                            str(engine_root),
                            "--rsi-home",
                            str(rsi_home),
                            "update",
                            "--skip-pull",
                            "--agents",
                            args.agents,
                        ]
                        if args.home:
                            reexec_cmd.extend(["--home", args.home])
                        if args.json:
                            reexec_cmd.append("--json")
                        proc = subprocess.run(
                            reexec_cmd,
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            errors="replace",
                            check=False,
                        )
                        if args.json and proc.stdout.strip():
                            try:
                                child_payload = json.loads(proc.stdout)
                                if isinstance(child_payload, dict):
                                    child_payload["git"] = {
                                        **git_info,
                                        "reexeced": True,
                                    }
                                    print(
                                        json.dumps(
                                            child_payload, ensure_ascii=False, indent=2
                                        )
                                    )
                                    if proc.stderr:
                                        sys.stderr.write(proc.stderr)
                                    return proc.returncode
                            except ValueError:
                                pass
                        if not args.json:
                            print(
                                f"[update] {git_info['note']}; reloading updated scripts/rsi.py"
                            )
                        if proc.stdout:
                            sys.stdout.write(proc.stdout)
                        if proc.stderr:
                            sys.stderr.write(proc.stderr)
                        return proc.returncode
            else:
                git_info["skipped"] = True
                git_info["note"] = "skip git pull: no git remote configured"
    else:
        git_info["isGitRepo"] = False
        git_info["skipped"] = True
        git_info["note"] = "skip git pull: engine directory is not a git checkout"

    offer = _context_mode_upgrade_offer(engine_root, home_dir, rsi_home, args.agents)
    init_actions = ensure_rsi_home(
        engine_root,
        rsi_home,
        agents=resolved_agents,
        dry_run=args.dry_run,
        home_dir=home_dir,
        defer_version=bool(offer),
    )
    sync_res = run_sync(
        engine_root, home_dir, sync_agents, dry_run=args.dry_run, rsi_home=rsi_home
    )
    if not args.dry_run:
        refresh_personal_catalog(engine_root, home_dir, rsi_home)
    selftest_report = (
        None if args.dry_run else run_selftest(engine_root, home_dir, rsi_home)
    )
    ok = True if args.dry_run else bool(selftest_report["ok"])
    if offer and ok and not args.dry_run:
        # A failed sync or selftest must not consume the first-upgrade offer.
        config_path = rsi_home / "config.json"
        config = json.loads(read_text(config_path))
        config["version"] = VERSION
        write_text(config_path, json.dumps(config, ensure_ascii=False, indent=2) + "\n")

    report: dict[str, Any] = {
        "ok": ok,
        "version": VERSION,
        "contextModeOffer": offer if ok else None,
        "dryRun": bool(args.dry_run),
        "engineRoot": str(engine_root.resolve()),
        "rsiHome": str(rsi_home.resolve()),
        "home": str(home_dir),
        "agents": resolved_agents,
        "note": note_or_err,
        "git": git_info,
        "initActions": init_actions,
        "sync": sync_res,
        "selftest": selftest_report,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    print(f"=== AgentRSI Update {'(DRY-RUN) ' if args.dry_run else ''}===")
    print(f"Engine Version   : v{VERSION}")
    print(f"Engine Repo (RO) : {report['engineRoot']}")
    print(f"Personal RSI (RW): {report['rsiHome']}")
    print(f"Target Agents    : {', '.join(resolved_agents)}")
    if note_or_err:
        print(f"  [NOTE] {note_or_err}")
    print("\n1. Engine Repository Update:")
    if git_info.get("note"):
        print(f"  * {git_info['note']}")
    for warn in git_info["warnings"]:
        print(f"  [WARN] {warn}")
    print("\n2. Personal Space & Multi-Agent Sync:")
    for act in init_actions:
        print(f"  * {act}")
    for act in sync_res["actions"]:
        print(f"  * {act}")
    for warn in sync_res["warnings"]:
        print(f"  [WARN] {warn}")
    if selftest_report is not None:
        print(
            f"\n3. End-to-End Selftest ({selftest_report['passed']}/{selftest_report['total']}):"
        )
        for chk in selftest_report["checks"]:
            tag = "PASS" if chk["ok"] else "FAIL"
            print(f"  [{tag}] {chk['name']}: {chk['detail']}")
            if not chk["ok"] and chk.get("remediation"):
                print(f"         -> 修复建议: {chk['remediation']}")
        if ok:
            print(
                f"UPDATE PASS ({selftest_report['passed']}/{selftest_report['total']})"
            )
        else:
            print(
                f"UPDATE FAIL ({selftest_report['passed']}/{selftest_report['total']})"
            )
    if ok and offer:
        print(f"\n{offer['notice']}\n{offer['command']}")
        # Older launchers capture the child's output. Never wait for an invisible prompt.
        if (not args.dry_run and home_dir == Path.home().resolve()
                and sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
            try:
                answer = input("现在安装到 " + ", ".join(offer["agents"]) + "？[y/N] ")
            except (EOFError, KeyboardInterrupt):
                return 0
            if answer.strip().lower() in {"y", "yes", "是", "安装"}:
                code = run_context_mode("install", home_dir, offer["agents"])
                refresh_personal_catalog(engine_root, home_dir, rsi_home)
                if code:
                    print("核心升级成功，Context Mode 未完成，可用上面的命令重试。", file=sys.stderr)
                return code
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# Subcommand: render-ui (.oui -> standalone interactive HTML + Receipt Bar)
# ---------------------------------------------------------------------------


def validate_oui_source(source: str) -> list[str]:
    """Validate basic OpenUI Lang 1.0 statement syntax, quotes & brackets."""
    issues: list[str] = []
    stack: list[tuple[str, int]] = []
    pairs = {")": "(", "]": "[", "}": "{"}
    openers = set(pairs.values())
    in_quote: str | None = None
    escaped = False
    has_root = False
    has_stmt = False
    stmt_re = re.compile(r"^\s*([A-Za-z_$][A-Za-z0-9_]*)\s*=")

    for lineno, raw_line in enumerate(source.splitlines(), start=1):
        # Track statements outside quotes when bracket depth is 0
        if not in_quote and not stack:
            m = stmt_re.match(raw_line)
            if m:
                has_stmt = True
                if m.group(1) == "root":
                    has_root = True
        i = 0
        n = len(raw_line)
        while i < n:
            ch = raw_line[i]
            if in_quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == in_quote:
                    in_quote = None
                i += 1
                continue
            if ch == "#" or (ch == "/" and i + 1 < n and raw_line[i + 1] == "/"):
                break
            if ch in ('"', "'"):
                in_quote = ch
                i += 1
                continue
            if ch in openers:
                stack.append((ch, lineno))
            elif ch in pairs:
                if not stack or stack[-1][0] != pairs[ch]:
                    issues.append(f"Line {lineno}: unexpected closing '{ch}'")
                else:
                    stack.pop()
            i += 1
        if in_quote:
            issues.append(f"Line {lineno}: unclosed string literal ({in_quote})")
            in_quote = None
            escaped = False

    for opener, lineno in stack:
        issues.append(f"Line {lineno}: unclosed '{opener}'")
    if not has_stmt:
        issues.append("No OpenUI statements (`name = expression`) found.")
    elif not has_root:
        issues.append("Missing entry statement `root = ...`.")
    return issues


def build_sandbox_html(oui_source: str, title: str, orca_mode: bool = False) -> str:
    safe_title = html_lib.escape(title)
    safe_title_js = (
        json.dumps(title, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )
    safe_oui = re.sub(r"</script", "<\\/script", oui_source, flags=re.IGNORECASE)
    if orca_mode:
        body_css = (
            "margin: 0; padding: 0; background: transparent; color: var(--fg);\n"
            "  font: 14px/1.6 var(--sans); -webkit-font-smoothing: antialiased;"
        )
        shell_css = "max-width: none; margin: 0;"
        receipt_bar_css = (
            "position: static; margin-top: 12px; border: 1px solid var(--line);\n"
            "  border-radius: var(--rad); background: var(--surface); padding: 12px 16px;"
        )
        receipt_inner_css = (
            "max-width: none; margin: 0; display: flex; align-items: center; gap: 10px; flex-wrap: wrap;"
        )
        toast_bottom = "16px"
    else:
        body_css = (
            "margin: 0; padding: 18px 18px 116px; background: var(--bg); color: var(--fg);\n"
            "  font: 14px/1.6 var(--sans); -webkit-font-smoothing: antialiased;"
        )
        shell_css = "max-width: 980px; margin: 0 auto;"
        receipt_bar_css = (
            "position: fixed; left: 0; right: 0; bottom: 0; z-index: 30;\n"
            "  border-top: 1px solid var(--line); background: color-mix(in srgb, var(--surface) 94%, transparent);\n"
            "  backdrop-filter: blur(10px); padding: 12px 18px;"
        )
        receipt_inner_css = (
            "max-width: 980px; margin: 0 auto; display: flex; align-items: center; gap: 10px; flex-wrap: wrap;"
        )
        toast_bottom = "84px"

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{safe_title} · AgentRSI OpenUI Sandbox</title>
<style>
:root {{
  --bg: var(--background, #ffffff);
  --fg: var(--foreground, #111114);
  --surface: var(--card, #f6f6f7);
  --muted-bg: var(--muted, #f1f2f5);
  --muted-fg: var(--muted-foreground, #5a6070);
  --line: var(--border, rgba(17, 17, 20, 0.12));
  --accent: var(--primary, #0052cc);
  --accent-fg: var(--primary-foreground, #ffffff);
  --indigo: #4f46e5;
  --rad: var(--radius, 10px);
  --mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: var(--background, #08090d);
    --fg: var(--foreground, #f1f3f8);
    --surface: var(--card, #10121a);
    --muted-bg: var(--muted, #161926);
    --muted-fg: var(--muted-foreground, #9aa2b6);
    --line: var(--border, rgba(255, 255, 255, 0.14));
    --accent: var(--primary, #4c9aff);
    --accent-fg: var(--primary-foreground, #08090d);
    --indigo: #818cf8;
  }}
}}
* {{ box-sizing: border-box; }}
body {{
  {body_css}
}}
.shell {{ {shell_css} }}
.topbar {{
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 14px; margin-bottom: 14px; border: 1px solid var(--line);
  border-radius: var(--rad); background: var(--surface);
}}
.brand {{ font: 600 12px/1 var(--mono); letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted-fg); }}
.topbar-right {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
.pill {{
  font: 500 11px/1 var(--mono); padding: 5px 9px; border-radius: 999px;
  border: 1px solid var(--line); background: var(--bg); color: var(--muted-fg);
}}
.pill.live {{ border-color: color-mix(in srgb, var(--accent) 45%, transparent); color: var(--accent); }}
.btn {{
  cursor: pointer; border: 1px solid var(--line); background: var(--bg); color: var(--fg);
  padding: 6px 12px; border-radius: 8px; font: 500 12.5px/1.2 var(--sans);
  transition: border-color 0.15s, background-color 0.15s;
}}
.btn:hover {{ border-color: var(--accent); }}
.btn.primary {{ background: var(--accent); color: var(--accent-fg); border-color: var(--accent); font-weight: 600; }}
.btn.primary:hover {{ filter: brightness(1.06); }}
.source-box {{
  display: none; margin: 0 0 14px; padding: 14px; border-radius: var(--rad);
  border: 1px solid var(--line); background: var(--muted-bg); overflow: auto;
  font: 12px/1.55 var(--mono); white-space: pre;
}}
.source-box.open {{ display: block; }}
.oui-card {{
  border: 1px solid var(--line); border-radius: var(--rad); background: var(--surface);
  padding: 18px; display: flex; flex-direction: column; gap: 14px;
}}
.oui-card .oui-card {{ background: var(--bg); padding: 14px; }}
.oui-header h1 {{ margin: 0; font-size: 19px; letter-spacing: -0.02em; }}
.oui-header p {{ margin: 4px 0 0; color: var(--muted-fg); font-size: 13px; }}
.oui-callout {{
  padding: 12px 14px; border-radius: 8px; border: 1px solid var(--line);
  border-left: 3px solid var(--accent); background: var(--bg);
}}
.oui-callout.warning {{ border-left-color: #d97706; }}
.oui-callout.success {{ border-left-color: #16a34a; }}
.oui-callout strong {{ display: block; font-size: 13px; margin-bottom: 3px; }}
.oui-tabs-bar {{
  display: flex; gap: 6px; border-bottom: 1px solid var(--line); padding-bottom: 8px; flex-wrap: wrap;
}}
.oui-tab-btn {{
  cursor: pointer; border: 1px solid transparent; background: transparent; color: var(--muted-fg);
  padding: 6px 12px; border-radius: 7px; font: 500 13px/1.2 var(--sans);
}}
.oui-tab-btn.active {{
  background: var(--bg); color: var(--fg); border-color: var(--line); font-weight: 600;
}}
.oui-table-wrap {{ overflow-x: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); }}
table.oui-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
table.oui-table th, table.oui-table td {{
  text-align: left; padding: 9px 11px; border-bottom: 1px solid var(--line); vertical-align: top;
}}
table.oui-table th {{ font: 600 11.5px/1.3 var(--mono); color: var(--muted-fg); background: var(--muted-bg); }}
table.oui-table tr:last-child td {{ border-bottom: none; }}
.oui-steps {{ display: grid; gap: 8px; }}
.oui-step {{
  padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg);
}}
.oui-step strong {{ display: block; font-size: 13px; }}
.oui-step span {{ color: var(--muted-fg); font-size: 12.5px; }}
.oui-form {{
  border: 1px solid var(--line); border-radius: var(--rad); background: var(--bg);
  padding: 14px; display: flex; flex-direction: column; gap: 12px;
}}
.oui-field {{ display: flex; flex-direction: column; gap: 5px; }}
.oui-field label {{ font: 600 12px/1.2 var(--mono); color: var(--muted-fg); }}
.oui-field-hint {{ font-size: 12px; color: var(--muted-fg); }}
.oui-field select, .oui-field input {{
  width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--line);
  background: var(--surface); color: var(--fg); font: 13.5px/1.4 var(--sans);
}}
.oui-buttons {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
.oui-buttons.column {{ flex-direction: column; align-items: stretch; }}
.oui-text {{ margin: 0; font-size: 13.5px; }}
.oui-tags {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.oui-tag {{ font: 500 11.5px/1 var(--mono); padding: 4px 8px; border-radius: 6px; background: var(--muted-bg); border: 1px solid var(--line); }}
.receipt-bar {{
  {receipt_bar_css}
}}
.receipt-inner {{
  {receipt_inner_css}
}}
.receipt-label {{ font: 600 11px/1 var(--mono); text-transform: uppercase; letter-spacing: 0.1em; color: var(--accent); }}
.receipt-code {{
  flex: 1 1 360px; min-width: 220px; padding: 8px 11px; border-radius: 8px;
  border: 1px solid var(--line); background: var(--bg); color: var(--fg);
  font: 12px/1.4 var(--mono); overflow-x: auto; white-space: nowrap;
}}
.receipt-note {{
  flex: 0 1 200px; padding: 7px 10px; border-radius: 8px; border: 1px solid var(--line);
  background: var(--bg); color: var(--fg); font: 12.5px/1.3 var(--sans);
}}
.toast {{
  position: fixed; left: 50%; bottom: {toast_bottom}; transform: translateX(-50%) translateY(10px);
  opacity: 0; pointer-events: none; transition: opacity 0.18s, transform 0.18s;
  padding: 8px 14px; border-radius: 999px; background: var(--fg); color: var(--bg);
  font: 500 12px/1.2 var(--sans); z-index: 40;
}}
.toast.show {{ opacity: 1; transform: translateX(-50%) translateY(0); }}
</style>
</head>
<body>
<div class="shell">
  <div class="topbar">
    <span class="brand">AgentRSI · Controlled OpenUI Sandbox</span>
    <div class="topbar-right">
      <span id="engine-badge" class="pill live">Built-in AST Engine</span>
      <button id="toggle-src" class="btn" type="button">查看 .oui 源码</button>
    </div>
  </div>
  <pre id="source-box" class="source-box"></pre>
  <div id="app"></div>
</div>
<div class="receipt-bar">
  <div class="receipt-inner">
    <span class="receipt-label">拍板回执栏</span>
    <code id="receipt-preview" class="receipt-code"></code>
    <input id="receipt-extra" class="receipt-note" type="text" placeholder="补充一句备注..." />
    <button id="copy-receipt" class="btn primary" type="button">复制回执口令</button>
  </div>
</div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>

<script id="oui-source" type="text/plain">{safe_oui}</script>
<script>
(() => {{
  const TITLE = {safe_title_js};
  const SOURCE = document.getElementById("oui-source").textContent.trim();
  const appEl = document.getElementById("app");
  const badgeEl = document.getElementById("engine-badge");
  const srcBox = document.getElementById("source-box");
  const receiptEl = document.getElementById("receipt-preview");
  const extraEl = document.getElementById("receipt-extra");
  const toastEl = document.getElementById("toast");
  srcBox.textContent = SOURCE;

  let toastTimer = null;
  function showToast(msg) {{
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
  }}

  document.getElementById("toggle-src").addEventListener("click", () => {{
    srcBox.classList.toggle("open");
  }});

  // Shared reactive state & label lookup for Decision Receipt Bar
  const state = {{}};
  const optionLabels = {{}};
  const activeTabs = {{}};
  let lastAction = "";

  function updateReceipt() {{
    const parts = [];
    for (const [k, v] of Object.entries(state)) {{
      if (v === "" || v === null || v === undefined) continue;
      const lbl = (optionLabels[k] && optionLabels[k][String(v)]) || String(v);
      parts.push(`${{k}}=${{lbl}}`);
    }}
    for (const [tid, tlabel] of Object.entries(activeTabs)) {{
      if (tlabel) parts.push(`页签=${{tlabel}}`);
    }}
    if (lastAction) parts.push(`动作=${{lastAction}}`);
    const extra = extraEl.value.trim();
    if (extra) parts.push(`补充=${{extra}}`);
    receiptEl.textContent = `拍板回执：${{TITLE}}` + (parts.length ? ` | ${{parts.join("; ")}}` : "");
  }}
  extraEl.addEventListener("input", updateReceipt);

  document.getElementById("copy-receipt").addEventListener("click", async () => {{
    const txt = receiptEl.textContent;
    try {{
      await navigator.clipboard.writeText(txt);
    }} catch (_) {{
      const ta = document.createElement("textarea");
      ta.value = txt;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }}
    showToast("已复制拍板回执口令，可直接粘贴回对话");
  }});

  // -------- Built-in OpenUI Lang 1.0 Lexer & Parser --------
  function tokenize(src) {{
    const tokens = [];
    let i = 0, n = src.length;
    while (i < n) {{
      const c = src[i];
      if (/\\s/.test(c)) {{ i++; continue; }}
      if (c === "#" || (c === "/" && src[i + 1] === "/")) {{
        while (i < n && src[i] !== "\\n") i++;
        continue;
      }}
      if (c === '"' || c === "'") {{
        let q = c, out = ""; i++;
        while (i < n && src[i] !== q) {{
          if (src[i] === "\\\\" && i + 1 < n) {{
            const nx = src[i + 1];
            out += nx === "n" ? "\\n" : nx === "t" ? "\\t" : nx;
            i += 2;
          }} else {{ out += src[i++]; }}
        }}
        i++;
        tokens.push({{ type: "str", val: out }});
        continue;
      }}
      if (/[0-9]/.test(c) || (c === "-" && /[0-9]/.test(src[i + 1] || ""))) {{
        let start = i++;
        while (i < n && /[0-9.]/.test(src[i])) i++;
        tokens.push({{ type: "num", val: Number(src.slice(start, i)) }});
        continue;
      }}
      const two = src.slice(i, i + 2);
      if (["==", "!=", ">=", "<=", "&&", "||"].includes(two)) {{
        tokens.push({{ type: "op", val: two }}); i += 2; continue;
      }}
      if ("()[]{{}},.:=+-*/!><?".includes(c)) {{
        tokens.push({{ type: "punc", val: c }}); i++; continue;
      }}
      if (/[A-Za-z_$@]/.test(c)) {{
        let start = i++;
        while (i < n && /[A-Za-z0-9_$]/.test(src[i])) i++;
        tokens.push({{ type: "id", val: src.slice(start, i) }});
        continue;
      }}
      i++;
    }}
    return tokens;
  }}

  function parseProgram(src) {{
    const toks = tokenize(src);
    let pos = 0;
    const peek = (k = 0) => toks[pos + k];
    const eat = (v) => {{ const t = toks[pos++]; if (v && (!t || t.val !== v)) return t; return t; }};

    function parseExpr() {{ return parseTernary(); }}
    function parseTernary() {{
      let cond = parseBinary();
      if (peek() && peek().val === "?") {{
        eat("?"); const a = parseExpr(); eat(":"); const b = parseExpr();
        return {{ kind: "ternary", cond, a, b }};
      }}
      return cond;
    }}
    function parseBinary() {{
      let left = parseUnary();
      while (peek() && (peek().type === "op" || ["+", "-", "*", "/", ">", "<"].includes(peek().val))) {{
        const op = eat().val;
        const right = parseUnary();
        left = {{ kind: "bin", op, left, right }};
      }}
      return left;
    }}
    function parseUnary() {{
      if (peek() && peek().val === "!") {{ eat("!"); return {{ kind: "not", expr: parseUnary() }}; }}
      return parsePostfix();
    }}
    function parsePostfix() {{
      let node = parsePrimary();
      while (peek()) {{
        if (peek().val === ".") {{
          eat("."); const prop = eat()?.val || "";
          node = {{ kind: "member", obj: node, prop }};
        }} else if (peek().val === "[") {{
          eat("["); const idx = parseExpr(); eat("]");
          node = {{ kind: "index", obj: node, idx }};
        }} else break;
      }}
      return node;
    }}
    function parsePrimary() {{
      const t = peek();
      if (!t) return {{ kind: "lit", val: null }};
      if (t.type === "str" || t.type === "num") {{ eat(); return {{ kind: "lit", val: t.val }}; }}
      if (t.val === "(") {{ eat("("); const e = parseExpr(); eat(")"); return e; }}
      if (t.val === "[") {{
        eat("["); const items = [];
        while (peek() && peek().val !== "]") {{
          items.push(parseExpr());
          if (peek() && peek().val === ",") eat(",");
        }}
        eat("]");
        return {{ kind: "array", items }};
      }}
      if (t.val === "{{") {{
        eat("{{"); const entries = [];
        while (peek() && peek().val !== "}}") {{
          const key = eat()?.val || "";
          if (peek() && peek().val === ":") eat(":");
          const val = parseExpr();
          entries.push([key, val]);
          if (peek() && peek().val === ",") eat(",");
        }}
        eat("}}");
        return {{ kind: "obj", entries }};
      }}
      if (t.type === "id") {{
        eat();
        if (t.val === "true") return {{ kind: "lit", val: true }};
        if (t.val === "false") return {{ kind: "lit", val: false }};
        if (t.val === "null") return {{ kind: "lit", val: null }};
        if (peek() && peek().val === "(") {{
          eat("("); const args = [];
          while (peek() && peek().val !== ")") {{
            args.push(parseExpr());
            if (peek() && peek().val === ",") eat(",");
          }}
          eat(")");
          return {{ kind: "call", name: t.val, args }};
        }}
        return {{ kind: "ref", name: t.val }};
      }}
      eat();
      return {{ kind: "lit", val: null }};
    }}

    const stmts = {{}};
    while (pos < toks.length) {{
      const nameTok = peek();
      const eqTok = peek(1);
      if (nameTok && nameTok.type === "id" && eqTok && eqTok.val === "=") {{
        eat(); eat("=");
        stmts[nameTok.val] = parseExpr();
      }} else {{
        pos++;
      }}
    }}
    return stmts;
  }}

  const program = parseProgram(SOURCE);
  for (const [k, expr] of Object.entries(program)) {{
    if (k.startsWith("$") && !(k.slice(1) in state)) {{
      state[k.slice(1)] = evalNode(expr, {{}});
    }}
  }}

  function evalNode(node, scope) {{
    if (!node) return null;
    switch (node.kind) {{
      case "lit": return node.val;
      case "array": return node.items.map((x) => evalNode(x, scope)).filter((x) => x !== undefined);
      case "obj": {{
        const o = {{}};
        for (const [k, v] of node.entries) o[k] = evalNode(v, scope);
        return o;
      }}
      case "ref": {{
        if (node.name in scope) return scope[node.name];
        if (node.name.startsWith("$")) return state[node.name.slice(1)] ?? null;
        if (program[node.name]) return evalNode(program[node.name], scope);
        return null;
      }}
      case "not": return !evalNode(node.expr, scope);
      case "ternary": return evalNode(node.cond, scope) ? evalNode(node.a, scope) : evalNode(node.b, scope);
      case "member": {{
        const obj = evalNode(node.obj, scope);
        if (obj == null) return null;
        if (Array.isArray(obj) && node.prop !== "length") return obj.map((x) => (x ? x[node.prop] : null));
        return obj[node.prop];
      }}
      case "index": {{
        const obj = evalNode(node.obj, scope);
        const idx = evalNode(node.idx, scope);
        return obj != null ? obj[idx] : null;
      }}
      case "bin": {{
        const l = evalNode(node.left, scope), r = evalNode(node.right, scope);
        if (node.op === "+") return (typeof l === "string" || typeof r === "string") ? String(l ?? "") + String(r ?? "") : Number(l) + Number(r);
        if (node.op === "-") return Number(l) - Number(r);
        if (node.op === "*") return Number(l) * Number(r);
        if (node.op === "/") return Number(r) ? Number(l) / Number(r) : 0;
        if (node.op === "==") return l == r;
        if (node.op === "!=") return l != r;
        if (node.op === ">") return l > r;
        if (node.op === "<") return l < r;
        if (node.op === ">=") return l >= r;
        if (node.op === "<=") return l <= r;
        if (node.op === "&&") return l && r;
        if (node.op === "||") return l || r;
        return null;
      }}
      case "call": {{
        if (node.name.startsWith("@")) return evalBuiltin(node.name, node.args, scope);
        if (node.name === "Action") {{
          return {{ __action: true, steps: node.args[0]?.items || node.args }};
        }}
        return {{
          __comp: node.name,
          rawArgs: node.args,
          args: node.args.map((a) => evalNode(a, scope)),
        }};
      }}
      default: return null;
    }}
  }}

  function evalBuiltin(name, args, scope) {{
    if (["@Set", "@Reset", "@ToAssistant", "@OpenUrl"].includes(name)) {{
      return {{ __action: true, name, rawArgs: args }};
    }}
    const vals = args.map((a) => evalNode(a, scope));
    if (name === "@Count") return Array.isArray(vals[0]) ? vals[0].length : 0;
    if (name === "@Sum") return (vals[0] || []).reduce((a, b) => a + Number(b || 0), 0);
    if (name === "@Avg") {{ const l = vals[0] || []; return l.length ? l.reduce((a, b) => a + Number(b || 0), 0) / l.length : 0; }}
    if (name === "@Min") return Math.min(...(vals[0] || [0]));
    if (name === "@Max") return Math.max(...(vals[0] || [0]));
    if (name === "@First") return (vals[0] || [])[0] ?? null;
    if (name === "@Last") {{ const l = vals[0] || []; return l[l.length - 1] ?? null; }}
    if (name === "@Round") return Number(Number(vals[0] || 0).toFixed(vals[1] || 0));
    if (name === "@Abs") return Math.abs(Number(vals[0] || 0));
    if (name === "@Floor") return Math.floor(Number(vals[0] || 0));
    if (name === "@Ceil") return Math.ceil(Number(vals[0] || 0));
    if (name === "@Filter") {{
      const [list, field, op, target] = vals;
      if (!Array.isArray(list)) return [];
      return list.filter((item) => {{
        const v = item?.[field];
        if (op === "==") return v == target;
        if (op === "!=") return v != target;
        if (op === ">") return v > target;
        if (op === "<") return v < target;
        if (op === ">=") return v >= target;
        if (op === "<=") return v <= target;
        if (op === "contains") return String(v ?? "").includes(String(target ?? ""));
        return true;
      }});
    }}
    if (name === "@Sort") {{
      const [list, field, dir] = vals;
      if (!Array.isArray(list)) return [];
      return [...list].sort((a, b) => {{
        const av = a?.[field], bv = b?.[field];
        const cmp = av > bv ? 1 : av < bv ? -1 : 0;
        return dir === "desc" ? -cmp : cmp;
      }});
    }}
    if (name === "@Each") {{
      const list = evalNode(args[0], scope);
      const varName = evalNode(args[1], scope);
      const tpl = args[2];
      if (!Array.isArray(list) || !tpl) return [];
      return list.map((item) => evalNode(tpl, {{ ...scope, [varName]: item }}));
    }}
    return null;
  }}

  function runAction(act) {{
    if (!act || !act.__action) return;
    if (act.steps) {{
      act.steps.forEach((step) => runAction(evalNode(step, {{}})));
      return;
    }}
    if (act.name === "@Set") {{
      const ref = act.rawArgs[0];
      const val = evalNode(act.rawArgs[1], {{}});
      if (ref?.kind === "ref" && ref.name.startsWith("$")) {{
        state[ref.name.slice(1)] = val;
        renderFallback();
      }}
    }} else if (act.name === "@Reset") {{
      for (const ref of act.rawArgs) {{
        if (ref?.kind === "ref" && ref.name.startsWith("$")) state[ref.name.slice(1)] = "";
      }}
      renderFallback();
    }} else if (act.name === "@ToAssistant") {{
      const msg = evalNode(act.rawArgs[0], {{}});
      const ctx = act.rawArgs[1] ? evalNode(act.rawArgs[1], {{}}) : null;
      if (ctx && typeof ctx === "object") Object.assign(state, ctx);
      lastAction = String(msg || "确认提交");
      updateReceipt();
      showToast(`已更新拍板回执：${{lastAction}}`);
    }} else if (act.name === "@OpenUrl") {{
      const url = evalNode(act.rawArgs[0], {{}});
      if (typeof url === "string" && /^https?:\\/\\//.test(url)) window.open(url, "_blank", "noopener");
    }}
  }}

  function el(tag, cls, text) {{
    const d = document.createElement(tag);
    if (cls) d.className = cls;
    if (text != null) d.textContent = String(text);
    return d;
  }}

  let tabCounter = 0;
  function renderNode(val, opts = {{}}) {{
    if (val == null) return document.createTextNode("");
    if (Array.isArray(val)) {{
      const frag = document.createDocumentFragment();
      val.forEach((c) => frag.appendChild(renderNode(c, opts)));
      return frag;
    }}
    if (typeof val !== "object" || !val.__comp) {{
      return el("p", "oui-text", String(val));
    }}
    const {{ __comp: name, args, rawArgs }} = val;

    if (name === "Card" || name === "Stack") {{
      const card = el("section", "oui-card");
      card.appendChild(renderNode(args[0]));
      return card;
    }}
    if (name === "Header" || name === "CardHeader") {{
      const h = el("header", "oui-header");
      h.appendChild(el("h1", "", args[0] || TITLE));
      if (args[1]) h.appendChild(el("p", "", args[1]));
      return h;
    }}
    if (name === "Callout") {{
      const variant = ["info", "warning", "success"].includes(args[0]) ? args[0] : "info";
      const box = el("div", `oui-callout ${{variant}}`);
      if (args[1]) box.appendChild(el("strong", "", args[1]));
      if (args[2]) box.appendChild(el("span", "", args[2]));
      return box;
    }}
    if (name === "Tabs") {{
      const tid = `tabs_${{tabCounter++}}`;
      const items = (args[0] || []).filter((t) => t && (t.__comp === "Tab" || t.__comp === "TabItem"));
      const wrap = el("div", "oui-tabs");
      const bar = el("div", "oui-tabs-bar");
      const body = el("div", "oui-tab-body");
      let current = activeTabs[tid + "_idx"] ?? 0;
      if (current >= items.length) current = 0;

      function drawTab(idx) {{
        activeTabs[tid + "_idx"] = idx;
        activeTabs[tid] = items[idx]?.args?.[1] || "";
        bar.innerHTML = "";
        items.forEach((t, i) => {{
          const b = el("button", "oui-tab-btn" + (i === idx ? " active" : ""), t.args[1] || t.args[0]);
          b.type = "button";
          b.addEventListener("click", () => {{ drawTab(i); updateReceipt(); }});
          bar.appendChild(b);
        }});
        body.innerHTML = "";
        if (items[idx]) body.appendChild(renderNode(items[idx].args[2]));
      }}
      drawTab(current);
      wrap.append(bar, body);
      return wrap;
    }}
    if (name === "Table") {{
      const wrap = el("div", "oui-table-wrap");
      const tbl = el("table", "oui-table");
      const cols = Array.isArray(args[0]) ? args[0] : [];
      const isColOriented = cols.length > 0 && cols.some((c) => c && typeof c === "object" && c.__comp === "Col");
      const thead = el("thead");
      const htr = el("tr");
      cols.forEach((c) => {{
        const label = c && typeof c === "object" && c.__comp === "Col" ? (c.args[0] ?? "") : (c ?? "");
        htr.appendChild(el("th", "", label));
      }});
      thead.appendChild(htr);
      const tbody = el("tbody");
      if (isColOriented) {{
        const colData = cols.map((c) => (
          c && typeof c === "object" && c.__comp === "Col" && Array.isArray(c.args[1]) ? c.args[1] : []
        ));
        const maxLen = colData.reduce((m, arr) => Math.max(m, arr.length), 0);
        for (let rIdx = 0; rIdx < maxLen; rIdx++) {{
          const tr = el("tr");
          colData.forEach((arr) => {{
            const cell = rIdx < arr.length ? arr[rIdx] : "";
            tr.appendChild(el("td", "", cell ?? ""));
          }});
          tbody.appendChild(tr);
        }}
      }} else {{
        const rows = Array.isArray(args[1]) ? args[1] : [];
        rows.forEach((r) => {{
          const tr = el("tr");
          (Array.isArray(r) ? r : [r]).forEach((cell) => tr.appendChild(el("td", "", cell ?? "")));
          tbody.appendChild(tr);
        }});
      }}
      tbl.append(thead, tbody);
      wrap.appendChild(tbl);
      return wrap;
    }}
    if (name === "Steps") {{
      const box = el("div", "oui-steps");
      (args[0] || []).forEach((s) => {{
        const item = el("div", "oui-step");
        if (s && (s.__comp === "StepsItem" || s.__comp === "Step" || s.__comp)) {{
          item.appendChild(el("strong", "", s.args[0] || ""));
          if (s.args[1]) item.appendChild(el("span", "", s.args[1]));
        }} else {{
          item.textContent = String(s);
        }}
        box.appendChild(item);
      }});
      return box;
    }}
    if (name === "Form") {{
      const form = el("form", "oui-form");
      form.addEventListener("submit", (e) => e.preventDefault());
      if (args[2]) form.appendChild(renderNode(args[2]));
      if (args[1]) form.appendChild(renderNode(args[1]));
      return form;
    }}
    if (name === "FormControl") {{
      const wrap = el("div", "oui-field");
      if (args[0]) wrap.appendChild(el("label", "", args[0]));
      if (args[1]) wrap.appendChild(renderNode(args[1], {{ suppressLabel: true }}));
      if (args[2]) wrap.appendChild(el("span", "oui-field-hint", args[2]));
      return wrap;
    }}
    if (name === "Buttons") {{
      const dir = args[1] === "column" ? " column" : "";
      const box = el("div", "oui-buttons" + dir);
      box.appendChild(renderNode(args[0]));
      return box;
    }}
    if (name === "Select") {{
      const fieldName = String(args[0] || "choice");
      const items = args[1] || [];
      const placeholder = typeof args[2] === "string" ? args[2] : "";
      const legacyLabel = typeof args[3] === "string" ? args[3] : "";
      const labelTxt = legacyLabel || placeholder || fieldName;
      const bindRef = rawArgs[4]?.kind === "ref" && rawArgs[4].name.startsWith("$")
        ? rawArgs[4].name.slice(1) : fieldName;
      const sel = document.createElement("select");
      sel.name = fieldName;
      optionLabels[bindRef] = {{}};
      items.forEach((it) => {{
        if (!it || !it.__comp) return;
        const opt = document.createElement("option");
        opt.value = String(it.args[0] ?? "");
        opt.textContent = String(it.args[1] ?? it.args[0] ?? "");
        optionLabels[bindRef][opt.value] = opt.textContent;
        sel.appendChild(opt);
      }});
      if (state[bindRef] != null && state[bindRef] !== "") sel.value = String(state[bindRef]);
      else if (sel.options.length) state[bindRef] = sel.value;
      sel.addEventListener("change", () => {{
        state[bindRef] = sel.value;
        updateReceipt();
      }});
      if (opts && opts.suppressLabel) return sel;
      const wrap = el("div", "oui-field");
      wrap.appendChild(el("label", "", labelTxt));
      wrap.appendChild(sel);
      return wrap;
    }}
    if (name === "Input") {{
      const fieldName = String(args[0] || "note");
      const placeholder = String(args[1] || "");
      const bindRef = rawArgs[4]?.kind === "ref" && rawArgs[4].name.startsWith("$")
        ? rawArgs[4].name.slice(1) : fieldName;
      const inp = document.createElement("input");
      inp.name = fieldName;
      inp.type = String(args[2] || "text");
      inp.placeholder = placeholder;
      inp.value = String(state[bindRef] ?? "");
      inp.addEventListener("input", () => {{
        state[bindRef] = inp.value;
        updateReceipt();
      }});
      if (opts && opts.suppressLabel) return inp;
      const wrap = el("div", "oui-field");
      wrap.appendChild(el("label", "", fieldName));
      wrap.appendChild(inp);
      return wrap;
    }}
    if (name === "Button") {{
      const variant = args[2] === "secondary" || args[2] === "tertiary" ? "" : " primary";
      const b = el("button", "btn" + variant, args[0] || "确认");
      b.type = "button";
      b.addEventListener("click", () => runAction(args[1]));
      return b;
    }}
    if (name === "TextContent") {{
      return el("p", "oui-text", args[0] || "");
    }}
    if (name === "TagBlock") {{
      const box = el("div", "oui-tags");
      (args[0] || []).forEach((t) => box.appendChild(el("span", "oui-tag", t?.args?.[0] ?? t)));
      return box;
    }}
    const fallback = el("div", "oui-step");
    fallback.appendChild(el("strong", "", name));
    args.forEach((a) => fallback.appendChild(renderNode(a)));
    return fallback;
  }}

  function renderFallback() {{
    tabCounter = 0;
    appEl.innerHTML = "";
    const rootExpr = program.root || Object.values(program)[0];
    if (rootExpr) appEl.appendChild(renderNode(evalNode(rootExpr, {{}})));
    updateReceipt();
  }}

  // Render immediately with zero-dependency AST engine so page is instant offline,
  // then opportunistically upgrade via @openuidev/browser-bundle@0.2 if CDN & schema match.
  renderFallback();

  function collectComponentCalls(src) {{
    const toks = tokenize(src);
    const names = new Set();
    for (let i = 0; i < toks.length - 1; i++) {{
      const cur = toks[i], next = toks[i + 1];
      if (cur.type === "id" && /^[A-Z][A-Za-z0-9]*$/.test(cur.val) && next.type === "punc" && next.val === "(") {{
        if (!["Action", "Query", "Mutation"].includes(cur.val)) names.add(cur.val);
      }}
    }}
    return [...names];
  }}

  function tryUpgradeOpenUICdn() {{
    if (location.protocol === "file:") return;
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "https://cdn.jsdelivr.net/npm/@openuidev/browser-bundle@0.2/dist/openui-styles.css";
    document.head.appendChild(css);

    const script = document.createElement("script");
    script.src = "https://cdn.jsdelivr.net/npm/@openuidev/browser-bundle@0.2/dist/openui-bundle.min.js";
    script.async = true;
    script.onload = () => {{
      const api = window.__OpenUI;
      if (!api || !api.React || !api.createRoot || !api.Renderer || !api.openuiChatLibrary) return;
      // Only switch to OpenUI React Renderer when every component in source exists in openuiChatLibrary
      const compNames = new Set(Object.keys(api.openuiChatLibrary.components || {{}}));
      const used = collectComponentCalls(SOURCE);
      if (!used.length || !used.every((n) => compNames.has(n))) return;
      try {{
        const mount = document.createElement("div");
        const root = api.createRoot(mount);
        root.render(
          api.React.createElement(api.Renderer, {{
            response: SOURCE,
            library: api.openuiChatLibrary,
            onAction: (ev) => {{
              if (ev?.humanFriendlyMessage) lastAction = ev.humanFriendlyMessage;
              if (ev?.params && typeof ev.params === "object") {{
                for (const [pk, pv] of Object.entries(ev.params)) {{
                  state[pk.startsWith("$") ? pk.slice(1) : pk] = pv;
                }}
              }}
              if (ev?.formState && typeof ev.formState === "object") {{
                for (const [fk, fv] of Object.entries(ev.formState)) {{
                  if (fv && typeof fv === "object" && !Array.isArray(fv)) Object.assign(state, fv);
                  else state[fk.startsWith("$") ? fk.slice(1) : fk] = fv;
                }}
              }}
              updateReceipt();
              showToast(`OpenUI 事件已同步到回执栏`);
            }},
            onStateUpdate: (nextState) => {{
              if (nextState && typeof nextState === "object") {{
                for (const [k, v] of Object.entries(nextState)) {{
                  state[k.startsWith("$") ? k.slice(1) : k] = v;
                }}
              }}
              updateReceipt();
            }},
          }})
        );
        appEl.innerHTML = "";
        appEl.appendChild(mount);
        badgeEl.textContent = "OpenUI CDN Runtime";
      }} catch (_) {{
        // Keep built-in AST engine silently
      }}
    }};
    document.head.appendChild(script);
  }}
  tryUpgradeOpenUICdn();
}})();
</script>
</body>
</html>
"""


def _resolve_oui_path(raw_path: str, engine_root: Path) -> Path:
    cand = Path(raw_path)
    if cand.is_absolute():
        return cand
    cwd_cand = (Path.cwd() / cand).resolve()
    if cwd_cand.exists():
        return cwd_cand
    tpl_dir = engine_root / "templates" / "openui"
    tpl_cand = (tpl_dir / raw_path).resolve()
    if tpl_cand.exists():
        return tpl_cand
    if not raw_path.endswith(".oui"):
        tpl_oui = (tpl_dir / f"{raw_path}.oui").resolve()
        if tpl_oui.exists():
            return tpl_oui
    eng_cand = (engine_root / cand).resolve()
    if eng_cand.exists():
        return eng_cand
    return cwd_cand


def cmd_render_ui(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    oui_path = _resolve_oui_path(args.oui_path, engine_root)
    if not oui_path.exists():
        print(f"Error: .oui file not found: {oui_path}", file=sys.stderr)
        return 1

    source = read_text(oui_path)
    issues = validate_oui_source(source)
    if issues:
        print(f"Error: OpenUI syntax validation failed for {oui_path}:", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1

    title = args.title or oui_path.stem.replace("-", " ").title()
    html_text = build_sandbox_html(source, title, orca_mode=bool(args.orca))

    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = (Path.cwd() / out_path).resolve()
    elif args.orca:
        scratch = os.environ.get("ORCA_CHAT_SCRATCH_DIR", "").strip()
        if scratch:
            scratch_dir = Path(scratch)
            safe_stem = re.sub(r"[^A-Za-z0-9.-]+", "-", oui_path.stem).strip("-.") or "sandbox"
            short_hash = hashlib.sha256(f"{title}\0{source}".encode("utf-8")).hexdigest()[:6]
            candidate = scratch_dir / f"{safe_stem}-{short_hash}.html"
            nonce = 0
            while candidate.exists():
                nonce += 1
                short_hash = hashlib.sha256(
                    f"{title}\0{source}\0{time.time_ns()}\0{nonce}".encode("utf-8")
                ).hexdigest()[:6]
                candidate = scratch_dir / f"{safe_stem}-{short_hash}.html"
            out_path = candidate
        else:
            err_msg = validate_rsi_home(engine_root, rsi_home)
            if err_msg:
                print(f"Error: {err_msg}", file=sys.stderr)
                return 2
            out_path = rsi_home / "sandboxes" / f"{oui_path.stem}.html"
    else:
        err_msg = validate_rsi_home(engine_root, rsi_home)
        if err_msg:
            print(f"Error: {err_msg}", file=sys.stderr)
            return 2
        out_path = rsi_home / "sandboxes" / f"{oui_path.stem}.html"

    write_text(out_path, html_text)
    size_kb = len(html_text.encode("utf-8")) / 1024
    print(f"[render-ui] generated {out_path} ({size_kb:.1f} KB)")
    if args.orca:
        safe_tag_title = title.replace('"', "'")
        print(f'::orca-visual{{file="{out_path.name}" title="{safe_tag_title}"}}')
    return 0


# ---------------------------------------------------------------------------
# Subcommand: dashboard (Personal Interactive Triage Board)
# ---------------------------------------------------------------------------


def build_dashboard_html(
    engine_root: Path,
    rsi_home: Path | None = None,
    home_dir: Path | None = None,
) -> str:
    effective_home = home_dir if home_dir is not None else Path.home().resolve()
    effective_rsi_home = (
        rsi_home.resolve()
        if rsi_home is not None
        else (effective_home / ".agent-rsi").resolve()
    )
    staged_rows = read_jsonl(effective_rsi_home / "learning" / "staged.jsonl")
    personal_obs_rows = read_jsonl(effective_rsi_home / "learning" / "observations.jsonl")
    status = build_status_report(engine_root, effective_home, effective_rsi_home)
    combined_skills = [
        {**s, "scope": "engine"} for s in status["engineRepo"]["skills"]
    ] + [
        {**s, "scope": "personal"} for s in status["personalSpace"]["personalSkills"]
    ]
    payload = {
        "generatedAt": dt.date.today().isoformat(),
        "version": VERSION,
        "engineRoot": str(engine_root.resolve()),
        "rsiHome": str(effective_rsi_home),
        "publicLedger": status["personalSpace"]["confirmedLedger"],
        "engineLedger": status["engineRepo"]["publicLedger"],
        "localFunnel": status["personalSpace"]["stagedFunnel"],
        "rules": status["engineRepo"]["rules"],
        "personalRules": status["personalSpace"]["personalRules"],
        "skills": combined_skills,
        "localCandidates": staged_rows,
        "publicObservations": personal_obs_rows,
    }
    safe_json = (
        json.dumps(payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>AgentRSI 个人复盘与健康看板</title>
<style>
:root {{
  --bg: #ffffff; --fg: #111114; --surface: #f6f6f7; --line: rgba(17,17,20,.12);
  --muted: #5b6172; --accent: #0052cc; --mono: "JetBrains Mono", ui-monospace, monospace;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #08090d; --fg: #f1f3f8; --surface: #10121a; --line: rgba(255,255,255,.14);
    --muted: #9aa2b6; --accent: #4c9aff;
  }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; padding: 24px 18px 80px; background: var(--bg); color: var(--fg); font: 14px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
.wrap {{ max-width: 1080px; margin: 0 auto; display: grid; gap: 18px; }}
.head {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 8px; border-bottom: 1px solid var(--line); padding-bottom: 12px; }}
.head h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.03em; }}
.meta {{ font: 12px/1 var(--mono); color: var(--muted); }}
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }}
.kpi {{ border: 1px solid var(--line); border-radius: 10px; background: var(--surface); padding: 14px; }}
.kpi .lbl {{ font: 600 11px/1.2 var(--mono); text-transform: uppercase; color: var(--muted); }}
.kpi .val {{ font: 700 24px/1.2 var(--mono); margin-top: 6px; }}
.panel {{ border: 1px solid var(--line); border-radius: 10px; background: var(--surface); padding: 16px; display: grid; gap: 12px; }}
.panel h2 {{ margin: 0; font-size: 16px; }}
.cand {{ border: 1px solid var(--line); border-radius: 8px; background: var(--bg); padding: 12px; display: grid; gap: 8px; }}
.cand-top {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }}
.tag {{ font: 500 11px/1 var(--mono); padding: 3px 7px; border-radius: 999px; border: 1px solid var(--line); color: var(--muted); }}
select, input[type="search"] {{ padding: 6px 9px; border-radius: 7px; border: 1px solid var(--line); background: var(--surface); color: var(--fg); font-size: 13px; }}
pre {{ margin: 0; padding: 12px; border-radius: 8px; border: 1px solid var(--line); background: var(--bg); font: 12px/1.5 var(--mono); overflow-x: auto; }}
.btn {{ cursor: pointer; padding: 7px 12px; border-radius: 8px; border: 1px solid var(--accent); background: var(--accent); color: #fff; font: 600 12.5px/1.2 sans-serif; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; background: var(--bg); border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }}
th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }}
th {{ font: 600 11px/1.2 var(--mono); color: var(--muted); background: var(--surface); }}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <h1>AgentRSI 本地复盘与健康看板</h1>
    <span id="meta" class="meta"></span>
  </div>
  <div id="kpis" class="kpis"></div>
  <section class="panel">
    <h2>1. 个人待确认候选（~/.agent-rsi/learning/staged.jsonl）批量裁决</h2>
    <div id="candidates"></div>
    <pre id="batch-cmd"></pre>
    <div><button id="copy-btn" class="btn" type="button">复制批量命令与聊天回执</button></div>
  </section>
  <section class="panel">
    <h2>2. 技能预算与血缘健康（官方引擎 + 个人扩展）</h2>
    <div id="skills"></div>
  </section>
  <section class="panel">
    <h2>3. 已确认个人台账（~/.agent-rsi/learning/observations.jsonl）</h2>
    <input id="search" type="search" placeholder="按编号、类别、场景或建议动作筛选..." />
    <div id="public-table"></div>
  </section>
</div>
<script id="dash-data" type="application/json">{safe_json}</script>
<script>
(() => {{
  function esc(val) {{
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  const data = JSON.parse(document.getElementById("dash-data").textContent);
  document.getElementById("meta").textContent = `generated ${{data.generatedAt}} · confirmed ${{data.publicLedger.total}} · staged ${{data.localFunnel.total}}`;

  const kpis = [
    ["已确认个人经验", data.publicLedger.total],
    ["已记录血缘", `${{data.publicLedger.promotedWithLineage}} (${{Math.round(data.publicLedger.lineageRatio * 100)}}%)`],
    ["待确认候选", data.localFunnel.pending],
    ["重复观察 (>=2)", data.localFunnel.recurring],
    ["超 30 天单次", data.localFunnel.staleOver30d],
    ["技能总数", data.skills.length],
  ];
  document.getElementById("kpis").innerHTML = kpis.map(([l, v]) =>
    `<div class="kpi"><div class="lbl">${{esc(l)}}</div><div class="val">${{esc(v)}}</div></div>`
  ).join("");

  const cands = data.localCandidates.filter((c) => ["observed", "recurring"].includes(c.status));
  const candEl = document.getElementById("candidates");
  const cmdEl = document.getElementById("batch-cmd");
  const SIGNAL_CN = {{
    correction: "显式纠偏",
    decision: "方案拍板",
    blindspot: "排障/审查盲区",
    ritual: "高频交付仪式",
  }};
  const TARGET_CN = {{
    rule: "写入个人全局规矩",
    skill: "提炼为个人技能",
    local: "写入当前项目约定",
    inbox: "记入经验备忘",
  }};
  function defaultDestFor(c) {{
    const t = String(c.target || "").toLowerCase();
    if (t === "rule") return "rules/personal.md";
    if (t === "local") return "local_only";
    return "confirmed";
  }}
  const choices = cands.map((c, idx) => ({{
    index: idx + 1, id: c.id, checked: c.hit_count >= 2, dest: defaultDestFor(c)
  }}));

  function updateBatch() {{
    const cli = [];
    const chat = [];
    choices.forEach((ch) => {{
      if (!ch.checked) return;
      if (ch.dest === "confirmed") {{
        cli.push(`python scripts/rsi.py promote ${{ch.id}} --status confirmed`);
        chat.push(`沉淀 ${{ch.index}}`);
      }} else if (ch.dest === "local_only" || ch.dest === "archived") {{
        cli.push(`python scripts/rsi.py promote ${{ch.id}} --status ${{ch.dest}}`);
        chat.push(`${{ch.dest === "local_only" ? "仅本地" : "归档"}} ${{ch.index}}`);
      }} else {{
        cli.push(`python scripts/rsi.py promote ${{ch.id}} --status promoted --promoted-to ${{ch.dest}}`);
        chat.push(`沉淀 ${{ch.index}} -> ${{ch.dest}}`);
      }}
    }});
    cmdEl.textContent = cli.length
      ? `# CLI 执行\\n${{cli.join("\\n")}}\\n\\n# 或直接回复 Agent\\n${{chat.join("; ")}}`
      : "# 当前没有选中的待复盘候选。";
  }}

  if (!cands.length) {{
    candEl.innerHTML = `<div class="meta">当前待确认候选为空或已全部裁决。使用 python scripts/rsi.py add 记录新候选。</div>`;
  }} else {{
    candEl.innerHTML = "";
    cands.forEach((c, idx) => {{
      const box = document.createElement("div");
      box.className = "cand";
      const sigLbl = SIGNAL_CN[c.signal_type] || c.signal_type;
      const rawTarget = String(c.target || (c.signal_type === "correction" ? "rule" : "inbox")).toLowerCase();
      const targetLbl = TARGET_CN[rawTarget] || c.target || "记入经验备忘";
      box.innerHTML = `
        <div class="cand-top">
          <label><input type="checkbox" ${{choices[idx].checked ? "checked" : ""}} /> <strong>#${{idx + 1}} ${{esc(c.id)}}</strong> · ${{esc(c.category)}}</label>
          <span><span class="tag">${{esc(sigLbl)}}</span> <span class="tag">拟去向：${{esc(targetLbl)}}</span> <span class="tag">hit=${{esc(c.hit_count)}}</span></span>
        </div>
        <div>起因：${{esc(c.scenario)}}</div>
        <div class="meta">后续做法：${{esc(c.action)}}</div>
        <div>去向：<select>
          <option value="confirmed" ${{choices[idx].dest === "confirmed" ? "selected" : ""}}>个人经验库（observations.jsonl）</option>
          <option value="rules/personal.md" ${{choices[idx].dest === "rules/personal.md" ? "selected" : ""}}>个人协作偏好（rules/personal.md）</option>
          <option value="skills/ask-agent-rsi/SKILL.md">Skill · ask-agent-rsi</option>
          <option value="skills/rsi-console/SKILL.md">Skill · rsi-console</option>
          <option value="skills/jira-issue-delivery/SKILL.md">Skill · jira-issue-delivery</option>
          <option value="skills/rsi-steward/SKILL.md">Skill · rsi-steward</option>
          <option value="skills/openui-workbench/SKILL.md">Skill · openui-workbench</option>
          <option value="local_only" ${{choices[idx].dest === "local_only" ? "selected" : ""}}>仅保留在暂存区（local_only）</option>
          <option value="archived">归档（archived）</option>
        </select></div>`;
      box.querySelector("input").addEventListener("change", (e) => {{ choices[idx].checked = e.target.checked; updateBatch(); }});
      box.querySelector("select").addEventListener("change", (e) => {{ choices[idx].dest = e.target.value; updateBatch(); }});
      candEl.appendChild(box);
    }});
  }}
  updateBatch();

  document.getElementById("copy-btn").addEventListener("click", async () => {{
    try {{ await navigator.clipboard.writeText(cmdEl.textContent); }} catch (_) {{}}
  }});

  document.getElementById("skills").innerHTML = `<table><thead><tr><th>来源</th><th>Skill</th><th>行数 / 120 预算</th><th>状态</th><th>血缘沉淀数</th></tr></thead><tbody>` +
    data.skills.map((s) => `<tr><td><span class="tag">${{esc(s.scope || "engine")}}</span></td><td><code>${{esc(s.id)}}</code></td><td>${{esc(s.lines)}} / ${{esc(s.softLimit)}}</td><td>${{esc(String(s.status || "").toUpperCase())}}</td><td>${{esc(s.promotedCount)}}</td></tr>`).join("") +
    `</tbody></table>`;

  const pubEl = document.getElementById("public-table");
  function renderPublic(q) {{
    const kw = (q || "").trim().toLowerCase();
    const list = data.publicObservations.filter((o) =>
      !kw || [o.id, o.category, o.scenario, o.action, o.status_label, o.promoted_to || ""].join(" ").toLowerCase().includes(kw)
    );
    pubEl.innerHTML = `<table><thead><tr><th>ID</th><th>类别</th><th>场景</th><th>建议动作</th><th>状态 / 血缘</th></tr></thead><tbody>` +
      list.map((o) => `<tr><td><code>${{esc(o.id)}}</code></td><td>${{esc(o.category)}}</td><td>${{esc(o.scenario)}}</td><td>${{esc(o.action)}}</td><td>${{esc(o.status_label)}}${{o.promoted_to ? `<br/><code>${{esc(o.promoted_to)}}</code>` : ""}}</td></tr>`).join("") +
      `</tbody></table>`;
  }}
  renderPublic("");
  document.getElementById("search").addEventListener("input", (e) => renderPublic(e.target.value));
}})();
</script>
</body>
</html>
"""


def cmd_dashboard(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2
    home_dir = resolve_home_dir(args)
    out_path = (
        Path(args.out).resolve()
        if args.out
        else rsi_home / "learning" / "dashboard.html"
    )
    html_text = build_dashboard_html(engine_root, rsi_home=rsi_home, home_dir=home_dir)
    write_text(out_path, html_text)
    print(f"[dashboard] generated {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: console (Dual-Mode Local 127.0.0.1 Control Center & Snapshot)
# ---------------------------------------------------------------------------

CONSOLE_BINARY_SUFFIXES: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".pyc", ".zip"}
)


def _classify_console_file(rel_posix: str) -> str:
    if rel_posix.startswith("sandboxes/") and rel_posix.endswith(".html"):
        return "sandbox_html"
    if rel_posix.endswith(".jsonl"):
        return "jsonl"
    if rel_posix.endswith(".json"):
        return "json"
    if rel_posix.endswith(".oui"):
        return "oui"
    if rel_posix.endswith(".md"):
        return "markdown"
    return "text"


def _resolve_safe_console_file(
    scope: str, raw_rel: str, engine_root: Path, rsi_home: Path
) -> tuple[Path | None, str | None, int, str]:
    if scope not in ("personal", "engine"):
        return None, None, 400, "invalid scope"
    cleaned = (raw_rel or "").strip()
    if (
        not cleaned
        or "\x00" in cleaned
        or cleaned.startswith(("/", "\\"))
        or ":" in cleaned
    ):
        return None, None, 400, "invalid relative path"
    parts = [p for p in cleaned.replace("\\", "/").split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return None, None, 403, "path traversal forbidden"
    for part in parts:
        if (
            part in SKIP_DIRS
            or part.startswith((".console-", ".selftest-"))
            or part.endswith(".tmp")
        ):
            return None, None, 403, "restricted internal file"
    if scope == "personal" and parts[0] == "engine":
        return None, None, 403, "engine directory excluded from personal scope"

    base_dir = rsi_home.resolve() if scope == "personal" else engine_root.resolve()
    candidate = (base_dir / Path(*parts)).resolve()
    if candidate == base_dir or not is_same_or_subpath(candidate, base_dir):
        return None, None, 403, "path escapes scope root"
    if scope == "personal" and is_same_or_subpath(candidate, engine_root.resolve()):
        return None, None, 403, "path enters engine root"
    if candidate.suffix.lower() in CONSOLE_BINARY_SUFFIXES:
        return None, None, 400, "binary file preview unsupported"
    if not candidate.is_file():
        return None, None, 404, "file not found"
    return candidate, "/".join(parts), 200, "ok"


def collect_console_files(
    engine_root: Path, rsi_home: Path
) -> dict[str, list[dict[str, Any]]]:
    eng_resolved = engine_root.resolve()
    rsi_resolved = rsi_home.resolve()
    per_file_cap = 48 * 1024
    total_cap = 310 * 1024
    used_preview_bytes = 0

    def _build_entry(scope: str, fpath: Path, rel_posix: str) -> dict[str, Any] | None:
        nonlocal used_preview_bytes
        try:
            st = fpath.stat()
            raw = fpath.read_bytes()[: per_file_cap + 1]
        except OSError:
            return None
        if b"\x00" in raw[:4096]:
            return None
        size_bytes = int(st.st_size)
        mtime_str = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
        kind = _classify_console_file(rel_posix)
        writable = bool(scope == "personal" and rel_posix == "rules/personal.md")

        preview_text = ""
        preview_truncated = size_bytes > 0
        remain = total_cap - used_preview_bytes
        if remain > 512:
            take = min(len(raw), per_file_cap, remain)
            preview_text = raw[:take].decode("utf-8", errors="replace")
            preview_truncated = size_bytes > take
            used_preview_bytes += take

        badge = kind
        if writable:
            badge = "可编辑"
        elif kind == "jsonl":
            line_cnt = sum(1 for ln in preview_text.splitlines() if ln.strip())
            badge = f"{line_cnt}{'+' if preview_truncated else ''} 条"
        elif kind == "sandbox_html":
            badge = "交互沙盘"
        elif rel_posix.endswith("SKILL.md") and not preview_truncated:
            badge = f"{len(preview_text.splitlines())} 行"

        return {
            "scope": scope,
            "path": rel_posix,
            "sizeBytes": size_bytes,
            "mtime": mtime_str,
            "writable": writable,
            "kind": kind,
            "badge": badge,
            "preview": preview_text,
            "previewTruncated": preview_truncated,
        }

    personal_candidates: list[tuple[int, str, Path]] = []
    if rsi_resolved.is_dir():
        for dirpath, dirnames, filenames in os.walk(rsi_resolved):
            dp = Path(dirpath)
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in SKIP_DIRS
                and d != "engine"
                and not d.startswith((".console-", ".selftest-"))
                and not is_same_or_subpath(dp / d, eng_resolved)
            )
            for fname in sorted(filenames):
                if (
                    fname in (".gitignore", ".DS_Store", "Thumbs.db")
                    or fname.startswith((".console-", ".selftest-"))
                    or fname.endswith(".tmp")
                ):
                    continue
                fpath = dp / fname
                if fpath.suffix.lower() in CONSOLE_BINARY_SUFFIXES or not fpath.is_file():
                    continue
                rel = fpath.relative_to(rsi_resolved).as_posix()
                if rel in ("learning/console.html", "learning/dashboard.html"):
                    continue
                prio = 5
                if rel == "rules/personal.md":
                    prio = 0
                elif rel in ("config.json", "README.md"):
                    prio = 1
                elif rel.startswith("learning/"):
                    prio = 2
                elif rel.startswith("skills/"):
                    prio = 3
                elif rel == "catalog.md":
                    prio = 4
                elif rel.startswith("sandboxes/"):
                    prio = 6
                personal_candidates.append((prio, rel, fpath))

    personal_candidates.sort(key=lambda t: (t[0], t[1]))
    personal_entries = [
        ent
        for _, rel, fp in personal_candidates
        if (ent := _build_entry("personal", fp, rel)) is not None
    ]

    engine_paths: list[Path] = []
    if (eng_resolved / "rules").is_dir():
        engine_paths.extend(sorted((eng_resolved / "rules").glob("*.md")))
    if (eng_resolved / "skills").is_dir():
        for sk_dir in sorted(p for p in (eng_resolved / "skills").iterdir() if p.is_dir()):
            sk_md = sk_dir / "SKILL.md"
            if sk_md.is_file():
                engine_paths.append(sk_md)
            ref_dir = sk_dir / "references"
            if ref_dir.is_dir():
                engine_paths.extend(sorted(p for p in ref_dir.rglob("*") if p.is_file()))
    if (eng_resolved / "templates" / "openui").is_dir():
        engine_paths.extend(sorted((eng_resolved / "templates" / "openui").glob("*.oui")))
    for rel_item in ("learning/observations.jsonl", "learning/inbox.md"):
        cand = eng_resolved / rel_item
        if cand.is_file():
            engine_paths.append(cand)

    engine_entries = [
        ent
        for fp in engine_paths
        if (
            ent := _build_entry(
                "engine", fp, fp.relative_to(eng_resolved).as_posix()
            )
        )
        is not None
    ]
    return {"personal": personal_entries, "engine": engine_entries}


def _collect_engine_git_meta(engine_root: Path) -> dict[str, Any]:
    if not (engine_root / ".git").exists():
        return {"isGitRepo": False, "head": None, "clean": True, "dirtyCount": 0}
    rc_h, out_h, _ = _run_git(engine_root, ["rev-parse", "--short", "HEAD"])
    rc_s, out_s, _ = _run_git(engine_root, ["status", "--porcelain"])
    head = out_h.strip() if rc_h == 0 and out_h.strip() else None
    dirty_lines = (
        [ln for ln in out_s.splitlines() if ln.strip()] if rc_s == 0 else []
    )
    return {
        "isGitRepo": True,
        "head": head,
        "clean": len(dirty_lines) == 0,
        "dirtyCount": len(dirty_lines),
    }


def _escape_json_for_html_script(payload: dict[str, Any]) -> str:
    return (
        json.dumps(payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def build_console_payload(
    engine_root: Path,
    home_dir: Path,
    rsi_home: Path,
    project_dir: Path | None = None,
    mode: str = "snapshot",
    api_token: str | None = None,
    orca_mode: bool = False,
    selftest_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    eng_resolved = engine_root.resolve()
    rsi_resolved = rsi_home.resolve()
    home_resolved = home_dir.resolve()

    status_rep = build_status_report(eng_resolved, home_resolved, rsi_resolved)
    catalog_rep = build_catalog_report(
        eng_resolved, home_resolved, rsi_resolved, project_dir
    )
    selftest_rep = (
        selftest_report
        if selftest_report is not None
        else run_selftest(eng_resolved, home_resolved, rsi_resolved)
    )

    mount_paths = {
        "agy": str(home_resolved / ".gemini" / "config" / "plugins" / PLUGIN_NAME),
        "codex": str(home_resolved / ".agents" / "skills"),
        "claude": str(home_resolved / ".claude" / "skills"),
        "cursor": str(home_resolved / ".cursor" / "plugins" / "local" / PLUGIN_NAME),
    }
    enriched_agents: dict[str, Any] = {}
    for ag_key, ag_info in status_rep["agents"].items():
        enriched_agents[ag_key] = {
            **ag_info,
            "mountPath": mount_paths.get(ag_key, ""),
        }

    engine_rule_bytes = sum(int(r.get("bytes", 0)) for r in status_rep["rules"])
    personal_active_bytes = sum(
        int(r.get("bytes", 0)) for r in status_rep["personalSpace"]["personalRules"]
    )
    pers_rule_file = rsi_resolved / "rules" / "personal.md"
    personal_raw_bytes = (
        len(pers_rule_file.read_bytes()) if pers_rule_file.is_file() else 0
    )

    return {
        "ok": True,
        "generatedAt": dt.datetime.now().replace(microsecond=0).isoformat(),
        "mode": mode,
        "orcaMode": bool(orca_mode),
        "version": VERSION,
        "apiToken": api_token if mode == "live" else None,
        "engineRoot": str(eng_resolved),
        "rsiHome": str(rsi_resolved),
        "git": _collect_engine_git_meta(eng_resolved),
        "selftest": selftest_rep,
        "configuredAgents": _read_configured_agents(rsi_resolved),
        "agents": enriched_agents,
        "status": status_rep,
        "catalog": catalog_rep,
        "files": collect_console_files(eng_resolved, rsi_resolved),
        "ledgers": {
            "personalStaged": read_jsonl(rsi_resolved / "learning" / "staged.jsonl"),
            "personalConfirmed": read_jsonl(
                rsi_resolved / "learning" / "observations.jsonl"
            ),
            "enginePublic": read_jsonl(
                eng_resolved / "learning" / "observations.jsonl"
            ),
        },
        "budgets": {
            "ruleByteLimit": RULE_BYTE_LIMIT,
            "skillSoftLineLimit": SKILL_SOFT_LINE_LIMIT,
            "skillHardLineLimit": SKILL_HARD_LINE_LIMIT,
            "staleDays": STALE_DAYS,
            "engineRuleBytes": engine_rule_bytes,
            "personalRuleRawBytes": personal_raw_bytes,
            "personalRuleActiveBytes": personal_active_bytes,
            "combinedRuleBytes": engine_rule_bytes + personal_active_bytes,
        },
    }


def assemble_console_html(
    engine_root: Path,
    payload: dict[str, Any],
    title: str = "AgentRSI 可视化控制台",
    orca_mode: bool = False,
) -> str:
    tpl_dir = engine_root.resolve() / "templates" / "console"
    skeleton = read_text(tpl_dir / "index.html")
    css_text = read_text(tpl_dir / "console.css")
    js_text = read_text(tpl_dir / "console.js")
    safe_json = _escape_json_for_html_script(payload)

    replacements = {
        "__CONSOLE_TITLE__": html_lib.escape(title, quote=True),
        "__CONSOLE_BODY_CLASS__": "is-orca" if orca_mode else "",
        "/*__CONSOLE_CSS__*/": css_text,
        "__CONSOLE_DATA_JSON__": safe_json,
        "/*__CONSOLE_JS__*/": js_text,
    }
    pattern = re.compile("|".join(re.escape(k) for k in replacements))
    return pattern.sub(lambda m: replacements[m.group(0)], skeleton)


class _ConsoleHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def create_console_http_server(
    engine_root: Path,
    home_dir: Path,
    rsi_home: Path,
    project_dir: Path | None = None,
    port: int = 0,
    token: str | None = None,
    idle_timeout: int = 1800,
) -> tuple[_ConsoleHTTPServer, dict[str, Any]]:
    eng_resolved = engine_root.resolve()
    home_resolved = home_dir.resolve()
    rsi_resolved = rsi_home.resolve()
    proj_resolved = project_dir.resolve() if project_dir is not None else None
    session_token = token or secrets.token_urlsafe(24)

    ctx: dict[str, Any] = {
        "lock": threading.Lock(),
        "token": session_token,
        "last_activity": time.monotonic(),
        "idle_timeout": max(5, int(idle_timeout)),
        "shutdown_event": threading.Event(),
        "cached_selftest": None,
        "port": 0,
    }

    def _sync_auto_locked() -> dict[str, Any]:
        sync_agents, resolved_agents, _ = _parse_agent_targets(
            "auto", home_resolved, allow_auto=True, rsi_home=rsi_resolved
        )
        res = run_sync(
            eng_resolved, home_resolved, sync_agents, dry_run=False, rsi_home=rsi_resolved
        )
        if (rsi_resolved / "config.json").exists():
            if _merge_config_agents(rsi_resolved, resolved_agents):
                res["actions"].append(f"update config agents: {rsi_resolved / 'config.json'}")
            cat_path = refresh_personal_catalog(eng_resolved, home_resolved, rsi_resolved)
            res["actions"].append(f"refresh personal catalog: {cat_path}")
        ctx["cached_selftest"] = run_selftest(eng_resolved, home_resolved, rsi_resolved)
        return res

    def _fresh_payload_locked() -> dict[str, Any]:
        if ctx["cached_selftest"] is None:
            ctx["cached_selftest"] = run_selftest(
                eng_resolved, home_resolved, rsi_resolved
            )
        return build_console_payload(
            eng_resolved,
            home_resolved,
            rsi_resolved,
            project_dir=proj_resolved,
            mode="live",
            api_token=session_token,
            orca_mode=False,
            selftest_report=ctx["cached_selftest"],
        )

    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_raw(
            self, status_code: int, content_type: str, body_bytes: bytes
        ) -> None:
            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body_bytes)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.end_headers()
            self.wfile.write(body_bytes)

        def _send_json(self, status_code: int, data: dict[str, Any]) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send_raw(status_code, "application/json; charset=utf-8", raw)

        def _check_host(self) -> bool:
            host_hdr = (self.headers.get("Host") or "").strip().lower()
            actual_port = ctx["port"]
            allowed = {f"127.0.0.1:{actual_port}", f"localhost:{actual_port}"}
            if actual_port == 80:
                allowed.update({"127.0.0.1", "localhost"})
            if host_hdr not in allowed:
                self._send_json(403, {"ok": False, "error": "Forbidden Host header"})
                return False
            return True

        def _check_header_token(self) -> bool:
            provided = (self.headers.get("X-RSI-Token") or "").strip()
            if not provided or not secrets.compare_digest(provided, session_token):
                self._send_json(
                    403, {"ok": False, "error": "Forbidden: invalid X-RSI-Token"}
                )
                return False
            ctx["last_activity"] = time.monotonic()
            return True

        def _read_json_body(self) -> dict[str, Any] | None:
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length"})
                return None
            if length < 0 or length > 1024 * 1024:
                self._send_json(413, {"ok": False, "error": "Payload too large"})
                return None
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                return None
            if not isinstance(parsed, dict):
                self._send_json(400, {"ok": False, "error": "JSON object required"})
                return None
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            if not self._check_host():
                return
            parsed = urllib.parse.urlparse(self.path)
            route = parsed.path
            query = urllib.parse.parse_qs(parsed.query)

            if route == "/api/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "pid": os.getpid(),
                        "port": ctx["port"],
                        "version": VERSION,
                    },
                )
                return

            if route in ("/favicon.ico", "/favicon.svg"):
                fav = eng_resolved / "site" / "favicon.svg"
                if fav.is_file():
                    self._send_raw(200, "image/svg+xml", fav.read_bytes())
                else:
                    self._send_raw(204, "text/plain", b"")
                return

            if route in ("/", "/index.html"):
                q_tok = (query.get("token") or [""])[0]
                if not q_tok or not secrets.compare_digest(q_tok, session_token):
                    self._send_raw(
                        403,
                        "text/plain; charset=utf-8",
                        b"Forbidden: missing or invalid session token",
                    )
                    return
                ctx["last_activity"] = time.monotonic()
                with ctx["lock"]:
                    payload = _fresh_payload_locked()
                    html_doc = assemble_console_html(
                        eng_resolved, payload, orca_mode=False
                    )
                self._send_raw(
                    200, "text/html; charset=utf-8", html_doc.encode("utf-8")
                )
                return

            if route.startswith("/sandbox/"):
                q_tok = (query.get("token") or [""])[0]
                if not q_tok or not secrets.compare_digest(q_tok, session_token):
                    self._send_raw(
                        403, "text/plain; charset=utf-8", b"Forbidden: invalid token"
                    )
                    return
                name = urllib.parse.unquote(route[len("/sandbox/") :])
                if not re.fullmatch(r"[A-Za-z0-9._-]+\.html", name) or name.startswith("."):
                    self._send_raw(
                        400, "text/plain; charset=utf-8", b"Invalid sandbox filename"
                    )
                    return
                sb_root = (rsi_resolved / "sandboxes").resolve()
                target = (sb_root / name).resolve()
                if not is_same_or_subpath(target, sb_root) or target == sb_root:
                    self._send_raw(403, "text/plain; charset=utf-8", b"Forbidden")
                    return
                if not target.is_file():
                    self._send_raw(404, "text/plain; charset=utf-8", b"Not found")
                    return
                ctx["last_activity"] = time.monotonic()
                self._send_raw(200, "text/html; charset=utf-8", target.read_bytes())
                return

            if route == "/api/state":
                if not self._check_header_token():
                    return
                with ctx["lock"]:
                    payload = _fresh_payload_locked()
                self._send_json(200, payload)
                return

            if route == "/api/file":
                if not self._check_header_token():
                    return
                scope = (query.get("scope") or [""])[0].strip()
                rel_arg = (query.get("path") or [""])[0]
                with ctx["lock"]:
                    fpath, norm_rel, code, msg = _resolve_safe_console_file(
                        scope, rel_arg, eng_resolved, rsi_resolved
                    )
                    if fpath is None or norm_rel is None:
                        self._send_json(code, {"ok": False, "error": msg})
                        return
                    max_read = 256 * 1024
                    raw_bytes = fpath.read_bytes()
                    if b"\x00" in raw_bytes[:4096]:
                        self._send_json(
                            400, {"ok": False, "error": "Binary file unsupported"}
                        )
                        return
                    total_sz = len(raw_bytes)
                    truncated = total_sz > max_read
                    content_str = raw_bytes[:max_read].decode("utf-8", errors="replace")
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "scope": scope,
                        "path": norm_rel,
                        "content": content_str,
                        "truncated": truncated,
                        "sizeBytes": total_sz,
                    },
                )
                return

            self._send_json(404, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if not self._check_host() or not self._check_header_token():
                return
            route = urllib.parse.urlparse(self.path).path

            if route == "/api/heartbeat":
                self._send_json(200, {"ok": True})
                return

            if route == "/api/shutdown":
                ctx["shutdown_event"].set()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                self._send_json(200, {"ok": True})
                return

            body = self._read_json_body()
            if body is None:
                return

            if route == "/api/promote":
                obs_id = str(body.get("obsId") or "").strip()
                status_val = body.get("status")
                promoted_to = body.get("promotedTo")
                if not obs_id:
                    self._send_json(400, {"ok": False, "error": "obsId is required"})
                    return
                if status_val is not None and status_val not in (
                    "confirmed",
                    "promoted",
                    "local_only",
                    "archived",
                ):
                    self._send_json(400, {"ok": False, "error": "Invalid status"})
                    return
                with ctx["lock"]:
                    out_buf, err_buf = io.StringIO(), io.StringIO()
                    with (
                        contextlib.redirect_stdout(out_buf),
                        contextlib.redirect_stderr(err_buf),
                    ):
                        rc = cmd_promote(
                            argparse.Namespace(
                                obs_id=obs_id,
                                status=status_val,
                                promoted_to=str(promoted_to).strip()
                                if promoted_to
                                else None,
                            ),
                            eng_resolved,
                            rsi_resolved,
                        )
                    fresh = _fresh_payload_locked()
                if rc != 0:
                    err_text = (err_buf.getvalue() or out_buf.getvalue()).strip()
                    self._send_json(
                        400, {"ok": False, "error": err_text, "state": fresh}
                    )
                    return
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "message": out_buf.getvalue().strip(),
                        "state": fresh,
                    },
                )
                return

            if route == "/api/personal-rules":
                content = body.get("content")
                auto_sync = bool(body.get("autoSync", True))
                if not isinstance(content, str):
                    self._send_json(
                        400, {"ok": False, "error": "content must be a string"}
                    )
                    return
                byte_len = len(content.encode("utf-8"))
                if byte_len > RULE_BYTE_LIMIT:
                    self._send_json(
                        400,
                        {
                            "ok": False,
                            "error": f"个人规则超出 {RULE_BYTE_LIMIT} 字节上限（当前 {byte_len} 字节）",
                        },
                    )
                    return
                with ctx["lock"]:
                    write_text(rsi_resolved / "rules" / "personal.md", content)
                    sync_actions: list[str] = []
                    if auto_sync:
                        sync_res = _sync_auto_locked()
                        sync_actions = sync_res["actions"]
                    fresh = _fresh_payload_locked()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "bytes": byte_len,
                        "syncActions": sync_actions,
                        "state": fresh,
                    },
                )
                return

            if route == "/api/sync":
                with ctx["lock"]:
                    sync_res = _sync_auto_locked()
                    fresh = _fresh_payload_locked()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "actions": sync_res["actions"],
                        "warnings": sync_res["warnings"],
                        "state": fresh,
                    },
                )
                return

            if route == "/api/selftest":
                with ctx["lock"]:
                    report = run_selftest(eng_resolved, home_resolved, rsi_resolved)
                    ctx["cached_selftest"] = report
                    fresh = _fresh_payload_locked()
                self._send_json(
                    200,
                    {"ok": report["ok"], "selftest": report, "state": fresh},
                )
                return

            self._send_json(404, {"ok": False, "error": "Not found"})

    httpd = _ConsoleHTTPServer(("127.0.0.1", int(port)), _Handler)
    ctx["port"] = int(httpd.server_address[1])
    ctx["url"] = f"http://127.0.0.1:{ctx['port']}/?token={session_token}"
    return httpd, ctx


def _local_http_json(
    url: str,
    method: str = "GET",
    token: str | None = None,
    timeout: float = 1.5,
) -> tuple[int, dict[str, Any]]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers: dict[str, str] = {}
    data: bytes | None = None
    if method.upper() == "POST":
        data = b"{}"
        headers["Content-Type"] = "application/json"
    if token:
        headers["X-RSI-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        with exc:
            raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except ValueError:
            parsed = {"error": raw}
        return int(exc.code), parsed
    except (OSError, ValueError):
        return 0, {}


def _write_console_state_file(state_file: Path, info: dict[str, Any]) -> None:
    write_text(state_file, json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    if os.name != "nt":
        try:
            os.chmod(state_file, 0o600)
        except OSError:
            pass


def _stop_existing_console_server(state_file: Path) -> bool:
    if not state_file.is_file():
        return False
    try:
        recorded = json.loads(read_text(state_file))
    except (OSError, ValueError):
        try:
            state_file.unlink()
        except OSError:
            pass
        return False
    port = int(recorded.get("port") or 0)
    tok = str(recorded.get("token") or "")
    stopped = False
    if port > 0 and tok:
        code, _ = _local_http_json(
            f"http://127.0.0.1:{port}/api/shutdown",
            method="POST",
            token=tok,
            timeout=1.5,
        )
        if code == 200:
            stopped = True
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                hc, _ = _local_http_json(
                    f"http://127.0.0.1:{port}/api/health", timeout=0.4
                )
                if hc == 0:
                    break
                time.sleep(0.05)
    try:
        state_file.unlink(missing_ok=True)
    except OSError:
        pass
    return stopped


def _spawn_detached_console_process(child_cmd: list[str]) -> subprocess.Popen[Any]:
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        base_flags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        breakaway_flag = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
        try:
            return subprocess.Popen(
                child_cmd, **popen_kwargs, creationflags=base_flags | breakaway_flag
            )
        except OSError:
            return subprocess.Popen(
                child_cmd, **popen_kwargs, creationflags=base_flags
            )
    popen_kwargs["start_new_session"] = True
    return subprocess.Popen(child_cmd, **popen_kwargs)


def cmd_console(
    args: argparse.Namespace, engine_root: Path, rsi_home: Path
) -> int:
    err_msg = validate_rsi_home(engine_root, rsi_home)
    if err_msg:
        print(f"Error: {err_msg}", file=sys.stderr)
        return 2

    home_dir = resolve_home_dir(args)
    project_dir = (
        Path(args.project).expanduser().resolve()
        if getattr(args, "project", None)
        else None
    )
    state_file = (
        Path(args.server_state_file).expanduser().resolve()
        if getattr(args, "server_state_file", None)
        else (rsi_home / ".console-server.json")
    )

    if args.stop:
        was_running = _stop_existing_console_server(state_file)
        if args.json:
            print(
                json.dumps(
                    {"ok": True, "stopped": was_running, "stateFile": str(state_file)},
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            msg = "stopped running console server" if was_running else "no active console server found"
            print(f"[console] {msg}")
        return 0

    is_orca = bool(args.orca)
    is_snapshot = bool(args.snapshot or is_orca)
    if is_snapshot:
        payload = build_console_payload(
            engine_root,
            home_dir,
            rsi_home,
            project_dir=project_dir,
            mode="snapshot",
            api_token=None,
            orca_mode=is_orca,
        )
        title = "AgentRSI 可视化控制台"
        html_text = assemble_console_html(
            engine_root, payload, title=title, orca_mode=is_orca
        )
        if args.out:
            out_path = Path(args.out).expanduser()
            if not out_path.is_absolute():
                out_path = (Path.cwd() / out_path).resolve()
            else:
                out_path = out_path.resolve()
        elif is_orca:
            scratch = os.environ.get("ORCA_CHAT_SCRATCH_DIR", "").strip()
            if scratch:
                scratch_dir = Path(scratch)
                digest = hashlib.sha256(html_text.encode("utf-8")).hexdigest()[:6]
                candidate = scratch_dir / f"rsi-console-{digest}.html"
                nonce = 0
                while candidate.exists():
                    nonce += 1
                    digest = hashlib.sha256(
                        f"{len(html_text)}\0{time.time_ns()}\0{nonce}".encode("utf-8")
                    ).hexdigest()[:6]
                    candidate = scratch_dir / f"rsi-console-{digest}.html"
                out_path = candidate
            else:
                out_path = rsi_home / "learning" / "console.html"
        else:
            out_path = rsi_home / "learning" / "console.html"

        write_text(out_path, html_text)
        size_bytes = len(html_text.encode("utf-8"))
        orca_tag = (
            f'::orca-visual{{file="{out_path.name}" title="{title}"}}'
            if is_orca
            else None
        )
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": True,
                        "mode": "orca" if is_orca else "snapshot",
                        "out": str(out_path),
                        "sizeBytes": size_bytes,
                        "orcaVisualTag": orca_tag,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(f"[console] generated snapshot {out_path} ({size_bytes / 1024:.1f} KB)")
            if orca_tag:
                print(orca_tag)
        return 0

    if args.detach:
        _stop_existing_console_server(state_file)
        state_file.parent.mkdir(parents=True, exist_ok=True)
        child_cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--root",
            str(engine_root.resolve()),
            "--rsi-home",
            str(rsi_home.resolve()),
            "console",
            "--port",
            str(args.port),
            "--idle-timeout",
            str(args.idle_timeout),
            "--no-open",
            "--server-state-file",
            str(state_file),
        ]
        if args.home:
            child_cmd.extend(["--home", str(home_dir)])
        if project_dir is not None:
            child_cmd.extend(["--project", str(project_dir)])

        proc = _spawn_detached_console_process(child_cmd)
        ready_info: dict[str, Any] | None = None
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline:
            if state_file.is_file():
                try:
                    loaded = json.loads(read_text(state_file))
                except (OSError, ValueError):
                    loaded = {}
                p_num = int(loaded.get("port") or 0)
                if p_num > 0:
                    hc, hdata = _local_http_json(
                        f"http://127.0.0.1:{p_num}/api/health", timeout=0.6
                    )
                    if hc == 200 and hdata.get("ok"):
                        ready_info = loaded
                        break
            if proc.poll() is not None:
                break
            time.sleep(0.06)

        if ready_info is None:
            print("Error: detached console server failed to become ready.", file=sys.stderr)
            return 1

        url = str(ready_info["url"])
        if not args.no_open:
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001
                pass

        receipt = {
            "ok": True,
            "mode": "live",
            "detached": True,
            "pid": int(ready_info.get("pid") or proc.pid),
            "port": int(ready_info["port"]),
            "url": url,
            "rsiHome": str(rsi_home.resolve()),
            "engineRoot": str(engine_root.resolve()),
            "idleTimeoutSeconds": int(args.idle_timeout),
        }
        if args.json:
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
        else:
            print(f"[console] started detached server (pid={receipt['pid']}): {url}")
        return 0

    # Foreground server (or detached background child)
    if not getattr(args, "server_state_file", None):
        _stop_existing_console_server(state_file)
    httpd, ctx = create_console_http_server(
        engine_root,
        home_dir,
        rsi_home,
        project_dir=project_dir,
        port=args.port,
        idle_timeout=args.idle_timeout,
    )
    server_record = {
        "pid": os.getpid(),
        "port": ctx["port"],
        "token": ctx["token"],
        "url": ctx["url"],
        "engineRoot": str(engine_root.resolve()),
        "rsiHome": str(rsi_home.resolve()),
        "startedAt": dt.datetime.now().replace(microsecond=0).isoformat(),
    }
    _write_console_state_file(state_file, server_record)

    def _watchdog() -> None:
        while not ctx["shutdown_event"].is_set():
            if time.monotonic() - ctx["last_activity"] > ctx["idle_timeout"]:
                ctx["shutdown_event"].set()
                httpd.shutdown()
                return
            time.sleep(0.5)

    threading.Thread(target=_watchdog, daemon=True).start()

    if not args.no_open:
        try:
            webbrowser.open(ctx["url"])
        except Exception:  # noqa: BLE001
            pass

    if args.json:
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "live",
                    "detached": False,
                    "pid": os.getpid(),
                    "port": ctx["port"],
                    "url": ctx["url"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            flush=True,
        )
    else:
        print(
            f"[console] listening on {ctx['url']} (idle-timeout={ctx['idle_timeout']}s)",
            flush=True,
        )

    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        ctx["shutdown_event"].set()
        httpd.server_close()
        if state_file.is_file():
            try:
                cur = json.loads(read_text(state_file))
                if int(cur.get("pid") or -1) == os.getpid():
                    state_file.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass
    return 0


# ---------------------------------------------------------------------------
# Subcommand: init-fork
# ---------------------------------------------------------------------------


def cmd_init_fork(args: argparse.Namespace, repo_root: Path) -> int:
    if not args.yes:
        print(
            "init-fork will reset learning/observations.jsonl to a single starter row (OBS-0001),\n"
            "remove learning/ledger.local.jsonl if present, and re-render inbox.md + site/ledger-data.js.\n"
            "Re-run with --yes to confirm."
        )
        return 1

    starter = [
        {
            "id": "OBS-0001",
            "date": dt.date.today().isoformat(),
            "category": "协作与输出",
            "signal_type": "ritual",
            "scenario": "Fork 本仓库搭建个人 AgentRSI 经验库时的初始占位条目。",
            "action": "日常协作中将高信噪比纠偏与取舍通过 rsi.py add 记入个人空间，确认脱敏后通过 rsi.py promote 与 publish 沉淀。",
            "status": "confirmed",
            "status_label": STATUS_LABELS["confirmed"],
            "hit_count": 1,
            "promoted_to": None,
            "visibility": "public",
        }
    ]
    write_jsonl(repo_root / "learning" / "observations.jsonl", starter)
    local_ledger = repo_root / "learning" / "ledger.local.jsonl"
    if local_ledger.exists():
        local_ledger.unlink()
    render_engine_artifacts(repo_root)
    print("[init-fork] reset observations.jsonl -> OBS-0001 and re-rendered derived files.")
    return 0


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rsi.py",
        description="AgentRSI 2.2 — isolated personal RSI space (~/.agent-rsi), bootstrap, selftest, OpenUI sandbox & multi-agent sync CLI.",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Override read-only engine repository root (defaults to parent of scripts/).",
    )
    parser.add_argument(
        "--rsi-home",
        default=None,
        help="Override personal evolution space directory (defaults to $AGENT_RSI_HOME or <home>/.agent-rsi).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_boot = sub.add_parser(
        "bootstrap",
        help="Initialize isolated ~/.agent-rsi personal space and mount engine + personal extensions to agents.",
    )
    p_boot.add_argument(
        "--agents",
        default="auto",
        help="auto (detect installed), all, or comma-separated subset of agy,codex,claude,cursor.",
    )
    p_boot.add_argument("--home", default=None, help="Override user home directory.")
    p_boot.add_argument(
        "--dry-run", action="store_true", help="Preview changes without modifying filesystem."
    )

    p_boot.add_argument("--with-context-mode", action="store_true",
                        help="Install the optional local Context Mode Engine and trust its client hooks.")

    integration = sub.add_parser("integration", help="Install Context Mode or inspect local configuration.")
    actions = integration.add_subparsers(dest="action", required=True)
    install = actions.add_parser("install", help="Install official CLI if absent and apply setup --yes.")
    install.add_argument("name", choices=["context-mode"])
    install.add_argument("--dry-run", action="store_true")
    status = actions.add_parser("status", help="Show CLI and configuration hints without starting tools.")
    status.add_argument("--json", action="store_true")
    status.add_argument("--check", action="store_true", help="Run official doctor without interactive fixes.")
    for command in (install, status):
        command.add_argument("--home", help="Override home for passive status or preview only.")
        command.add_argument("--agents", default="auto", help="Targets for setup or doctor: auto, codex, claude.")

    p_self = sub.add_parser(
        "selftest",
        help="Run 6 non-destructive end-to-end verification checks on engine isolation, ledger, sandbox & mounts.",
    )
    p_self.add_argument("--home", default=None, help="Override user home directory.")
    p_self.add_argument("--json", action="store_true", help="Emit JSON report.")

    p_status = sub.add_parser(
        "status",
        help="Show personal space funnel, engine budgets & multi-agent sync status.",
    )
    p_status.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_status.add_argument("--home", default=None, help="Override user home directory for diagnostics.")

    p_cat = sub.add_parser(
        "catalog",
        help="Show 3-tier panoramic skill & rule catalog (Project > Personal ~/.agent-rsi > Official Engine).",
    )
    p_cat.add_argument(
        "--project",
        default=None,
        help="Target business project directory to inspect for Tier-1 project rules and skills.",
    )
    p_cat.add_argument("--home", default=None, help="Override user home directory.")
    p_cat.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_add = sub.add_parser(
        "add",
        help="Stage a new observation or bump hit_count in ~/.agent-rsi/learning/staged.jsonl.",
    )
    p_add.add_argument("--category", default=None, help="Observation category.")
    p_add.add_argument("--signal", choices=VALID_SIGNALS, default=None, help="High-SNR signal type.")
    p_add.add_argument("--scenario", default=None, help="Desensitized trigger scenario & evidence.")
    p_add.add_argument("--action", default=None, help="Actionable recommendation & scope.")
    p_add.add_argument("--target", default=None, help="Suggested destination (skill/rule/inbox/local).")
    p_add.add_argument("--private-ref", action="append", default=[], help="Local-only private reference (stripped on promote).")
    p_add.add_argument("--bump", default=None, help="Increment hit_count of an existing OBS-ID.")

    p_promote = sub.add_parser(
        "promote",
        help="Confirm/promote/archive a personal observation with leak check & render personal inbox.",
    )
    p_promote.add_argument("obs_id", help="Observation ID (e.g. OBS-20261211-04).")
    p_promote.add_argument(
        "--status",
        choices=("confirmed", "promoted", "local_only", "archived"),
        default=None,
        help="Target status.",
    )
    p_promote.add_argument("--promoted-to", default=None, help="Relative path where rule/skill landed.")

    p_render = sub.add_parser(
        "render",
        help="Render personal ~/.agent-rsi/learning/inbox.md (or engine repo artifacts with --engine).",
    )
    p_render.add_argument(
        "--engine",
        action="store_true",
        help="Maintainer mode: render engine learning/inbox.md, site/ledger-data.js & engine-catalog.md.",
    )

    p_rui = sub.add_parser(
        "render-ui",
        help="Compile a .oui OpenUI Lang file into a standalone interactive HTML sandbox.",
    )
    p_rui.add_argument("oui_path", help="Path to .oui file or template name in templates/openui/.")
    p_rui.add_argument("--out", default=None, help="Output HTML file path.")
    p_rui.add_argument("--title", default=None, help="Sandbox page title.")
    p_rui.add_argument("--orca", action="store_true", help="Write to $ORCA_CHAT_SCRATCH_DIR and print ::orca-visual tag.")

    p_dash = sub.add_parser(
        "dashboard",
        help="Generate personal triage dashboard HTML (default: ~/.agent-rsi/learning/dashboard.html).",
    )
    p_dash.add_argument("--out", default=None, help="Output HTML path.")
    p_dash.add_argument("--home", default=None, help="Override user home directory.")

    p_con = sub.add_parser(
        "console",
        help="Launch dual-mode local 127.0.0.1 visual control center or generate offline/Orca snapshot.",
    )
    p_con.add_argument("--project", default=None, help="Target business project directory for 3-tier skill inspection.")
    p_con.add_argument("--home", default=None, help="Override user home directory.")
    p_con.add_argument("--port", type=int, default=0, help="Loopback TCP port on 127.0.0.1 (0 assigns a free port).")
    p_con.add_argument("--no-open", action="store_true", help="Do not launch system default browser automatically.")
    p_con.add_argument("--detach", action="store_true", help="Run background self-terminating server and exit 0 with URL.")
    p_con.add_argument("--stop", action="store_true", help="Stop any running detached console server.")
    p_con.add_argument("--idle-timeout", type=int, default=1800, help="Auto-shutdown after N seconds of inactivity.")
    p_con.add_argument("--snapshot", action="store_true", help="Write standalone static HTML snapshot instead of starting server.")
    p_con.add_argument("--out", default=None, help="Output HTML path for --snapshot (default: ~/.agent-rsi/learning/console.html).")
    p_con.add_argument("--orca", action="store_true", help="Write snapshot to $ORCA_CHAT_SCRATCH_DIR and print ::orca-visual tag.")
    p_con.add_argument("--json", action="store_true", help="Emit structured JSON receipt.")
    p_con.add_argument("--server-state-file", default=None, help=argparse.SUPPRESS)

    p_pub = sub.add_parser(
        "publish",
        help="Maintainer mode: upstream a confirmed desensitized OBS-ID or personal skill into engine repo.",
    )
    p_pub.add_argument("target", help="Personal observation ID (OBS-...) or personal skill name.")
    p_pub.add_argument("--yes", action="store_true", help="Confirm writing to engine repository.")

    p_doc = sub.add_parser(
        "doctor",
        help="Audit engine workspace for leaks, tracked local files, budgets & render drift.",
    )
    p_doc.add_argument("--json", action="store_true", help="Emit JSON report.")

    p_sync = sub.add_parser(
        "sync",
        help="Live-link engine + personal skills and fenced rules across coding agents.",
    )
    p_sync.add_argument(
        "--agents",
        default="all",
        help="all, auto, or comma-separated subset of agy,codex,claude,cursor.",
    )
    p_sync.add_argument("--home", default=None, help="Override user home directory.")
    p_sync.add_argument("--dry-run", action="store_true", help="Preview changes without modifying filesystem.")

    p_upd = sub.add_parser(
        "update",
        help="Atomically fast-forward read-only engine, sync/prune multi-agent mounts, and run selftest.",
    )
    p_upd.add_argument(
        "--agents",
        default="auto",
        help="auto (union of detected + configured), all, or comma-separated subset of agy,codex,claude,cursor.",
    )
    p_upd.add_argument("--home", default=None, help="Override user home directory.")
    p_upd.add_argument(
        "--skip-pull",
        action="store_true",
        help="Skip `git pull --ff-only` and only refresh personal space, mounts, pruning, and selftest.",
    )
    p_upd.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview git pull and sync/prune actions without modifying filesystem.",
    )
    p_upd.add_argument("--json", action="store_true", help="Emit JSON report.")

    p_fork = sub.add_parser("init-fork", help="Reset author observations for a clean forked personal RSI repo.")
    p_fork.add_argument("--yes", action="store_true", help="Confirm resetting observations.jsonl.")

    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    engine_root = Path(args.root).resolve() if args.root else default_repo_root()
    home_dir = resolve_home_dir(args)
    rsi_home = resolve_rsi_home(args, home_dir=home_dir)

    if args.command == "integration":
        return cmd_integration(args, home_dir, rsi_home)
    if args.command == "bootstrap":
        return cmd_bootstrap(args, engine_root, rsi_home)
    if args.command == "selftest":
        return cmd_selftest(args, engine_root, rsi_home)
    if args.command == "status":
        return cmd_status(args, engine_root, rsi_home)
    if args.command == "catalog":
        return cmd_catalog(args, engine_root, rsi_home)
    if args.command == "add":
        return cmd_add(args, engine_root, rsi_home)
    if args.command == "promote":
        return cmd_promote(args, engine_root, rsi_home)
    if args.command == "render":
        if args.engine:
            res = render_engine_artifacts(engine_root)
            print(
                f"[render --engine] {res['count']} observations -> "
                f"learning/inbox.md, site/ledger-data.js & {ENGINE_CATALOG_REL}"
            )
            return 0
        err_msg = validate_rsi_home(engine_root, rsi_home)
        if err_msg:
            print(f"Error: {err_msg}", file=sys.stderr)
            return 2
        res = render_personal_inbox(rsi_home)
        print(f"[render] {res['count']} personal observations -> {res['inbox']}")
        return 0
    if args.command == "render-ui":
        return cmd_render_ui(args, engine_root, rsi_home)
    if args.command == "dashboard":
        return cmd_dashboard(args, engine_root, rsi_home)
    if args.command == "console":
        return cmd_console(args, engine_root, rsi_home)
    if args.command == "publish":
        return cmd_publish(args, engine_root, rsi_home)
    if args.command == "doctor":
        return cmd_doctor(args, engine_root)
    if args.command == "sync":
        return cmd_sync(args, engine_root, rsi_home)
    if args.command == "update":
        return cmd_update(args, engine_root, rsi_home)
    if args.command == "init-fork":
        return cmd_init_fork(args, engine_root)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
