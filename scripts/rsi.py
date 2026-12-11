#!/usr/bin/env python3
"""AgentRSI (Agent Toolbox 2.0) cross-platform CLI.

Stdlib-only Python 3.10+ tooling for dual-layer RSI experience ledgers,
privacy/budget auditing, zero-backend OpenUI sandbox rendering, local triage
dashboards, and canonical multi-agent synchronization.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import time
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

VALID_SIGNALS: tuple[str, ...] = ("correction", "decision", "blindspot", "ritual")
RULE_BYTE_LIMIT = 24_000
SKILL_SOFT_LINE_LIMIT = 120
SKILL_HARD_LINE_LIMIT = 150
STALE_DAYS = 30

FENCE_BEGIN = "<!-- agent-toolbox:begin -->"
FENCE_END = "<!-- agent-toolbox:end -->"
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
    "rsi-steward",
    "openui-workbench",
    "jira-issue-delivery",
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
    if os.name == "nt" and link_path.is_dir() and not link_path.is_symlink():
        os.rmdir(link_path)
    else:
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


def collect_skills(
    repo_root: Path, observations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    skills_dir = repo_root / "skills"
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
        found[child.name] = {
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

    ordered: list[dict[str, Any]] = []
    for name in PREFERRED_SKILL_ORDER:
        if name in found:
            ordered.append(found.pop(name))
    for name in sorted(found):
        ordered.append(found[name])
    return ordered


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


def build_inbox_markdown(observations: list[dict[str, Any]]) -> str:
    header = [
        "# 经验收件箱",
        "",
        "本文件随 Agent 百宝箱公开。记录可复用、可公开的观察摘要。记录规则见[经验沉淀说明](README.md)。",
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
        "version": "2.0.0",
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
        "// Auto-generated by `python scripts/rsi.py render` — DO NOT EDIT MANUALLY.\n"
        f"window.AGENT_RSI_DATA = {serialized};\n"
    )


def render_artifacts(repo_root: Path) -> dict[str, Any]:
    obs_path = repo_root / "learning" / "observations.jsonl"
    observations = read_jsonl(obs_path)
    for idx, obs in enumerate(observations, start=1):
        validate_observation(obs, idx)

    inbox_md = build_inbox_markdown(observations)
    ledger_js = build_ledger_data_js(repo_root, observations)

    inbox_path = repo_root / "learning" / "inbox.md"
    site_js_path = repo_root / "site" / "ledger-data.js"
    write_text(inbox_path, inbox_md)
    write_text(site_js_path, ledger_js)
    return {
        "count": len(observations),
        "inbox": str(inbox_path),
        "siteData": str(site_js_path),
    }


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


def cmd_add(args: argparse.Namespace, repo_root: Path) -> int:
    local_path = repo_root / "learning" / "ledger.local.jsonl"
    public_path = repo_root / "learning" / "observations.jsonl"
    local_rows = read_jsonl(local_path)
    public_rows = read_jsonl(public_path)
    today_str = dt.date.today().isoformat()

    if args.bump:
        target_id = args.bump.strip()
        for row in local_rows:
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
                write_jsonl(local_path, local_rows)
                print(
                    f"[add --bump] {target_id} hit_count={row['hit_count']} "
                    f"status={row['status']} ({local_path.name})"
                )
                return 0
        for row in public_rows:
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
                local_rows.append(staged)
                write_jsonl(local_path, local_rows)
                print(
                    f"[add --bump] {target_id} staged locally with hit_count={staged['hit_count']}"
                )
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

    obs_id = next_observation_id(dt.date.today(), local_rows + public_rows)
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

    local_rows.append(entry)
    write_jsonl(local_path, local_rows)
    print(f"[add] staged {obs_id} -> learning/ledger.local.jsonl")
    return 0


def cmd_promote(args: argparse.Namespace, repo_root: Path) -> int:
    local_path = repo_root / "learning" / "ledger.local.jsonl"
    public_path = repo_root / "learning" / "observations.jsonl"
    local_rows = read_jsonl(local_path)
    public_rows = read_jsonl(public_path)

    obs_id = args.obs_id.strip()
    target_status = args.status or ("promoted" if args.promoted_to else "confirmed")
    promoted_to = args.promoted_to.strip() if args.promoted_to else None

    local_match = next((r for r in local_rows if r.get("id") == obs_id), None)
    public_match = next((r for r in public_rows if r.get("id") == obs_id), None)
    source = local_match or public_match
    if source is None:
        print(f"Error: observation '{obs_id}' not found in local or public ledger.", file=sys.stderr)
        return 1

    if target_status in ("confirmed", "promoted"):
        leaks = scan_text_for_leaks(str(source.get("scenario", "")), f"{obs_id}:scenario")
        leaks += scan_text_for_leaks(str(source.get("action", "")), f"{obs_id}:action")
        if leaks:
            print(
                f"Error: refused to promote {obs_id} into public ledger due to potential leak(s):",
                file=sys.stderr,
            )
            for item in leaks:
                print(f"  - [{item['kind']}] {item['message']}", file=sys.stderr)
            return 1

        public_entry: dict[str, Any] = {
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
        if public_match is not None:
            idx = public_rows.index(public_match)
            public_rows[idx] = public_entry
        else:
            public_rows.append(public_entry)
        write_jsonl(public_path, public_rows)

        if local_match is not None:
            local_match["status"] = target_status
            local_match["status_label"] = STATUS_LABELS[target_status]
            local_match["promoted_to"] = public_entry["promoted_to"]
            write_jsonl(local_path, local_rows)

        render_artifacts(repo_root)
        print(
            f"[promote] {obs_id} -> {target_status}"
            + (f" ({public_entry['promoted_to']})" if public_entry["promoted_to"] else "")
            + " & rendered inbox.md + site/ledger-data.js"
        )
        return 0

    # local_only or archived
    if local_match is not None:
        local_match["status"] = target_status
        local_match["status_label"] = STATUS_LABELS[target_status]
        write_jsonl(local_path, local_rows)
        print(f"[promote] {obs_id} updated locally -> {target_status}")
        return 0

    if public_match is not None and target_status == "archived":
        public_match["status"] = "archived"
        public_match["status_label"] = STATUS_LABELS["archived"]
        write_jsonl(public_path, public_rows)
        render_artifacts(repo_root)
        print(f"[promote] {obs_id} archived in public ledger & re-rendered")
        return 0

    print(
        f"Error: cannot set public-only observation '{obs_id}' to '{target_status}'.",
        file=sys.stderr,
    )
    return 1


# ---------------------------------------------------------------------------
# Subcommand: status (Ledger + Budgets + Multi-Agent Diagnostics)
# ---------------------------------------------------------------------------


def diagnose_agents(repo_root: Path, home_dir: Path) -> dict[str, Any]:
    skill_names = [
        p.name
        for p in sorted((repo_root / "skills").iterdir())
        if p.is_dir() and (p / "SKILL.md").exists()
    ] if (repo_root / "skills").exists() else []

    def check_skill_dir(base_dir: Path) -> dict[str, Any]:
        linked: list[str] = []
        missing: list[str] = []
        split_brain: list[dict[str, str]] = []
        non_link_conflicts: list[str] = []
        for sname in skill_names:
            expected = repo_root / "skills" / sname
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
    agy_plugin = home_dir / ".gemini" / "config" / "plugins" / "agent-toolbox"
    agy_cfg_path = home_dir / ".gemini" / "config" / "config.json"
    agy_enabled = False
    if agy_cfg_path.exists():
        try:
            cfg = json.loads(read_text(agy_cfg_path))
            agy_enabled = bool(
                isinstance(cfg.get("plugins"), dict)
                and isinstance(cfg["plugins"].get("agent-toolbox"), dict)
                and cfg["plugins"]["agent-toolbox"].get("enabled")
            )
        except (ValueError, OSError):
            agy_enabled = False
    agy_linked = is_link_or_junction(agy_plugin) and same_resolved_path(
        agy_plugin, repo_root
    )
    agy_legacy_skills = check_skill_dir(home_dir / ".gemini" / "config" / "skills")
    codex_skills = check_skill_dir(home_dir / ".agents" / "skills")
    agy_split = list(agy_legacy_skills["splitBrain"]) + list(codex_skills["splitBrain"])
    if agy_linked and agy_enabled and not agy_split:
        agy_state = "installed"
    elif agy_split:
        agy_state = "split_brain"
    elif agy_linked or agy_enabled:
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
    elif not codex_skills["missing"] and not codex_skills["nonLinkConflicts"] and codex_rules_synced:
        codex_state = "installed"
    elif codex_skills["linked"] or codex_rules_synced:
        codex_state = "partial"
    else:
        codex_state = "not_installed"

    # Claude Code
    claude_skills = check_skill_dir(home_dir / ".claude" / "skills")
    claude_md = home_dir / ".claude" / "CLAUDE.md"
    claude_rules_synced = (
        claude_md.exists()
        and FENCE_BEGIN in read_text(claude_md)
        and FENCE_END in read_text(claude_md)
    )
    if claude_skills["splitBrain"]:
        claude_state = "split_brain"
    elif not claude_skills["missing"] and not claude_skills["nonLinkConflicts"] and claude_rules_synced:
        claude_state = "installed"
    elif claude_skills["linked"] or claude_rules_synced:
        claude_state = "partial"
    else:
        claude_state = "not_installed"

    # Cursor
    cursor_plugin = home_dir / ".cursor" / "plugins" / "local" / "agent-toolbox"
    cursor_linked = is_link_or_junction(cursor_plugin) and same_resolved_path(
        cursor_plugin, repo_root
    )
    cursor_split = is_link_or_junction(cursor_plugin) and not cursor_linked
    if cursor_split:
        cursor_state = "split_brain"
    elif cursor_linked:
        cursor_state = "installed"
    else:
        cursor_state = "not_installed"

    return {
        "agy": {
            "state": agy_state,
            "pluginLinked": agy_linked,
            "configEnabled": agy_enabled,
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
            "cursorDirExists": (home_dir / ".cursor").exists(),
        },
    }


def build_status_report(repo_root: Path, home_dir: Path) -> dict[str, Any]:
    public_rows = read_jsonl(repo_root / "learning" / "observations.jsonl")
    local_rows = read_jsonl(repo_root / "learning" / "ledger.local.jsonl")
    skills = collect_skills(repo_root, public_rows)
    rules = collect_rules(repo_root, public_rows)

    public_by_status: dict[str, int] = {}
    promoted_lineage = 0
    for row in public_rows:
        st = str(row.get("status", "observed"))
        public_by_status[st] = public_by_status.get(st, 0) + 1
        if row.get("promoted_to"):
            promoted_lineage += 1

    today = dt.date.today()
    local_observed = 0
    local_recurring = 0
    local_stale_30d = 0
    local_pending = 0
    for row in local_rows:
        st = str(row.get("status", "observed"))
        hits = int(row.get("hit_count", 1))
        if st == "observed":
            local_observed += 1
            local_pending += 1
        elif st == "recurring" or (st in ("observed", "recurring") and hits >= 2):
            local_recurring += 1
            local_pending += 1
        date_str = str(row.get("last_seen") or row.get("date") or "")
        try:
            d = dt.date.fromisoformat(date_str)
            if (today - d).days > STALE_DAYS and hits <= 1 and st in ("observed",):
                local_stale_30d += 1
        except ValueError:
            pass

    total_pub = len(public_rows)
    return {
        "repoRoot": str(repo_root),
        "publicLedger": {
            "total": total_pub,
            "byStatus": public_by_status,
            "promotedWithLineage": promoted_lineage,
            "lineageRatio": round(promoted_lineage / total_pub, 3) if total_pub else 0.0,
        },
        "localFunnel": {
            "total": len(local_rows),
            "pending": local_pending,
            "observed": local_observed,
            "recurring": local_recurring,
            "staleOver30d": local_stale_30d,
            "reviewRecommended": local_pending >= 5 or local_recurring > 0,
        },
        "rules": rules,
        "skills": skills,
        "agents": diagnose_agents(repo_root, home_dir),
    }


def cmd_status(args: argparse.Namespace, repo_root: Path) -> int:
    home_dir = Path(args.home).expanduser().resolve() if args.home else Path.home()
    report = build_status_report(repo_root, home_dir)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    pub = report["publicLedger"]
    loc = report["localFunnel"]
    print("=== AgentRSI Status ===")
    print(
        f"Public Ledger : {pub['total']} entries | lineage={pub['promotedWithLineage']} "
        f"({pub['lineageRatio'] * 100:.1f}%) | breakdown={pub['byStatus']}"
    )
    print(
        f"Local Funnel  : total={loc['total']} | pending={loc['pending']} "
        f"(observed={loc['observed']}, recurring={loc['recurring']}, stale>30d={loc['staleOver30d']})"
    )
    print("\nRules Budget (cap 24,000 bytes):")
    for r in report["rules"]:
        print(
            f"  - {r['path']}: {r['lines']} lines, {r['bytes']} bytes [{r['status'].upper()}] "
            f"(lineage={r['promotedCount']})"
        )
    print("\nSkills Budget (soft <=120 lines, hard <=150 lines):")
    for s in report["skills"]:
        print(
            f"  - {s['id']}: {s['lines']} lines, {s['bytes']} bytes [{s['status'].upper()}] "
            f"(refs={len(s['references'])}, lineage={s['promotedCount']})"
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

    # 7. Drift check (inbox.md & site/ledger-data.js)
    if obs_path.exists() and not any(e["kind"] == "ledger_schema" for e in errors):
        expected_inbox = build_inbox_markdown(observations)
        inbox_path = repo_root / "learning" / "inbox.md"
        if not inbox_path.exists() or read_text(inbox_path) != expected_inbox:
            errors.append(
                {
                    "kind": "render_drift",
                    "file": "learning/inbox.md",
                    "message": "learning/inbox.md 与 observations.jsonl 不一致，请运行 python scripts/rsi.py render",
                }
            )

        expected_js = build_ledger_data_js(repo_root, observations)
        site_js_path = repo_root / "site" / "ledger-data.js"
        if not site_js_path.exists() or read_text(site_js_path) != expected_js:
            errors.append(
                {
                    "kind": "render_drift",
                    "file": "site/ledger-data.js",
                    "message": "site/ledger-data.js 与 observations.jsonl 不一致，请运行 python scripts/rsi.py render",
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


def build_fenced_rules_block(repo_root: Path) -> str:
    rules_file = repo_root / "rules" / "AGENTS.md"
    if not rules_file.exists():
        raise FileNotFoundError(f"Missing {rules_file}")
    _, body = parse_frontmatter(read_text(rules_file))
    parts = [
        FENCE_BEGIN,
        f"> AgentRSI 工具箱同源路径：`{repo_root.resolve()}`",
        "",
        body.strip(),
    ]
    rules_dir = repo_root / "rules"
    for local_rule in sorted(rules_dir.glob("*.local.md")):
        local_text = read_text(local_rule).strip()
        if local_text:
            parts.extend(["", f"<!-- local-overlay: {local_rule.name} -->", local_text])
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


def run_sync(
    repo_root: Path,
    home_dir: Path,
    agents: list[str],
    dry_run: bool,
) -> dict[str, Any]:
    canonical_root = repo_root.resolve()
    fenced_block = build_fenced_rules_block(canonical_root)
    skill_dirs = [
        p
        for p in sorted((canonical_root / "skills").iterdir())
        if p.is_dir() and (p / "SKILL.md").exists()
    ]

    actions: list[str] = []
    warnings: list[str] = []
    explicit_all = agents == ["all"]
    selected = ["agy", "codex", "claude", "cursor"] if explicit_all else agents

    if "agy" in selected:
        agy_plugin = home_dir / ".gemini" / "config" / "plugins" / "agent-toolbox"
        sync_dir_link(agy_plugin, canonical_root, dry_run, actions, warnings)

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
            plugins_map["agent-toolbox"] = {"enabled": True}
            cfg["plugins"] = plugins_map
            after = json.dumps(cfg, sort_keys=True)
            if before == after and cfg_path.exists():
                actions.append(f"ok config: {cfg_path}")
            else:
                actions.append(
                    f"{'[dry-run] ' if dry_run else ''}enable plugin in {cfg_path}"
                )
                if not dry_run:
                    write_text(
                        cfg_path,
                        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
                    )

        # Split-brain audit for legacy skill mounts
        for legacy_root in (
            home_dir / ".gemini" / "config" / "skills",
            home_dir / ".agents" / "skills",
        ):
            if not legacy_root.exists():
                continue
            for sdir in skill_dirs:
                legacy_link = legacy_root / sdir.name
                if is_link_or_junction(legacy_link) and not same_resolved_path(
                    legacy_link, sdir
                ):
                    warnings.append(
                        f"split-brain detected: {legacy_link} -> "
                        f"{resolve_link_target(legacy_link)} (canonical: {sdir})"
                    )

    if "codex" in selected:
        codex_skills_dir = home_dir / ".agents" / "skills"
        for sdir in skill_dirs:
            sync_dir_link(
                codex_skills_dir / sdir.name, sdir, dry_run, actions, warnings
            )
        sync_markdown_file(
            home_dir / ".codex" / "AGENTS.md", fenced_block, dry_run, actions
        )

    if "claude" in selected:
        claude_skills_dir = home_dir / ".claude" / "skills"
        for sdir in skill_dirs:
            sync_dir_link(
                claude_skills_dir / sdir.name, sdir, dry_run, actions, warnings
            )
        sync_markdown_file(
            home_dir / ".claude" / "CLAUDE.md", fenced_block, dry_run, actions
        )

    if "cursor" in selected:
        cursor_root = home_dir / ".cursor"
        if cursor_root.exists() or not explicit_all:
            cursor_plugin = cursor_root / "plugins" / "local" / "agent-toolbox"
            sync_dir_link(cursor_plugin, canonical_root, dry_run, actions, warnings)
        else:
            actions.append(
                "skip cursor: ~/.cursor not detected (pass --agents cursor to force)"
            )

    return {
        "dryRun": dry_run,
        "home": str(home_dir),
        "agents": selected,
        "actions": actions,
        "warnings": warnings,
    }


def cmd_sync(args: argparse.Namespace, repo_root: Path) -> int:
    raw_agents = [a.strip().lower() for a in args.agents.split(",") if a.strip()]
    valid = {"all", "agy", "codex", "claude", "cursor"}
    invalid = [a for a in raw_agents if a not in valid]
    if invalid:
        print(f"Error: unsupported agent(s): {', '.join(invalid)}", file=sys.stderr)
        return 2
    home_dir = Path(args.home).expanduser().resolve() if args.home else Path.home()
    res = run_sync(repo_root, home_dir, raw_agents, args.dry_run)
    print(f"=== AgentRSI Sync {'(DRY-RUN) ' if res['dryRun'] else ''}===")
    for act in res["actions"]:
        print(f"  * {act}")
    for warn in res["warnings"]:
        print(f"  [WARN] {warn}")
    return 0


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


def cmd_render_ui(args: argparse.Namespace, repo_root: Path) -> int:
    oui_path = Path(args.oui_path)
    if not oui_path.is_absolute():
        oui_path = (Path.cwd() / oui_path).resolve()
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
            out_path = repo_root / "learning" / f"{oui_path.stem}.local.html"
    else:
        out_path = repo_root / "learning" / f"{oui_path.stem}.local.html"

    write_text(out_path, html_text)
    size_kb = len(html_text.encode("utf-8")) / 1024
    print(f"[render-ui] generated {out_path} ({size_kb:.1f} KB)")
    if args.orca:
        safe_tag_title = title.replace('"', "'")
        print(f'::orca-visual{{file="{out_path.name}" title="{safe_tag_title}"}}')
    return 0


# ---------------------------------------------------------------------------
# Subcommand: dashboard (Local Interactive Triage Board)
# ---------------------------------------------------------------------------


def build_dashboard_html(repo_root: Path) -> str:
    public_rows = read_jsonl(repo_root / "learning" / "observations.jsonl")
    local_rows = read_jsonl(repo_root / "learning" / "ledger.local.jsonl")
    status = build_status_report(repo_root, Path.home())
    payload = {
        "generatedAt": dt.date.today().isoformat(),
        "publicLedger": status["publicLedger"],
        "localFunnel": status["localFunnel"],
        "rules": status["rules"],
        "skills": status["skills"],
        "localCandidates": local_rows,
        "publicObservations": public_rows,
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
<title>AgentRSI Local Triage Dashboard</title>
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
    <h2>1. 本地待确认候选（ledger.local.jsonl）批量裁决</h2>
    <div id="candidates"></div>
    <pre id="batch-cmd"></pre>
    <div><button id="copy-btn" class="btn" type="button">复制批量命令与聊天回执</button></div>
  </section>
  <section class="panel">
    <h2>2. 技能预算与血缘健康</h2>
    <div id="skills"></div>
  </section>
  <section class="panel">
    <h2>3. 公开脱敏台账（observations.jsonl）</h2>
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
  document.getElementById("meta").textContent = `generated ${{data.generatedAt}} · public ${{data.publicLedger.total}} · local ${{data.localFunnel.total}}`;

  const kpis = [
    ["公开观察总数", data.publicLedger.total],
    ["已记录血缘", `${{data.publicLedger.promotedWithLineage}} (${{Math.round(data.publicLedger.lineageRatio * 100)}}%)`],
    ["本地待确认", data.localFunnel.pending],
    ["重复观察 (>=2)", data.localFunnel.recurring],
    ["超 30 天单次", data.localFunnel.staleOver30d],
    ["内置技能数", data.skills.length],
  ];
  document.getElementById("kpis").innerHTML = kpis.map(([l, v]) =>
    `<div class="kpi"><div class="lbl">${{esc(l)}}</div><div class="val">${{esc(v)}}</div></div>`
  ).join("");

  const cands = data.localCandidates.filter((c) => ["observed", "recurring"].includes(c.status));
  const candEl = document.getElementById("candidates");
  const cmdEl = document.getElementById("batch-cmd");
  const choices = cands.map((c, idx) => ({{
    index: idx + 1, id: c.id, checked: c.hit_count >= 2, dest: "confirmed"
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
      : "# 当前没有选中的本地待复盘候选。";
  }}

  if (!cands.length) {{
    candEl.innerHTML = `<div class="meta">当前本地账本为空或已全部裁决。使用 python scripts/rsi.py add 记录新候选。</div>`;
  }} else {{
    candEl.innerHTML = "";
    cands.forEach((c, idx) => {{
      const box = document.createElement("div");
      box.className = "cand";
      box.innerHTML = `
        <div class="cand-top">
          <label><input type="checkbox" ${{choices[idx].checked ? "checked" : ""}} /> <strong>#${{idx + 1}} ${{esc(c.id)}}</strong> · ${{esc(c.category)}}</label>
          <span><span class="tag">${{esc(c.signal_type)}}</span> <span class="tag">hit=${{esc(c.hit_count)}}</span></span>
        </div>
        <div>${{esc(c.scenario)}}</div>
        <div class="meta">建议：${{esc(c.action)}}</div>
        <div>去向：<select>
          <option value="confirmed">公开账本（observations.jsonl）</option>
          <option value="rules/AGENTS.md">公共规则（rules/AGENTS.md）</option>
          <option value="skills/jira-issue-delivery/SKILL.md">Skill · jira-issue-delivery</option>
          <option value="skills/rsi-steward/SKILL.md">Skill · rsi-steward</option>
          <option value="skills/openui-workbench/SKILL.md">Skill · openui-workbench</option>
          <option value="local_only">仅本地保留（local_only）</option>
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

  document.getElementById("skills").innerHTML = `<table><thead><tr><th>Skill</th><th>行数 / 120 预算</th><th>状态</th><th>血缘沉淀数</th></tr></thead><tbody>` +
    data.skills.map((s) => `<tr><td><code>${{esc(s.id)}}</code></td><td>${{esc(s.lines)}} / ${{esc(s.softLimit)}}</td><td>${{esc(String(s.status || "").toUpperCase())}}</td><td>${{esc(s.promotedCount)}}</td></tr>`).join("") +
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


def cmd_dashboard(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = (
        Path(args.out).resolve()
        if args.out
        else repo_root / "learning" / "dashboard.local.html"
    )
    html_text = build_dashboard_html(repo_root)
    write_text(out_path, html_text)
    print(f"[dashboard] generated {out_path}")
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
            "action": "日常协作中将高信噪比纠偏与取舍通过 rsi.py add 记入本地账本，确认脱敏后通过 rsi.py promote 沉淀到此公开台账。",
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
    render_artifacts(repo_root)
    print("[init-fork] reset observations.jsonl -> OBS-0001 and re-rendered derived files.")
    return 0


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rsi.py",
        description="AgentRSI (Agent Toolbox 2.0) — personal RSI ledger, doctor, OpenUI sandbox & multi-agent sync CLI.",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Override repository root (defaults to parent of scripts/).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show ledger funnel, budget health & multi-agent sync status.")
    p_status.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_status.add_argument("--home", default=None, help="Override user home directory for diagnostics.")

    p_add = sub.add_parser("add", help="Stage a new observation or bump hit_count in learning/ledger.local.jsonl.")
    p_add.add_argument("--category", default=None, help="Observation category.")
    p_add.add_argument("--signal", choices=VALID_SIGNALS, default=None, help="High-SNR signal type.")
    p_add.add_argument("--scenario", default=None, help="Desensitized trigger scenario & evidence.")
    p_add.add_argument("--action", default=None, help="Actionable recommendation & scope.")
    p_add.add_argument("--target", default=None, help="Suggested destination (skill/rule/inbox/local).")
    p_add.add_argument("--private-ref", action="append", default=[], help="Local-only private reference (stripped on promote).")
    p_add.add_argument("--bump", default=None, help="Increment hit_count of an existing OBS-ID.")

    p_promote = sub.add_parser("promote", help="Confirm/promote/archive an observation with leak check & render.")
    p_promote.add_argument("obs_id", help="Observation ID (e.g. OBS-20261211-04).")
    p_promote.add_argument(
        "--status",
        choices=("confirmed", "promoted", "local_only", "archived"),
        default=None,
        help="Target status.",
    )
    p_promote.add_argument("--promoted-to", default=None, help="Relative repo path where rule/skill landed.")

    sub.add_parser("render", help="Deterministically render learning/inbox.md and site/ledger-data.js.")

    p_rui = sub.add_parser("render-ui", help="Compile a .oui OpenUI Lang file into a standalone interactive HTML sandbox.")
    p_rui.add_argument("oui_path", help="Path to .oui OpenUI Lang source file.")
    p_rui.add_argument("--out", default=None, help="Output HTML file path.")
    p_rui.add_argument("--title", default=None, help="Sandbox page title.")
    p_rui.add_argument("--orca", action="store_true", help="Write to $ORCA_CHAT_SCRATCH_DIR and print ::orca-visual tag.")

    p_dash = sub.add_parser("dashboard", help="Generate gitignored local triage dashboard HTML.")
    p_dash.add_argument("--out", default=None, help="Output HTML path (default: learning/dashboard.local.html).")

    p_doc = sub.add_parser("doctor", help="Audit workspace for leaks, tracked local files, budgets & render drift.")
    p_doc.add_argument("--json", action="store_true", help="Emit JSON report.")

    p_sync = sub.add_parser("sync", help="Live-link canonical skills/plugins and fenced rules across coding agents.")
    p_sync.add_argument("--agents", default="all", help="all or comma-separated subset of agy,codex,claude,cursor.")
    p_sync.add_argument("--home", default=None, help="Override user home directory.")
    p_sync.add_argument("--dry-run", action="store_true", help="Preview changes without modifying filesystem.")

    p_fork = sub.add_parser("init-fork", help="Reset author observations for a clean forked personal RSI repo.")
    p_fork.add_argument("--yes", action="store_true", help="Confirm resetting observations.jsonl.")

    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve() if args.root else default_repo_root()

    if args.command == "status":
        return cmd_status(args, repo_root)
    if args.command == "add":
        return cmd_add(args, repo_root)
    if args.command == "promote":
        return cmd_promote(args, repo_root)
    if args.command == "render":
        res = render_artifacts(repo_root)
        print(
            f"[render] {res['count']} observations -> learning/inbox.md & site/ledger-data.js"
        )
        return 0
    if args.command == "render-ui":
        return cmd_render_ui(args, repo_root)
    if args.command == "dashboard":
        return cmd_dashboard(args, repo_root)
    if args.command == "doctor":
        return cmd_doctor(args, repo_root)
    if args.command == "sync":
        return cmd_sync(args, repo_root)
    if args.command == "init-fork":
        return cmd_init_fork(args, repo_root)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
