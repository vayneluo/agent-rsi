"""Unit tests for scripts/rsi.py (AgentRSI 2.2 CLI & Site Integrity)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import rsi  # noqa: E402


def run_cli(argv: list[str], env_override: dict[str, str] | None = None) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    old_env: dict[str, str | None] = {}
    if env_override:
        for k, v in env_override.items():
            old_env[k] = os.environ.get(k)
            os.environ[k] = v
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = rsi.main(argv)
    finally:
        if env_override:
            for k, old_v in old_env.items():
                if old_v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old_v
    return code, stdout.getvalue(), stderr.getvalue()


def clone_repo_subset(dest: Path, include_scripts: bool = False) -> Path:
    """Create a hermetic copy of repo files needed by rsi.py without .git."""
    folders = ("rules", "learning", "skills", "templates", "site") + (
        ("scripts",) if include_scripts else ()
    )
    for folder in folders:
        src = REPO_ROOT / folder
        if src.exists():
            shutil.copytree(
                src,
                dest / folder,
                ignore=shutil.ignore_patterns("*.local.*", "__pycache__", "*.pyc"),
            )
    for fname in ("AGENTS.md", "README.md", "INSTALL.md", ".gitignore"):
        src_file = REPO_ROOT / fname
        if src_file.exists():
            shutil.copy2(src_file, dest / fname)
    return dest


def _rmtree_readonly(path: Path) -> None:
    def _handle_err(func: object, p: str, _exc: object) -> None:
        os.chmod(p, stat.S_IWRITE)
        if callable(func):
            func(p)

    if path.exists():
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=_handle_err)
        else:
            shutil.rmtree(path, onerror=_handle_err)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(cwd),
            "-c",
            "user.name=AgentRSI Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.autocrlf=false",
            *args,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed (rc={proc.returncode}):\n"
            f"stdout={proc.stdout}\nstderr={proc.stderr}"
        )
    return proc


def snapshot_tree(root: Path) -> dict[str, str]:
    """Return {posix_relpath: sha256} for every file under root."""
    snap: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(root).as_posix()
            snap[rel] = hashlib.sha256(fpath.read_bytes()).hexdigest()
    return snap


class TestContextMode(unittest.TestCase):
    def test_terminal_upgrade_requires_explicit_consent(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True

        with tempfile.TemporaryDirectory() as td, mock.patch("rsi.run_context_mode", return_value=0) as install:
            home = Path(td) / "home"
            root = clone_repo_subset(Path(td) / "engine", include_scripts=True)
            args = ["--root", str(root), "--rsi-home", str(home / ".agent-rsi"),
                    "update", "--skip-pull", "--agents", "codex", "--home", str(home)]
            for choice in ("", "n", "y"):
                rsi.write_text(home / ".agent-rsi/config.json", '{"version":"2.1.0"}')
                with mock.patch.object(Path, "home", return_value=home), \
                        mock.patch.dict(os.environ, {"CODEX_HOME": str(home / ".codex")}), \
                        mock.patch("sys.stdin", Terminal(choice + "\n")), \
                        contextlib.redirect_stdout(Terminal()) as out:
                    self.assertEqual(rsi.main(args), 0)
                    self.assertIn("[y/N]", out.getvalue())
                if choice != "y":
                    install.assert_not_called()
            install.assert_called_once_with("install", home, ["codex"])

    def test_upgrade_offer_once_and_only_for_unconfigured_targets(self):
        with tempfile.TemporaryDirectory() as td, mock.patch("rsi.run_context_mode") as install:
            home = Path(td) / "home"
            root = clone_repo_subset(Path(td) / "engine", include_scripts=True)
            base = ["--root", str(root), "--rsi-home", str(home / ".agent-rsi")]
            opts = ["--home", str(home), "--agents", "codex,claude"]
            self.assertEqual(run_cli([*base, "bootstrap", *opts])[0], 0)
            cfg = home / ".agent-rsi/config.json"
            rsi.write_text(cfg, json.dumps({**json.loads(rsi.read_text(cfg)), "version": "2.1.0"}))
            rsi.write_text(home / ".codex/config.toml", "[mcp_servers.context-mode]\n")
            update = [*base, "update", "--skip-pull", "--json", *opts]
            self.assertEqual(run_cli([*update, "--dry-run"])[0], 0)
            self.assertEqual(json.loads(rsi.read_text(cfg))["version"], "2.1.0")
            with mock.patch("rsi.run_selftest", return_value={"ok": False}):
                failed, failed_out, _ = run_cli(update)
                self.assertEqual(failed, 1)
                self.assertIsNone(json.loads(failed_out)["contextModeOffer"])
            self.assertEqual(json.loads(rsi.read_text(cfg))["version"], "2.1.0")
            code, out, err = run_cli(update)
            self.assertEqual(code, 0, err)
            offer = json.loads(out)["contextModeOffer"]
            self.assertEqual(offer["agents"], ["claude"])
            self.assertIn("integration install context-mode --agents claude", offer["command"])
            self.assertIsNone(json.loads(run_cli(update)[1])["contextModeOffer"])
            install.assert_not_called()

    def test_discovery_is_passive_and_private(self):
        with tempfile.TemporaryDirectory() as td, mock.patch("rsi.subprocess.run") as run:
            home = Path(td)
            args = ["integration", "status", "--home", td, "--json"]
            self.assertEqual(json.loads(run_cli(args)[1])["configured"], [])
            rsi.write_text(home / ".codex/config.toml", "[mcp_servers.context-mode]\n# secret-marker")
            rsi.write_text(home / ".claude/settings.json", '{"enabledPlugins":{"context-mode@context-mode":true}}')
            code, out, _ = run_cli(args)
            self.assertEqual(code, 0)
            self.assertNotIn("secret-marker", out)
            self.assertEqual(json.loads(out)["configured"], ["codex", "claude"])
            rsi.write_text(home / ".claude/settings.json", "{")
            self.assertEqual(json.loads(run_cli(args)[1])["configured"], ["codex"])
            run.assert_not_called()

    def test_opt_in_and_target_filter(self):
        with tempfile.TemporaryDirectory() as td, mock.patch("rsi.subprocess.run") as run:
            args = ["bootstrap", "--dry-run", "--home", td, "--agents", "agy,codex,claude"]
            self.assertNotIn("setup --agents", run_cli(args)[1])
            code, out, _ = run_cli(args + ["--with-context-mode"])
            self.assertEqual(code, 0)
            self.assertIn("setup --agents codex,claude-code", out)
            self.assertFalse(list(Path(td).iterdir()))
            self.assertNotEqual(run_cli(["integration", "install", "context-mode", "--agents", "cursor"])[0], 0)
            run.assert_not_called()

    def test_auto_does_not_trust_shared_skills_or_stale_mounts(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / ".agents").mkdir()
            rsi.write_text(home / ".agent-rsi/config.json", '{"agents":["codex"]}')
            rsi.write_text(home / ".codex/AGENTS.md", "shared")
            rsi.write_text(home / ".claude/settings.json", "{}")
            for args in (["bootstrap", "--with-context-mode"], ["integration", "install", "context-mode"]):
                code, out, _ = run_cli([*args, "--home", td, "--dry-run"])
                self.assertEqual(code, 0)
                self.assertIn("setup --agents claude-code --yes", out)
            self.assertEqual(rsi._cm_targets("auto,codex", home), ["codex", "claude"])

    def test_command_resolution_excludes_working_tree_and_relative_path(self):
        with mock.patch("os.get_exec_path", return_value=[".", str(Path.cwd()), "tools"]), \
                mock.patch("pathlib.Path.is_file") as is_file:
            self.assertIsNone(rsi._cm_executable("context-mode"))
            is_file.assert_not_called()
        with tempfile.TemporaryDirectory() as td, mock.patch("os.get_exec_path", return_value=[td]):
            for name in ("npm", "npm.cmd"):
                path = Path(td) / name
                path.touch()
                path.chmod(0o755)
            expected = "npm.cmd" if os.name == "nt" else "npm"
            self.assertEqual(rsi._cm_executable("npm"), str(Path(td) / expected))

    def test_install_missing_cli_and_no_implicit_upgrades(self):
        with mock.patch("rsi._cm_executable", side_effect=[None, "npm", "cm", "cm"]), \
                mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as run:
            for _ in range(2):
                self.assertEqual(run_cli(["integration", "install", "context-mode", "--agents", "codex"])[0], 0)
            self.assertEqual([c.args[0] for c in run.call_args_list], [
                ["npm", "install", "-g", rsi.CM_PACKAGE],
                ["cm", "setup", "--agents", "codex", "--yes"],
                ["cm", "setup", "--agents", "codex", "--yes"],
            ])

    def test_setup_failure_and_doctor(self):
        with mock.patch("rsi._cm_executable", return_value="/bin/context-mode"), mock.patch("rsi.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 1)
            args = ["integration", "install", "context-mode", "--agents", "claude"]
            self.assertEqual(run_cli(args)[0], 1)
            self.assertIn("claude-code", run.call_args.args[0])
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps({
                "agents": [{"id":"codex", "status":"PASS", "changes":["secret-marker"],
                            "checks":[{"name":"mcp", "ok":True}, {"name":"hook-seen", "ok":True, "warn":True}]}]
            }))
            args = ["integration", "status", "--check", "--agents", "codex", "--json"]
            code, out, _ = run_cli(args)
            self.assertEqual(code, 0)
            self.assertNotIn("secret-marker", out)
            self.assertEqual(json.loads(out)["diagnostics"]["codex"]["hook-seen"], "WARN")
            self.assertIn("--no-input", run.call_args.args[0])
            run.side_effect = subprocess.TimeoutExpired("doctor", 60)
            self.assertEqual(run_cli(args)[0], 1)


class TestAgentRSI(unittest.TestCase):
    def test_real_repo_doctor_passes_cleanly(self) -> None:
        report = rsi.run_doctor(REPO_ROOT)
        self.assertTrue(report["ok"], msg=f"doctor errors: {report['errors']}")
        self.assertEqual(report["errorCount"], 0)
        self.assertEqual(report["warningCount"], 0)

    def test_bootstrap_and_selftest_isolated_from_engine(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            before = snapshot_tree(engine)

            # Dry-run must not create rsi_home or touch engine
            code_dry, out_dry, err_dry = run_cli(
                ["--root", str(engine), "bootstrap", "--home", str(fake_home), "--dry-run"]
            )
            self.assertEqual(code_dry, 0, msg=err_dry)
            self.assertIn("DRY-RUN", out_dry)
            self.assertFalse(rsi_home.exists())
            self.assertEqual(before, snapshot_tree(engine))

            # Real bootstrap
            code_b, _, err_b = run_cli(
                ["--root", str(engine), "bootstrap", "--home", str(fake_home)]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            # Verify personal space structure
            self.assertTrue((rsi_home / "config.json").exists())
            self.assertTrue((rsi_home / ".gitignore").exists())
            self.assertTrue((rsi_home / "README.md").exists())
            self.assertTrue((rsi_home / "rules" / "personal.md").exists())
            self.assertTrue((rsi_home / "learning" / "staged.jsonl").exists())
            self.assertTrue((rsi_home / "learning" / "observations.jsonl").exists())
            self.assertTrue((rsi_home / "learning" / "inbox.md").exists())
            self.assertTrue((rsi_home / "skills").is_dir())
            self.assertTrue((rsi_home / "sandboxes").is_dir())

            # Selftest JSON must pass 6/6
            code_s, out_s, err_s = run_cli(
                ["--root", str(engine), "selftest", "--home", str(fake_home), "--json"]
            )
            self.assertEqual(code_s, 0, msg=f"stderr={err_s}\nstdout={out_s}")
            report = json.loads(out_s)
            self.assertTrue(report["ok"], msg=report)
            self.assertEqual(report["passed"], 6)
            self.assertEqual(report["total"], 6)

            # Engine repo must remain 100% untouched byte-for-byte
            self.assertEqual(before, snapshot_tree(engine))

    def test_engine_nested_inside_rsi_home_allowed_but_reverse_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"
            nested_engine = clone_repo_subset(rsi_home / "engine")
            before = snapshot_tree(nested_engine)

            # Standard user layout: engine = ~/.agent-rsi/engine, rsi_home = ~/.agent-rsi
            code_b, _, err_b = run_cli(
                ["--root", str(nested_engine), "bootstrap", "--home", str(fake_home)]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            code_s, out_s, err_s = run_cli(
                ["--root", str(nested_engine), "selftest", "--home", str(fake_home), "--json"]
            )
            self.assertEqual(code_s, 0, msg=f"stderr={err_s}\nstdout={out_s}")
            self.assertEqual(json.loads(out_s)["passed"], 6)
            self.assertEqual(before, snapshot_tree(nested_engine))

            # Reverse layout (FORBIDDEN): rsi_home inside engine
            bad_rsi_home = nested_engine / "my-rsi"
            code_bad_b, _, err_bad_b = run_cli(
                [
                    "--root",
                    str(nested_engine),
                    "--rsi-home",
                    str(bad_rsi_home),
                    "bootstrap",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertNotEqual(code_bad_b, 0)
            self.assertIn("隔离边界", err_bad_b)
            self.assertFalse(bad_rsi_home.exists())

            code_bad_s, out_bad_s, _ = run_cli(
                [
                    "--root",
                    str(nested_engine),
                    "--rsi-home",
                    str(bad_rsi_home),
                    "selftest",
                    "--home",
                    str(fake_home),
                    "--json",
                ]
            )
            self.assertNotEqual(code_bad_s, 0)
            bad_report = json.loads(out_bad_s)
            self.assertFalse(bad_report["ok"])
            iso_check = next(c for c in bad_report["checks"] if c["name"] == "isolation_boundary")
            self.assertFalse(iso_check["ok"])
            self.assertFalse(bad_rsi_home.exists())
            self.assertEqual(before, snapshot_tree(nested_engine))

    def test_daily_add_promote_dashboard_render_ui_write_only_to_rsi_home(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"
            before = snapshot_tree(engine)

            # 1. add
            code, _, err = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "编码与审查",
                    "--signal",
                    "blindspot",
                    "--scenario",
                    "多页签切换时未重置局部筛选状态导致展示旧数据。",
                    "--action",
                    "切换顶层页签时重置局部筛选并同步清空旧分页游标。适用于多页签列表。",
                    "--target",
                    "skill",
                    "--private-ref",
                    "internal-note-only",
                ]
            )
            self.assertEqual(code, 0, msg=err)
            staged_rows = rsi.read_jsonl(rsi_home / "learning" / "staged.jsonl")
            self.assertEqual(len(staged_rows), 1)
            obs_id = staged_rows[0]["id"]
            self.assertEqual(staged_rows[0]["status"], "observed")
            self.assertEqual(staged_rows[0]["hit_count"], 1)
            self.assertEqual(staged_rows[0]["private_refs"], ["internal-note-only"])

            # 2. add --bump
            code, _, err = run_cli(
                ["--root", str(engine), "--rsi-home", str(rsi_home), "add", "--bump", obs_id]
            )
            self.assertEqual(code, 0, msg=err)
            staged_rows = rsi.read_jsonl(rsi_home / "learning" / "staged.jsonl")
            self.assertEqual(staged_rows[0]["hit_count"], 2)
            self.assertEqual(staged_rows[0]["status"], "recurring")
            self.assertEqual(staged_rows[0]["status_label"], "重复观察")

            # 3. promote (into rsi_home/learning/observations.jsonl + inbox.md)
            code, _, err = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "promote",
                    obs_id,
                    "--status",
                    "promoted",
                    "--promoted-to",
                    "rules/personal.md",
                ]
            )
            self.assertEqual(code, 0, msg=err)
            confirmed_rows = rsi.read_jsonl(rsi_home / "learning" / "observations.jsonl")
            self.assertEqual(len(confirmed_rows), 1)
            self.assertEqual(confirmed_rows[0]["status"], "promoted")
            self.assertEqual(confirmed_rows[0]["promoted_to"], "rules/personal.md")
            self.assertNotIn("private_refs", confirmed_rows[0])
            self.assertIn(
                "多页签切换时未重置局部筛选状态",
                (rsi_home / "learning" / "inbox.md").read_text(encoding="utf-8"),
            )

            # 4. dashboard (default output rsi_home/learning/dashboard.html)
            code, _, err = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "dashboard",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code, 0, msg=err)
            self.assertTrue((rsi_home / "learning" / "dashboard.html").exists())

            # 5. render-ui using template name -> default rsi_home/sandboxes/<stem>.html
            code, _, err = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "render-ui",
                    "architecture-tradeoff.oui",
                ]
            )
            self.assertEqual(code, 0, msg=err)
            sandbox_html = rsi_home / "sandboxes" / "architecture-tradeoff.html"
            self.assertTrue(sandbox_html.exists())
            self.assertIn("拍板回执栏", sandbox_html.read_text(encoding="utf-8"))

            # Engine repo must remain 100% untouched byte-for-byte!
            self.assertEqual(before, snapshot_tree(engine))

    def test_personal_skills_and_personal_rules_synced_across_agents(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            # Add personal custom skill
            custom_skill = rsi_home / "skills" / "my-workflow" / "SKILL.md"
            custom_skill.parent.mkdir(parents=True, exist_ok=True)
            custom_skill.write_text(
                "---\nname: my-workflow\ndescription: Personal custom workflow skill.\n---\n\n# My Workflow\n",
                encoding="utf-8",
            )

            # Add custom personal rule
            personal_rule = rsi_home / "rules" / "personal.md"
            personal_rule.parent.mkdir(parents=True, exist_ok=True)
            custom_rule_line = "- 个人专属规则：接口变更前必须先补充兼容说明。"
            personal_rule.write_text(
                f"<!-- comment header -->\n\n{custom_rule_line}\n",
                encoding="utf-8",
            )

            # Pre-populate outside user rules that must stay intact
            codex_md = fake_home / ".codex" / "AGENTS.md"
            codex_md.parent.mkdir(parents=True, exist_ok=True)
            codex_md.write_text("# Codex Outside Rule\n\n- Keep codex outside rule.\n", encoding="utf-8")

            claude_md = fake_home / ".claude" / "CLAUDE.md"
            claude_md.parent.mkdir(parents=True, exist_ok=True)
            claude_md.write_text("# Claude Outside Rule\n\n- Keep claude outside rule.\n", encoding="utf-8")

            # Run sync across agy, codex, claude
            code, _, err = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "agy,codex,claude",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code, 0, msg=err)

            # Verify personal skill is mounted across all three clients
            for link_path in (
                fake_home / ".agents" / "skills" / "my-workflow",
                fake_home / ".claude" / "skills" / "my-workflow",
                fake_home / ".gemini" / "config" / "skills" / "my-workflow",
            ):
                self.assertTrue(rsi.is_link_or_junction(link_path), msg=str(link_path))
                self.assertTrue(
                    rsi.same_resolved_path(link_path, rsi_home / "skills" / "my-workflow"),
                    msg=str(link_path),
                )

            # Verify custom rule appears inside fenced block & outside user rules preserved
            codex_after = codex_md.read_text(encoding="utf-8")
            self.assertIn("Keep codex outside rule.", codex_after)
            self.assertIn(custom_rule_line, codex_after)
            self.assertIn(rsi.FENCE_BEGIN, codex_after)
            self.assertIn(rsi.FENCE_END, codex_after)

            claude_after = claude_md.read_text(encoding="utf-8")
            self.assertIn("Keep claude outside rule.", claude_after)
            self.assertIn(custom_rule_line, claude_after)

            gemini_md = fake_home / ".gemini" / "config" / "GEMINI.md"
            self.assertTrue(gemini_md.exists())
            self.assertIn(custom_rule_line, gemini_md.read_text(encoding="utf-8"))

            diag = rsi.diagnose_agents(engine, fake_home, rsi_home)
            for ag in ("agy", "codex", "claude"):
                self.assertEqual(diag[ag]["state"], "installed", msg=f"{ag}: {diag[ag]}")

    def test_publish_upstreams_desensitized_entry_and_blocks_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            rsi_home = base / "personal-rsi"

            # Add + promote a clean personal observation
            code_a, _, err_a = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "协作与输出",
                    "--signal",
                    "decision",
                    "--scenario",
                    "引擎仓与个人空间分离后可无冲突升级。",
                    "--action",
                    "日常数据统一写入独立个人空间，仅在显式上游发布时写入引擎仓。",
                ]
            )
            self.assertEqual(code_a, 0, msg=err_a)
            clean_id = rsi.read_jsonl(rsi_home / "learning" / "staged.jsonl")[0]["id"]
            code_p, _, err_p = run_cli(
                ["--root", str(engine), "--rsi-home", str(rsi_home), "promote", clean_id]
            )
            self.assertEqual(code_p, 0, msg=err_p)

            # Without --yes -> preview only, must refuse without editing engine
            before = snapshot_tree(engine)
            code_no, out_no, _ = run_cli(
                ["--root", str(engine), "--rsi-home", str(rsi_home), "publish", clean_id]
            )
            self.assertNotEqual(code_no, 0)
            self.assertIn("--yes", out_no)
            self.assertEqual(before, snapshot_tree(engine))

            # With --yes -> upstream into engine + re-render inbox.md & site/ledger-data.js
            code_yes, _, err_yes = run_cli(
                ["--root", str(engine), "--rsi-home", str(rsi_home), "publish", clean_id, "--yes"]
            )
            self.assertEqual(code_yes, 0, msg=err_yes)
            eng_rows = rsi.read_jsonl(engine / "learning" / "observations.jsonl")
            self.assertTrue(any(r["id"] == clean_id for r in eng_rows))
            self.assertIn(
                "引擎仓与个人空间分离后可无冲突升级",
                (engine / "learning" / "inbox.md").read_text(encoding="utf-8"),
            )
            self.assertIn(
                clean_id,
                (engine / "site" / "ledger-data.js").read_text(encoding="utf-8"),
            )
            self.assertTrue(rsi.run_doctor(engine)["ok"])

            # Inject a leaky observation into personal observations.jsonl (assembled dynamically)
            synth_ticket = "ACME" + "-" + "777"
            synth_ip = "192." + "168." + "2.15"
            synth_path = "C:" + "\\Users\\" + "bob\\secret"
            leak_id = "OBS-20261211-99"
            pers_obs = rsi.read_jsonl(rsi_home / "learning" / "observations.jsonl")
            pers_obs.append(
                {
                    "id": leak_id,
                    "date": "2026-12-11",
                    "category": "排障与验证",
                    "signal_type": "blindspot",
                    "scenario": f"排查 {synth_ticket} 在 {synth_ip} 与 {synth_path} 时发现异常。",
                    "action": "清理本地缓存后重试。",
                    "status": "confirmed",
                    "status_label": "已确认",
                    "hit_count": 1,
                    "promoted_to": None,
                    "visibility": "public",
                }
            )
            rsi.write_jsonl(rsi_home / "learning" / "observations.jsonl", pers_obs)

            snap_after_clean = snapshot_tree(engine)
            code_leak, _, err_leak = run_cli(
                ["--root", str(engine), "--rsi-home", str(rsi_home), "publish", leak_id, "--yes"]
            )
            self.assertNotEqual(code_leak, 0)
            self.assertIn("ticket_key", err_leak)
            self.assertIn("private_ip", err_leak)
            self.assertIn("local_path", err_leak)
            self.assertEqual(snap_after_clean, snapshot_tree(engine))

    def test_site_customer_copy_free_of_jargon_and_assets_intact(self) -> None:
        site_dir = REPO_ROOT / "site"
        index_html = (site_dir / "index.html").read_text(encoding="utf-8")
        app_js = (site_dir / "app.js").read_text(encoding="utf-8")

        # Old stylesheet must be removed; new visual assets must exist
        self.assertFalse((site_dir / "styles.css").exists())
        for req in (
            "site.css",
            "theme.js",
            "field.js",
            "grain.svg",
            "fonts/BricolageGrotesque-latin.woff2",
            "fonts/JetBrainsMono-latin.woff2",
        ):
            self.assertTrue((site_dir / req).exists(), msg=f"Missing site asset: {req}")

        # All 20 client icons referenced in app.js must exist in site/icons/
        icons = re.findall(r"icon:\s*'([^']+)'", app_js)
        self.assertEqual(len(icons), 20, msg=f"Expected 20 clients in site/app.js, got {len(icons)}")
        for icon_name in icons:
            icon_file = site_dir / "icons" / f"{icon_name}.svg"
            self.assertTrue(icon_file.exists(), msg=f"Missing client icon: {icon_file}")

        # Forbidden internal jargon must not appear anywhere in customer-facing site HTML/JS
        forbidden = (
            "五层微内核",
            "五层架构",
            "四不用",
            "三才用",
            "三保险",
            "90/10",
            "四向分流",
            "四要素",
            "五要素",
            "三级确认",
            "split-brain",
            "JSONL",
            "L1",
            "L2",
            "L3",
            "24 KB",
            "120 行",
            "6 项",
            "6/6",
            "6 / 6",
            "幕一",
            "幕二",
            "幕三",
            "STEP 0",
        )
        for term in forbidden:
            self.assertNotIn(term, index_html, msg=f"Forbidden jargon '{term}' in site/index.html")
            self.assertNotIn(term, app_js, msg=f"Forbidden jargon '{term}' in site/app.js")

        # Prompt & CLI builders must default to multi-agent union + atomic update
        self.assertIn("bootstrap --agents ", app_js)
        self.assertIn("'auto,' + client.targetArg", app_js)
        self.assertIn("scripts/rsi.py update", app_js)

        # OCR JS standard: strict mode & no `var` declarations across site & console scripts
        for js_rel in (
            "site/theme.js",
            "site/field.js",
            "site/app.js",
            "templates/console/console.js",
        ):
            js_text = (REPO_ROOT / js_rel).read_text(encoding="utf-8")
            self.assertIn(
                "'use strict';",
                js_text,
                msg=f"{js_rel} must enable 'use strict';",
            )
            self.assertIsNone(
                re.search(r"\bvar\s+", js_text),
                msg=f"Disallowed `var` declaration found in {js_rel}",
            )

        # All 5 plugin manifests must carry unified AgentRSI brand & version 2.2.0
        for manifest_rel in (
            "plugin.json",
            ".codex-plugin/plugin.json",
            ".antigravity-plugin/plugin.json",
            ".claude-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
        ):
            manifest = json.loads((REPO_ROOT / manifest_rel).read_text(encoding="utf-8"))
            self.assertEqual(
                manifest.get("version"),
                "2.2.0",
                msg=f"{manifest_rel} expected version 2.2.0, got {manifest.get('version')}",
            )
            self.assertEqual(
                manifest.get("name"),
                "agent-rsi",
                msg=f"{manifest_rel} expected name 'agent-rsi', got {manifest.get('name')}",
            )
            self.assertEqual(
                manifest.get("homepage"),
                "https://vayneluo.github.io/agent-rsi/",
                msg=f"{manifest_rel} homepage mismatch",
            )
            self.assertEqual(
                manifest.get("repository"),
                "https://github.com/vayneluo/agent-rsi",
                msg=f"{manifest_rel} repository mismatch",
            )
            self.assertIn("agent-rsi", manifest.get("keywords", []), msg=manifest_rel)
            if "displayName" in manifest:
                self.assertEqual(manifest["displayName"], "AgentRSI", msg=manifest_rel)
            if "interface" in manifest:
                iface = manifest["interface"]
                self.assertEqual(iface.get("displayName"), "AgentRSI", msg=manifest_rel)
                self.assertEqual(
                    iface.get("websiteURL"),
                    "https://vayneluo.github.io/agent-rsi/",
                    msg=manifest_rel,
                )
                self.assertEqual(
                    iface.get("supportURL"),
                    "https://github.com/vayneluo/agent-rsi/issues",
                    msg=manifest_rel,
                )

    def test_render_engine_consistency_and_idempotence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            code, out, err = run_cli(["--root", str(repo), "render", "--engine"])
            self.assertEqual(code, 0, msg=err)
            self.assertIn("27 observations", out)

            inbox_1 = (repo / "learning" / "inbox.md").read_text(encoding="utf-8")
            js_1 = (repo / "site" / "ledger-data.js").read_text(encoding="utf-8")
            self.assertIn("window.AGENT_RSI_DATA = ", js_1)

            payload_str = js_1.split("window.AGENT_RSI_DATA = ", 1)[1].rstrip().rstrip(";")
            payload = json.loads(payload_str)
            self.assertEqual(payload["stats"]["total"], 27)
            self.assertEqual(len(payload["observations"]), 27)
            self.assertEqual(len(payload["skills"]), 6)
            self.assertEqual(payload["skills"][0]["id"], "ask-agent-rsi")

            cat_1 = (repo / "skills" / "ask-agent-rsi" / "references" / "engine-catalog.md").read_text(
                encoding="utf-8"
            )
            code2, _, err2 = run_cli(["--root", str(repo), "render", "--engine"])
            self.assertEqual(code2, 0, msg=err2)
            self.assertEqual(inbox_1, (repo / "learning" / "inbox.md").read_text(encoding="utf-8"))
            self.assertEqual(js_1, (repo / "site" / "ledger-data.js").read_text(encoding="utf-8"))
            self.assertEqual(
                cat_1,
                (repo / "skills" / "ask-agent-rsi" / "references" / "engine-catalog.md").read_text(
                    encoding="utf-8"
                ),
            )

    def test_promote_blocks_sensitive_leak(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = clone_repo_subset(base / "repo")
            rsi_home = base / "rsi-home"
            synthetic_ticket = "ACME" + "-" + "404"
            code, _, _ = run_cli(
                [
                    "--root",
                    str(repo),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "排障与验证",
                    "--signal",
                    "blindspot",
                    "--scenario",
                    f"处理 {synthetic_ticket} 时发现缓存未失效。",
                    "--action",
                    "写后主动刷新缓存键。",
                ]
            )
            self.assertEqual(code, 0)
            obs_id = rsi.read_jsonl(rsi_home / "learning" / "staged.jsonl")[0]["id"]
            code_p, _, err_p = run_cli(
                ["--root", str(repo), "--rsi-home", str(rsi_home), "promote", obs_id]
            )
            self.assertNotEqual(code_p, 0)
            self.assertIn("ticket_key", err_p)

    def test_doctor_catches_synthetic_leaks_and_oversized_skill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            win_path = "C:" + "\\Users\\" + "alice\\workspace"
            posix_path = "/Users/" + "alice/project"
            priv_ip = "192." + "168." + "10.25"
            corp_host = "portal." + "example." + "internal"
            ticket = "ACME" + "-" + "987"
            token = "sk-" + "test1234567890abcdef"
            priv_key = ("-" * 5) + "BEGIN RSA " + "PRIVATE KEY" + ("-" * 5)

            (repo / "learning" / "leak-sample.md").write_text(
                "\n".join(
                    [
                        f"ticket={ticket}",
                        f"win={win_path}",
                        f"posix={posix_path}",
                        f"ip={priv_ip}",
                        f"host={corp_host}",
                        f"tok={token}",
                        priv_key,
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            bad_skill = repo / "skills" / "oversized-demo" / "SKILL.md"
            bad_skill.parent.mkdir(parents=True, exist_ok=True)
            bad_skill.write_text(
                "---\nname: oversized-demo\ndescription: demo\n---\n"
                + ("\n".join(f"line {i}" for i in range(160)))
                + "\n",
                encoding="utf-8",
            )

            report = rsi.run_doctor(repo)
            self.assertFalse(report["ok"])
            kinds = {e["kind"] for e in report["errors"]}
            self.assertIn("ticket_key", kinds)
            self.assertIn("local_path", kinds)
            self.assertIn("private_ip", kinds)
            self.assertIn("internal_host", kinds)
            self.assertIn("secret-sk", kinds)
            self.assertIn("secret-privkey", kinds)
            self.assertIn("skill_budget", kinds)

    def test_render_ui_all_templates_and_validation(self) -> None:
        templates = [
            REPO_ROOT / "templates" / "openui" / "architecture-tradeoff.oui",
            REPO_ROOT / "templates" / "openui" / "ui-refactor-sandbox.oui",
            REPO_ROOT / "templates" / "openui" / "rsi-batch-review.oui",
        ]
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            for tpl in templates:
                out_html = out_dir / f"{tpl.stem}.html"
                code, _, err = run_cli(
                    ["render-ui", str(tpl), "--out", str(out_html), "--title", tpl.stem]
                )
                self.assertEqual(code, 0, msg=f"{tpl.name}: {err}")
                self.assertTrue(out_html.exists())
                content = out_html.read_text(encoding="utf-8")
                self.assertLess(len(content.encode("utf-8")), 40_000)
                self.assertIn("拍板回执栏", content)
                self.assertIn("openui-bundle.min.js", content)
                self.assertIn("openui-styles.css", content)
                self.assertNotIn("openui-browser.global.js", content)
                self.assertNotIn("openui-browser.css", content)
                self.assertIn("Built-in AST Engine", content)
                self.assertIn("position: fixed;", content)

                tpl_src = tpl.read_text(encoding="utf-8")
                for comp in (
                    "CardHeader(",
                    "TabItem(",
                    "Col(",
                    "StepsItem(",
                    "Form(",
                    "FormControl(",
                    "Buttons(",
                    "SelectItem(",
                ):
                    self.assertIn(comp, tpl_src, msg=f"{tpl.name} missing {comp}")

            scratch_dir = out_dir / "orca-scratch"
            scratch_dir.mkdir()
            code_o, out_o, err_o = run_cli(
                ["render-ui", str(templates[0]), "--orca", "--title", "架构沙盘"],
                env_override={"ORCA_CHAT_SCRATCH_DIR": str(scratch_dir)},
            )
            self.assertEqual(code_o, 0, msg=err_o)
            m1 = re.search(
                r'::orca-visual\{file="(architecture-tradeoff-[0-9a-f]{6}\.html)" title="架构沙盘"\}',
                out_o,
            )
            self.assertIsNotNone(m1, msg=f"Unexpected orca tag output: {out_o}")
            orca_file_1 = scratch_dir / m1.group(1)
            self.assertTrue(orca_file_1.exists())
            orca_html = orca_file_1.read_text(encoding="utf-8")
            self.assertIn("padding: 0; background: transparent;", orca_html)
            self.assertIn(".shell { max-width: none; margin: 0; }", orca_html)
            self.assertIn("position: static; margin-top: 12px;", orca_html)
            self.assertNotIn("position: fixed; left: 0; right: 0; bottom: 0;", orca_html)

            code_o2, out_o2, err_o2 = run_cli(
                ["render-ui", str(templates[0]), "--orca", "--title", "架构沙盘"],
                env_override={"ORCA_CHAT_SCRATCH_DIR": str(scratch_dir)},
            )
            self.assertEqual(code_o2, 0, msg=err_o2)
            m2 = re.search(
                r'::orca-visual\{file="(architecture-tradeoff-[0-9a-f]{6}\.html)" title="架构沙盘"\}',
                out_o2,
            )
            self.assertIsNotNone(m2, msg=f"Unexpected second orca tag output: {out_o2}")
            self.assertNotEqual(m1.group(1), m2.group(1))
            self.assertTrue(orca_file_1.exists())
            self.assertTrue((scratch_dir / m2.group(1)).exists())

            bad_oui = out_dir / "broken.oui"
            bad_oui.write_text('root = Card([CardHeader("unclosed"\n', encoding="utf-8")
            code_b, _, err_b = run_cli(
                ["render-ui", str(bad_oui), "--out", str(out_dir / "bad.html")]
            )
            self.assertNotEqual(code_b, 0)
            self.assertIn("syntax validation failed", err_b)

    def test_dashboard_generates_local_html_with_xss_escaping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = clone_repo_subset(base / "repo")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            xss_scenario = '处理 Promise<Result> 时触发 <script>alert("xss")</script> 注入。'
            xss_action = '渲染前对 <img src=x onerror=alert(1)> 与 Promise<Result> 做 HTML 转义。'
            code_add, _, err_add = run_cli(
                [
                    "--root",
                    str(repo),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "编码与审查",
                    "--signal",
                    "blindspot",
                    "--scenario",
                    xss_scenario,
                    "--action",
                    xss_action,
                ]
            )
            self.assertEqual(code_add, 0, msg=err_add)

            out_html = base / "dash.local.html"
            code, _, err = run_cli(
                [
                    "--root",
                    str(repo),
                    "--rsi-home",
                    str(rsi_home),
                    "dashboard",
                    "--home",
                    str(fake_home),
                    "--out",
                    str(out_html),
                ]
            )
            self.assertEqual(code, 0, msg=err)
            self.assertTrue(out_html.exists())
            text = out_html.read_text(encoding="utf-8")
            self.assertIn("AgentRSI 本地复盘与健康看板", text)
            self.assertNotIn("<script>alert", text)
            self.assertNotIn("<img src=x", text)
            self.assertIn("function esc(val)", text)
            self.assertIn("esc(c.scenario)", text)
            self.assertIn("esc(c.action)", text)
            self.assertIn("esc(o.scenario)", text)
            self.assertIn("esc(o.action)", text)
            m_data = re.search(
                r'<script id="dash-data" type="application/json">(.*?)</script>',
                text,
                re.DOTALL,
            )
            self.assertIsNotNone(m_data)
            parsed = json.loads(m_data.group(1))
            self.assertEqual(parsed["localCandidates"][0]["scenario"], xss_scenario)
            self.assertEqual(parsed["localCandidates"][0]["action"], xss_action)

    def test_sync_hermetic_home_all_agents_and_split_brain(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = clone_repo_subset(base / "canonical-engine")
            stale_clone = clone_repo_subset(base / "stale-engine")
            fake_home = base / "home"
            fake_home.mkdir()

            agy_cfg = fake_home / ".gemini" / "config" / "config.json"
            agy_cfg.parent.mkdir(parents=True, exist_ok=True)
            agy_cfg.write_text(
                json.dumps({"theme": "dark", "plugins": {"other-plugin": {"enabled": True}}}),
                encoding="utf-8",
            )

            codex_md = fake_home / ".codex" / "AGENTS.md"
            codex_md.parent.mkdir(parents=True, exist_ok=True)
            codex_md.write_text(
                "# My Private Rules\n\n- Keep this private preference.\n\n"
                "## 工作习惯与经验沉淀\n\nLegacy block to replace.\n\n"
                "## Another User Rule\n\n- Keep this trailing section after sync.\n",
                encoding="utf-8",
            )

            stale_skill_link = fake_home / ".agents" / "skills" / "jira-issue-delivery"
            rsi.create_dir_link(
                stale_skill_link, stale_clone / "skills" / "jira-issue-delivery"
            )
            (fake_home / ".cursor").mkdir()

            code_dry, out_dry, err_dry = run_cli(
                ["--root", str(repo), "sync", "--home", str(fake_home), "--dry-run"]
            )
            self.assertEqual(code_dry, 0, msg=err_dry)
            self.assertIn("DRY-RUN", out_dry)
            self.assertTrue(
                rsi.same_resolved_path(
                    stale_skill_link, stale_clone / "skills" / "jira-issue-delivery"
                )
            )

            code, _, err = run_cli(
                ["--root", str(repo), "sync", "--home", str(fake_home)]
            )
            self.assertEqual(code, 0, msg=err)

            agy_link = fake_home / ".gemini" / "config" / "plugins" / "agent-rsi"
            self.assertTrue(rsi.is_link_or_junction(agy_link))
            self.assertTrue(rsi.same_resolved_path(agy_link, repo))
            merged_cfg = json.loads(agy_cfg.read_text(encoding="utf-8"))
            self.assertEqual(merged_cfg["theme"], "dark")
            self.assertTrue(merged_cfg["plugins"]["other-plugin"]["enabled"])
            self.assertTrue(merged_cfg["plugins"]["agent-rsi"]["enabled"])

            self.assertTrue(
                rsi.same_resolved_path(
                    stale_skill_link, repo / "skills" / "jira-issue-delivery"
                )
            )
            self.assertTrue(
                rsi.same_resolved_path(
                    fake_home / ".agents" / "skills" / "rsi-steward",
                    repo / "skills" / "rsi-steward",
                )
            )
            codex_after = codex_md.read_text(encoding="utf-8")
            self.assertIn("Keep this private preference.", codex_after)
            self.assertNotIn("Legacy block to replace.", codex_after)
            self.assertIn("## Another User Rule", codex_after)
            self.assertIn("Keep this trailing section after sync.", codex_after)
            self.assertIn(rsi.FENCE_BEGIN, codex_after)
            self.assertIn(rsi.FENCE_END, codex_after)

            claude_md = fake_home / ".claude" / "CLAUDE.md"
            self.assertTrue(claude_md.exists())
            self.assertIn(rsi.FENCE_BEGIN, claude_md.read_text(encoding="utf-8"))
            self.assertTrue(
                rsi.same_resolved_path(
                    fake_home / ".claude" / "skills" / "openui-workbench",
                    repo / "skills" / "openui-workbench",
                )
            )

            cursor_link = fake_home / ".cursor" / "plugins" / "local" / "agent-rsi"
            self.assertTrue(rsi.same_resolved_path(cursor_link, repo))

            status = rsi.build_status_report(repo, fake_home)
            for agent in ("agy", "codex", "claude", "cursor"):
                self.assertEqual(status["agents"][agent]["state"], "installed", msg=agent)

    def test_sync_agy_and_cursor_auto_heal_stale_engine_skill_links(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "canonical-engine")
            stale_clone = clone_repo_subset(base / "stale-engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            # Bootstrap AGY & Cursor first
            (fake_home / ".gemini" / "config").mkdir(parents=True, exist_ok=True)
            (fake_home / ".cursor").mkdir(parents=True, exist_ok=True)
            code_b, _, err_b = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "bootstrap",
                    "--agents",
                    "agy,cursor",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            # Inject stale engine-skill symlinks/junctions into AGY, ~/.agents, and Cursor
            stale_agy_skill = fake_home / ".gemini" / "config" / "skills" / "jira-issue-delivery"
            stale_agents_skill = fake_home / ".agents" / "skills" / "jira-issue-delivery"
            stale_cursor_skill = fake_home / ".cursor" / "skills" / "jira-issue-delivery"
            stale_target = stale_clone / "skills" / "jira-issue-delivery"
            for link_path in (stale_agy_skill, stale_agents_skill, stale_cursor_skill):
                rsi.create_dir_link(link_path, stale_target)

            diag_before = rsi.diagnose_agents(engine, fake_home, rsi_home)
            self.assertEqual(diag_before["agy"]["state"], "split_brain")
            self.assertEqual(diag_before["cursor"]["state"], "split_brain")

            # Running sync --agents agy alone must heal both ~/.gemini/config/skills & ~/.agents/skills
            code_agy, _, err_agy = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "agy",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_agy, 0, msg=err_agy)
            canonical_skill = engine / "skills" / "jira-issue-delivery"
            self.assertTrue(rsi.same_resolved_path(stale_agy_skill, canonical_skill))
            self.assertTrue(rsi.same_resolved_path(stale_agents_skill, canonical_skill))
            # Must NOT create duplicate links for untouched engine skills inside ~/.gemini/config/skills
            self.assertFalse(
                (fake_home / ".gemini" / "config" / "skills" / "rsi-steward").exists()
            )
            diag_mid = rsi.diagnose_agents(engine, fake_home, rsi_home)
            self.assertEqual(diag_mid["agy"]["state"], "installed", msg=diag_mid["agy"])

            # Running sync --agents cursor heals ~/.cursor/skills stale link too
            code_cur, _, err_cur = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "cursor",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_cur, 0, msg=err_cur)
            self.assertTrue(rsi.same_resolved_path(stale_cursor_skill, canonical_skill))
            diag_after = rsi.diagnose_agents(engine, fake_home, rsi_home)
            self.assertEqual(diag_after["cursor"]["state"], "installed", msg=diag_after["cursor"])

            # End-to-end selftest must now pass 6/6
            code_s, out_s, err_s = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "selftest",
                    "--home",
                    str(fake_home),
                    "--json",
                ]
            )
            self.assertEqual(code_s, 0, msg=f"stderr={err_s}\nstdout={out_s}")
            self.assertTrue(json.loads(out_s)["ok"])

    def test_sync_agy_removes_deleted_personal_rule_from_gemini_md(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            gemini_md = fake_home / ".gemini" / "config" / "GEMINI.md"
            gemini_md.parent.mkdir(parents=True, exist_ok=True)
            gemini_md.write_text("# User Custom Gemini Rule\n\n- Keep outside note.\n", encoding="utf-8")

            personal_rule_path = rsi_home / "rules" / "personal.md"
            personal_rule_path.parent.mkdir(parents=True, exist_ok=True)
            custom_rule = "- 个人临时约定：接口变更先写回滚说明。"
            personal_rule_path.write_text(f"{custom_rule}\n", encoding="utf-8")

            code1, _, err1 = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "agy",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code1, 0, msg=err1)
            text1 = gemini_md.read_text(encoding="utf-8")
            self.assertIn(custom_rule, text1)
            self.assertIn("Keep outside note.", text1)

            # Remove the last personal rule (leaving only comments) and re-sync
            personal_rule_path.write_text("<!-- all personal rules removed -->\n", encoding="utf-8")
            code2, _, err2 = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "agy",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code2, 0, msg=err2)
            text2 = gemini_md.read_text(encoding="utf-8")
            self.assertNotIn(custom_rule, text2)
            self.assertIn("Keep outside note.", text2)
            self.assertIn(rsi.FENCE_BEGIN, text2)
            self.assertIn(rsi.FENCE_END, text2)

    def test_publish_rejects_path_traversal_and_rolls_back_failed_skill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            rsi_home = base / "personal-rsi"
            rsi_home.mkdir(parents=True, exist_ok=True)

            # Plant an outside skill directory that traversal would otherwise hit
            outside_skill = rsi_home / "outside" / "SKILL.md"
            outside_skill.parent.mkdir(parents=True, exist_ok=True)
            outside_skill.write_text(
                "---\nname: outside\ndescription: Outside dir\n---\n\n# Outside\n",
                encoding="utf-8",
            )

            before = snapshot_tree(engine)
            for bad_target in ("../outside", "skills/../outside", ".hidden", "foo/bar"):
                code_bad, _, err_bad = run_cli(
                    [
                        "--root",
                        str(engine),
                        "--rsi-home",
                        str(rsi_home),
                        "publish",
                        bad_target,
                        "--yes",
                    ]
                )
                self.assertEqual(code_bad, 1, msg=f"target={bad_target} unexpectedly returned {code_bad}")
                self.assertIn("invalid", err_bad.lower(), msg=f"target={bad_target} stderr={err_bad}")
            self.assertEqual(before, snapshot_tree(engine))

            # Create a valid personal skill and simulate doctor failure -> must roll back cleanly
            new_skill = rsi_home / "skills" / "demo-rollback" / "SKILL.md"
            new_skill.parent.mkdir(parents=True, exist_ok=True)
            new_skill.write_text(
                "---\nname: demo-rollback\ndescription: Valid personal skill.\n---\n\n# Demo\n",
                encoding="utf-8",
            )

            fake_fail = {
                "ok": False,
                "scannedFiles": 1,
                "errorCount": 1,
                "warningCount": 0,
                "errors": [
                    {
                        "kind": "skill_budget",
                        "file": "skills/demo-rollback/SKILL.md",
                        "message": "simulated doctor failure",
                    }
                ],
                "warnings": [],
            }
            with mock.patch.object(rsi, "run_doctor", return_value=fake_fail):
                code_rb, _, err_rb = run_cli(
                    [
                        "--root",
                        str(engine),
                        "--rsi-home",
                        str(rsi_home),
                        "publish",
                        "demo-rollback",
                        "--yes",
                    ]
                )
            self.assertEqual(code_rb, 1)
            self.assertIn("rolled back", err_rb)
            self.assertFalse((engine / "skills" / "demo-rollback").exists())
            self.assertEqual(before, snapshot_tree(engine))

            # Also verify rollback when overwriting an existing engine skill
            override_skill = rsi_home / "skills" / "openui-workbench" / "SKILL.md"
            override_skill.parent.mkdir(parents=True, exist_ok=True)
            override_skill.write_text(
                "---\nname: openui-workbench\ndescription: Overridden skill.\n---\n\n# Changed\n",
                encoding="utf-8",
            )
            (rsi_home / "skills" / "openui-workbench" / "extra.md").write_text(
                "# Extra file\n", encoding="utf-8"
            )
            with mock.patch.object(rsi, "run_doctor", return_value=fake_fail):
                code_rb2, _, err_rb2 = run_cli(
                    [
                        "--root",
                        str(engine),
                        "--rsi-home",
                        str(rsi_home),
                        "publish",
                        "openui-workbench",
                        "--yes",
                    ]
                )
            self.assertEqual(code_rb2, 1)
            self.assertIn("rolled back", err_rb2)
            self.assertFalse((engine / "skills" / "openui-workbench" / "extra.md").exists())
            self.assertEqual(before, snapshot_tree(engine))

    def test_init_fork_resets_temp_repo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "forked")
            (repo / "learning" / "ledger.local.jsonl").write_text('{"id":"OBS-1"}\n', encoding="utf-8")

            code_no, _, _ = run_cli(["--root", str(repo), "init-fork"])
            self.assertNotEqual(code_no, 0)

            code_yes, _, err_yes = run_cli(["--root", str(repo), "init-fork", "--yes"])
            self.assertEqual(code_yes, 0, msg=err_yes)
            rows = rsi.read_jsonl(repo / "learning" / "observations.jsonl")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id"], "OBS-0001")
            self.assertFalse((repo / "learning" / "ledger.local.jsonl").exists())
            self.assertTrue(rsi.run_doctor(repo)["ok"])

    def test_merge_fenced_markdown_preserves_trailing_sections(self) -> None:
        existing = (
            "# Prefix Rules\n\n- Prefix item.\n\n"
            "## 工作习惯与经验沉淀\n\n"
            "Old legacy paragraph.\n\n"
            "### Legacy Subsection\n\n"
            "```sh\n# shell comment inside legacy block\necho ok\n```\n\n"
            "## Another User Rule\n\n- Trailing item must stay.\n"
        )
        block = f"{rsi.FENCE_BEGIN}\nNew managed rules.\n{rsi.FENCE_END}\n"
        merged = rsi.merge_fenced_markdown(existing, block)
        self.assertIn("# Prefix Rules", merged)
        self.assertIn("New managed rules.", merged)
        self.assertNotIn("Old legacy paragraph.", merged)
        self.assertNotIn("Legacy Subsection", merged)
        self.assertNotIn("shell comment inside legacy block", merged)
        self.assertIn("## Another User Rule", merged)
        self.assertIn("Trailing item must stay.", merged)
        self.assertEqual(rsi.merge_fenced_markdown(merged, block), merged)

    def test_parse_frontmatter_multiline_block_scalars(self) -> None:
        doc = (
            "---\n"
            "name: sample-skill\n"
            "description: >-\n"
            "  First folded line with: colon\n"
            "  and second folded line.\n"
            "notes: |\n"
            "  Literal line 1\n"
            "    Indented line 2\n"
            "  Literal line 3\n"
            "author: maintainer\n"
            "---\n\n"
            "# Heading\nBody text.\n"
        )
        meta, body = rsi.parse_frontmatter(doc)
        self.assertEqual(meta["name"], "sample-skill")
        self.assertEqual(
            meta["description"],
            "First folded line with: colon and second folded line.",
        )
        self.assertEqual(
            meta["notes"],
            "Literal line 1\n  Indented line 2\nLiteral line 3",
        )
        self.assertEqual(meta["author"], "maintainer")
        self.assertEqual(body, "# Heading\nBody text.")

    def test_codex_plugin_default_prompt_and_ci_install_hygiene(self) -> None:
        root_plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        agy_plugin = json.loads(
            (REPO_ROOT / ".antigravity-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        codex_plugin = json.loads(
            (REPO_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        default_prompt = codex_plugin["interface"]["defaultPrompt"]
        self.assertIsInstance(default_prompt, list)
        self.assertEqual(len(default_prompt), 5)
        self.assertEqual(default_prompt, root_plugin["suggestedPrompts"])
        self.assertEqual(default_prompt, agy_plugin["suggestedPrompts"])

        pages_yml = (REPO_ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn("timeout-minutes: 10", pages_yml)

        install_ps1 = (REPO_ROOT / "scripts" / "install.ps1").read_text(encoding="utf-8")
        self.assertIn("--version", install_ps1)
        self.assertIn("$LASTEXITCODE -eq 0", install_ps1)
        self.assertIn("bootstrap", install_ps1)
        self.assertIn("selftest", install_ps1)

    def test_auto_target_union_installs_selected_and_detected_agents_globally(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            # Pre-seed .codex and .claude (detected), while .gemini/config does NOT exist yet
            (fake_home / ".codex").mkdir(parents=True)
            (fake_home / ".claude").mkdir(parents=True)
            self.assertFalse((fake_home / ".gemini" / "config").exists())

            # First verify sync --agents auto without config.json does NOT create rsi_home/config.json
            code_pre, _, err_pre = run_cli(
                [
                    "--root",
                    str(engine),
                    "sync",
                    "--agents",
                    "auto",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_pre, 0, msg=err_pre)
            self.assertFalse((rsi_home / "config.json").exists())

            # Bootstrap with --agents auto,agy must install agy + detected codex & claude all at once
            code_b, _, err_b = run_cli(
                [
                    "--root",
                    str(engine),
                    "bootstrap",
                    "--agents",
                    "auto,agy",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            cfg = json.loads((rsi_home / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["agents"], ["agy", "codex", "claude"])

            diag = rsi.diagnose_agents(engine, fake_home, rsi_home)
            for ag in ("agy", "codex", "claude"):
                self.assertEqual(diag[ag]["state"], "installed", msg=f"{ag}: {diag[ag]}")
            self.assertEqual(diag["cursor"]["state"], "not_installed")

            # Add a personal skill & rule, then run sync --agents auto -> all 3 stay updated
            shared_skill = rsi_home / "skills" / "global-shared" / "SKILL.md"
            shared_skill.parent.mkdir(parents=True, exist_ok=True)
            shared_skill.write_text(
                "---\nname: global-shared\ndescription: Globally shared skill.\n---\n\n# Shared\n",
                encoding="utf-8",
            )
            personal_rule_line = "- 全局共享个人约定：跨客户端保持一致输出风格。"
            (rsi_home / "rules" / "personal.md").write_text(
                f"{personal_rule_line}\n", encoding="utf-8"
            )

            code_s, _, err_s = run_cli(
                [
                    "--root",
                    str(engine),
                    "sync",
                    "--agents",
                    "auto",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_s, 0, msg=err_s)

            for link_path in (
                fake_home / ".gemini" / "config" / "skills" / "global-shared",
                fake_home / ".agents" / "skills" / "global-shared",
                fake_home / ".claude" / "skills" / "global-shared",
            ):
                self.assertTrue(rsi.is_link_or_junction(link_path), msg=str(link_path))
                self.assertTrue(
                    rsi.same_resolved_path(link_path, rsi_home / "skills" / "global-shared"),
                    msg=str(link_path),
                )

            for md_path in (
                fake_home / ".gemini" / "config" / "GEMINI.md",
                fake_home / ".codex" / "AGENTS.md",
                fake_home / ".claude" / "CLAUDE.md",
            ):
                self.assertIn(personal_rule_line, md_path.read_text(encoding="utf-8"))

            # Subsequent single-target bootstrap must merge into config.json rather than drop earlier clients
            code_c, _, err_c = run_cli(
                [
                    "--root",
                    str(engine),
                    "bootstrap",
                    "--agents",
                    "cursor",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_c, 0, msg=err_c)
            cfg_after = json.loads((rsi_home / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg_after["agents"], ["agy", "codex", "claude", "cursor"])

    def test_update_pulls_fast_forward_syncs_new_skills_and_prunes_retired_links_safely(self) -> None:
        td = Path(tempfile.mkdtemp())
        try:
            upstream_bare = td / "upstream.git"
            upstream_bare.mkdir()
            _git(upstream_bare, "init", "--bare", "-b", "main")

            author_repo = td / "author"
            clone_repo_subset(author_repo, include_scripts=True)
            # Add a temporary official skill that will later be retired upstream
            legacy_official = author_repo / "skills" / "legacy-official" / "SKILL.md"
            legacy_official.parent.mkdir(parents=True, exist_ok=True)
            legacy_official.write_text(
                "---\nname: legacy-official\ndescription: Official skill to be retired.\n---\n\n# Legacy\n",
                encoding="utf-8",
            )
            rsi.render_engine_artifacts(author_repo)

            _git(author_repo, "init", "-b", "main")
            _git(author_repo, "add", ".")
            _git(author_repo, "commit", "-m", "chore: initial engine snapshot")
            _git(author_repo, "remote", "add", "origin", str(upstream_bare))
            _git(author_repo, "push", "-u", "origin", "main")

            fake_home = td / "home"
            fake_home.mkdir()
            (fake_home / ".gemini" / "config").mkdir(parents=True)
            (fake_home / ".codex").mkdir(parents=True)
            (fake_home / ".claude").mkdir(parents=True)

            rsi_home = fake_home / ".agent-rsi"
            engine = rsi_home / "engine"
            _git(td, "clone", str(upstream_bare), str(engine))

            # Plant an unrelated third-party skill symlink and a real directory that must NEVER be touched
            third_party_src = td / "third-party-root" / "third-party-skill"
            third_party_src.mkdir(parents=True)
            (third_party_src / "SKILL.md").write_text(
                "---\nname: third-party-skill\ndescription: External skill.\n---\n",
                encoding="utf-8",
            )
            third_party_link = fake_home / ".agents" / "skills" / "third-party-skill"
            rsi.create_dir_link(third_party_link, third_party_src)

            real_manual_dir = fake_home / ".agents" / "skills" / "manual-user-dir"
            real_manual_dir.mkdir(parents=True, exist_ok=True)
            (real_manual_dir / "note.txt").write_text("keep me\n", encoding="utf-8")

            # Plant a personal skill before bootstrap
            temp_personal_dir = rsi_home / "skills" / "temp-personal"
            temp_personal_dir.mkdir(parents=True, exist_ok=True)
            (temp_personal_dir / "SKILL.md").write_text(
                "---\nname: temp-personal\ndescription: Temporary personal skill.\n---\n\n# Temp\n",
                encoding="utf-8",
            )

            code_b, _, err_b = run_cli(
                ["--root", str(engine), "bootstrap", "--home", str(fake_home)]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            agents_skills = fake_home / ".agents" / "skills"
            claude_skills = fake_home / ".claude" / "skills"
            agy_skills = fake_home / ".gemini" / "config" / "skills"
            self.assertTrue(rsi.is_link_or_junction(agents_skills / "legacy-official"))
            self.assertTrue(rsi.is_link_or_junction(agents_skills / "temp-personal"))
            self.assertTrue(rsi.is_link_or_junction(claude_skills / "temp-personal"))
            self.assertTrue(rsi.is_link_or_junction(agy_skills / "temp-personal"))

            # Upstream commit: add new official skill and retire legacy-official
            new_official = author_repo / "skills" / "new-official" / "SKILL.md"
            new_official.parent.mkdir(parents=True, exist_ok=True)
            new_official.write_text(
                "---\nname: new-official\ndescription: Newly released official skill.\n---\n\n# New\n",
                encoding="utf-8",
            )
            shutil.rmtree(author_repo / "skills" / "legacy-official")
            rsi.render_engine_artifacts(author_repo)
            _git(author_repo, "add", "-A")
            _git(author_repo, "commit", "-m", "feat: add new-official and retire legacy-official")
            _git(author_repo, "push", "origin", "main")
            expected_head = _git(author_repo, "rev-parse", "--short", "HEAD").stdout.strip()

            # Delete personal skill -> leaves broken Windows junction / dangling symlink in client folders
            shutil.rmtree(temp_personal_dir)
            self.assertTrue(rsi.is_link_or_junction(agents_skills / "temp-personal"))
            self.assertFalse((agents_skills / "temp-personal").exists())

            # Dry-run update must preview prune without removing links or pulling
            code_dry, out_dry, err_dry = run_cli(
                [
                    "--root",
                    str(engine),
                    "update",
                    "--home",
                    str(fake_home),
                    "--dry-run",
                    "--json",
                ]
            )
            self.assertEqual(code_dry, 0, msg=err_dry)
            dry_report = json.loads(out_dry)
            self.assertTrue(dry_report["ok"])
            self.assertTrue(dry_report["dryRun"])
            self.assertFalse(dry_report["git"]["pulled"])
            self.assertTrue(
                any("prune retired skill link" in a for a in dry_report["sync"]["actions"])
            )
            self.assertTrue(rsi.is_link_or_junction(agents_skills / "temp-personal"))

            # Real atomic update
            code_u, out_u, err_u = run_cli(
                ["--root", str(engine), "update", "--home", str(fake_home), "--json"]
            )
            self.assertEqual(code_u, 0, msg=f"stderr={err_u}\nstdout={out_u}")
            upd_report = json.loads(out_u)
            self.assertTrue(upd_report["ok"], msg=upd_report)
            self.assertTrue(upd_report["git"]["pulled"])
            self.assertTrue(upd_report["git"]["changed"])
            self.assertEqual(upd_report["git"]["afterHead"], expected_head)
            self.assertNotEqual(upd_report["git"]["beforeHead"], expected_head)
            self.assertTrue(upd_report["selftest"]["ok"], msg=upd_report["selftest"])
            self.assertEqual(upd_report["selftest"]["passed"], 6)

            # New official skill is linked
            for dest_link in (
                agents_skills / "new-official",
                claude_skills / "new-official",
            ):
                self.assertTrue(rsi.is_link_or_junction(dest_link), msg=str(dest_link))
                self.assertTrue(
                    rsi.same_resolved_path(dest_link, engine / "skills" / "new-official"),
                    msg=str(dest_link),
                )

            # Retired upstream skill & broken personal skill links were pruned cleanly
            for pruned_path in (
                agents_skills / "legacy-official",
                claude_skills / "legacy-official",
                agents_skills / "temp-personal",
                claude_skills / "temp-personal",
                agy_skills / "temp-personal",
            ):
                self.assertFalse(
                    rsi.is_link_or_junction(pruned_path), msg=f"still linked: {pruned_path}"
                )
                self.assertFalse(pruned_path.exists(), msg=f"still exists: {pruned_path}")

            # Unrelated third-party symlink & real user directory MUST remain completely untouched
            self.assertTrue(rsi.is_link_or_junction(third_party_link))
            self.assertTrue(rsi.same_resolved_path(third_party_link, third_party_src))
            self.assertTrue((third_party_src / "SKILL.md").exists())
            self.assertTrue((real_manual_dir / "note.txt").exists())

            # Second upstream commit updating scripts/rsi.py triggers self-update re-exec
            author_rsi = author_repo / "scripts" / "rsi.py"
            author_rsi.write_text(
                author_rsi.read_text(encoding="utf-8") + "\n# self-update reexec verification\n",
                encoding="utf-8",
            )
            _git(author_repo, "add", "scripts/rsi.py")
            _git(author_repo, "commit", "-m", "chore: bump cli for self-update test")
            _git(author_repo, "push", "origin", "main")
            expected_head_2 = _git(author_repo, "rev-parse", "--short", "HEAD").stdout.strip()

            config = rsi_home / "config.json"
            rsi.write_text(config, json.dumps({**json.loads(rsi.read_text(config)), "version": "2.1.0"}))
            rsi.write_text(fake_home / ".codex/config.toml", "# user settings\n")
            code_u2, out_u2, err_u2 = run_cli(
                ["--root", str(engine), "update", "--home", str(fake_home), "--json"]
            )
            self.assertEqual(code_u2, 0, msg=f"stderr={err_u2}\nstdout={out_u2}")
            upd_report_2 = json.loads(out_u2)
            self.assertTrue(upd_report_2["ok"], msg=upd_report_2)
            self.assertTrue(upd_report_2["git"]["pulled"])
            self.assertTrue(upd_report_2["git"]["reexeced"])
            self.assertEqual(upd_report_2["contextModeOffer"]["agents"], ["codex"])
            self.assertEqual(upd_report_2["git"]["afterHead"], expected_head_2)
            self.assertTrue(upd_report_2["selftest"]["ok"])

            # Dirtying a tracked file in engine must cause update (without --skip-pull) to refuse cleanly
            readme_path = engine / "README.md"
            dirty_marker = "\n<!-- local dirty edit must stay intact -->\n"
            readme_path.write_text(
                readme_path.read_text(encoding="utf-8") + dirty_marker, encoding="utf-8"
            )

            code_dirty, out_dirty, _ = run_cli(
                ["--root", str(engine), "update", "--home", str(fake_home), "--json"]
            )
            self.assertNotEqual(code_dirty, 0)
            dirty_report = json.loads(out_dirty)
            self.assertFalse(dirty_report["ok"])
            self.assertTrue(dirty_report["git"]["dirty"])
            self.assertIn("--skip-pull", dirty_report["error"])
            # Local dirty change must NOT be lost
            self.assertIn(dirty_marker, readme_path.read_text(encoding="utf-8"))

            # With --skip-pull, update succeeds without touching git worktree (both JSON and human output)
            code_skip, out_skip, err_skip = run_cli(
                [
                    "--root",
                    str(engine),
                    "update",
                    "--home",
                    str(fake_home),
                    "--skip-pull",
                    "--json",
                ]
            )
            self.assertEqual(code_skip, 0, msg=f"stderr={err_skip}\nstdout={out_skip}")
            skip_report = json.loads(out_skip)
            self.assertTrue(skip_report["ok"])
            self.assertTrue(skip_report["git"]["skipped"])
            self.assertIn(dirty_marker, readme_path.read_text(encoding="utf-8"))

            code_txt, out_txt, err_txt = run_cli(
                [
                    "--root",
                    str(engine),
                    "update",
                    "--home",
                    str(fake_home),
                    "--skip-pull",
                ]
            )
            self.assertEqual(code_txt, 0, msg=err_txt)
            self.assertIn("=== AgentRSI Update ===", out_txt)
            self.assertIn("UPDATE PASS (6/6)", out_txt)
        finally:
            _rmtree_readonly(td)

    def test_sync_migrates_legacy_agent_toolbox_mounts_and_fences(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            old_engine = clone_repo_subset(base / "old-engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            # Legacy AGY plugin link + config.json key + GEMINI.md legacy fence
            legacy_agy_link = fake_home / ".gemini" / "config" / "plugins" / "agent-toolbox"
            rsi.create_dir_link(legacy_agy_link, old_engine)
            agy_cfg_path = fake_home / ".gemini" / "config" / "config.json"
            agy_cfg_path.write_text(
                json.dumps(
                    {
                        "theme": "dark",
                        "plugins": {
                            "agent-toolbox": {"enabled": True},
                            "other-plugin": {"enabled": True},
                        },
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            gemini_md = fake_home / ".gemini" / "config" / "GEMINI.md"
            gemini_md.write_text(
                "# Gemini User Header\n\n"
                "<!-- agent-toolbox:begin -->\n"
                "Old legacy Gemini rules.\n"
                "<!-- agent-toolbox:end -->\n\n"
                "# Gemini User Footer\n",
                encoding="utf-8",
            )

            # Legacy Cursor plugin link
            legacy_cursor_link = fake_home / ".cursor" / "plugins" / "local" / "agent-toolbox"
            rsi.create_dir_link(legacy_cursor_link, old_engine)

            # Legacy Codex & Claude fenced blocks with surrounding user rules
            codex_md = fake_home / ".codex" / "AGENTS.md"
            codex_md.parent.mkdir(parents=True, exist_ok=True)
            codex_md.write_text(
                "# Codex Top Rule\n\n"
                "<!-- agent-toolbox:begin -->\n"
                "Old legacy Codex rules.\n"
                "<!-- agent-toolbox:end -->\n\n"
                "## Codex Bottom Rule\n",
                encoding="utf-8",
            )
            claude_md = fake_home / ".claude" / "CLAUDE.md"
            claude_md.parent.mkdir(parents=True, exist_ok=True)
            claude_md.write_text(
                "# Claude Top Rule\n\n"
                "<!-- agent-toolbox:begin -->\n"
                "Old legacy Claude rules.\n"
                "<!-- agent-toolbox:end -->\n\n"
                "## Claude Bottom Rule\n",
                encoding="utf-8",
            )

            # Before sync: legacy lingering links must be flagged as split_brain
            diag_before = rsi.diagnose_agents(engine, fake_home, rsi_home)
            self.assertEqual(diag_before["agy"]["state"], "split_brain")
            self.assertEqual(diag_before["cursor"]["state"], "split_brain")
            self.assertFalse(diag_before["codex"]["rulesSynced"])
            self.assertFalse(diag_before["claude"]["rulesSynced"])

            # Dry-run previews migration without mutating filesystem
            code_dry, out_dry, err_dry = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "all",
                    "--home",
                    str(fake_home),
                    "--dry-run",
                ]
            )
            self.assertEqual(code_dry, 0, msg=err_dry)
            self.assertIn("migrate legacy plugin link", out_dry)
            self.assertIn("migrate plugin config", out_dry)
            self.assertTrue(rsi.is_link_or_junction(legacy_agy_link))
            self.assertTrue(rsi.is_link_or_junction(legacy_cursor_link))
            self.assertIn("<!-- agent-toolbox:begin -->", codex_md.read_text(encoding="utf-8"))
            self.assertIn("<!-- agent-toolbox:begin -->", gemini_md.read_text(encoding="utf-8"))

            # Real sync migrates all legacy links, config keys & fences cleanly
            code_sync, _, err_sync = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "sync",
                    "--agents",
                    "all",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_sync, 0, msg=err_sync)

            # AGY plugin link & config migrated, old link removed without touching old_engine files
            new_agy_link = fake_home / ".gemini" / "config" / "plugins" / "agent-rsi"
            self.assertTrue(rsi.is_link_or_junction(new_agy_link))
            self.assertTrue(rsi.same_resolved_path(new_agy_link, engine))
            self.assertFalse(rsi.is_link_or_junction(legacy_agy_link))
            self.assertFalse(legacy_agy_link.exists())
            self.assertTrue((old_engine / "rules" / "AGENTS.md").exists())

            cfg_after = json.loads(agy_cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg_after["theme"], "dark")
            self.assertTrue(cfg_after["plugins"]["other-plugin"]["enabled"])
            self.assertTrue(cfg_after["plugins"]["agent-rsi"]["enabled"])
            self.assertNotIn("agent-toolbox", cfg_after["plugins"])

            # Cursor plugin link migrated & legacy link removed
            new_cursor_link = fake_home / ".cursor" / "plugins" / "local" / "agent-rsi"
            self.assertTrue(rsi.is_link_or_junction(new_cursor_link))
            self.assertTrue(rsi.same_resolved_path(new_cursor_link, engine))
            self.assertFalse(rsi.is_link_or_junction(legacy_cursor_link))
            self.assertFalse(legacy_cursor_link.exists())

            # Fenced rules upgraded cleanly in place while preserving surrounding user content
            for md_path, top_marker, bottom_marker, old_text in (
                (gemini_md, "# Gemini User Header", "# Gemini User Footer", "Old legacy Gemini rules."),
                (codex_md, "# Codex Top Rule", "## Codex Bottom Rule", "Old legacy Codex rules."),
                (claude_md, "# Claude Top Rule", "## Claude Bottom Rule", "Old legacy Claude rules."),
            ):
                content = md_path.read_text(encoding="utf-8")
                self.assertIn(top_marker, content, msg=str(md_path))
                self.assertIn(bottom_marker, content, msg=str(md_path))
                self.assertNotIn(old_text, content, msg=str(md_path))
                self.assertNotIn("<!-- agent-toolbox:begin -->", content, msg=str(md_path))
                self.assertNotIn("<!-- agent-toolbox:end -->", content, msg=str(md_path))
                self.assertIn("<!-- agent-rsi:begin -->", content, msg=str(md_path))
                self.assertIn("<!-- agent-rsi:end -->", content, msg=str(md_path))

            # All 4 clients now report clean installed state
            diag_after = rsi.diagnose_agents(engine, fake_home, rsi_home)
            for agent in ("agy", "codex", "claude", "cursor"):
                self.assertEqual(
                    diag_after[agent]["state"],
                    "installed",
                    msg=f"{agent}: {diag_after[agent]}",
                )

    def test_brand_logo_favicons_and_zero_legacy_brand_references(self) -> None:
        site_dir = REPO_ROOT / "site"
        png_sig = b"\x89PNG\r\n\x1a\n"

        # SVG brand & favicon assets exist and contain clean vector mark
        for svg_name in ("favicon.svg", "logo.svg"):
            svg_path = site_dir / svg_name
            self.assertTrue(svg_path.exists(), msg=f"Missing {svg_path}")
            svg_text = svg_path.read_text(encoding="utf-8")
            self.assertIn('viewBox="0 0 32 32"', svg_text)
            self.assertIn("#0052CC", svg_text)
            self.assertIn("#4F46E5", svg_text)

        # PNG favicon assets exist with valid PNG signatures and exact IHDR dimensions
        for png_name, expected_dim in (("favicon-32.png", 32), ("apple-touch-icon.png", 180)):
            png_path = site_dir / png_name
            self.assertTrue(png_path.exists(), msg=f"Missing {png_path}")
            raw = png_path.read_bytes()
            self.assertTrue(raw.startswith(png_sig), msg=f"Invalid PNG signature in {png_name}")
            self.assertEqual(raw[12:16], b"IHDR", msg=f"Missing IHDR chunk in {png_name}")
            width = int.from_bytes(raw[16:20], "big")
            height = int.from_bytes(raw[20:24], "big")
            self.assertEqual((width, height), (expected_dim, expected_dim), msg=png_name)

        # index.html wires all favicon links and unified AgentRSI branding
        index_html = (site_dir / "index.html").read_text(encoding="utf-8")
        for href in ("./favicon.svg", "./favicon-32.png", "./apple-touch-icon.png", "./logo.svg"):
            self.assertIn(href, index_html, msg=f"site/index.html missing {href}")
        self.assertIn("<title>AgentRSI — ", index_html)
        self.assertIn("https://github.com/vayneluo/agent-rsi", index_html)

        # Zero remaining legacy brand names in any public file outside legacy-migration constants/tests
        legacy_pattern = re.compile(
            r"agent-toolbox|AgentToolbox|Agent Toolbox|Agent 百宝箱", re.IGNORECASE
        )
        allowed_rsi_prefixes = (
            "LEGACY_PLUGIN_NAME =",
            "LEGACY_FENCE_BEGIN =",
            "LEGACY_FENCE_END =",
        )
        offenders: list[str] = []
        for fpath in rsi.iter_public_text_files(REPO_ROOT):
            rel = fpath.relative_to(REPO_ROOT).as_posix()
            if rel == "tests/test_rsi.py":
                continue
            raw = fpath.read_bytes()
            if b"\x00" in raw:
                continue
            text = raw.decode("utf-8")
            for lineno, line in enumerate(text.splitlines(), start=1):
                if legacy_pattern.search(line):
                    if rel == "scripts/rsi.py" and line.strip().startswith(allowed_rsi_prefixes):
                        continue
                    offenders.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(
            offenders,
            [],
            msg="Legacy brand strings found outside migration constants:\n" + "\n".join(offenders),
        )

    def test_engine_catalog_auto_renders_idempotently_and_doctor_catches_drift(self) -> None:
        skill_md = REPO_ROOT / "skills" / "ask-agent-rsi" / "SKILL.md"
        real_catalog = REPO_ROOT / "skills" / "ask-agent-rsi" / "references" / "engine-catalog.md"
        self.assertTrue(skill_md.exists(), msg="Missing skills/ask-agent-rsi/SKILL.md")
        self.assertLessEqual(
            len(skill_md.read_text(encoding="utf-8").splitlines()),
            rsi.SKILL_SOFT_LINE_LIMIT,
        )
        self.assertTrue(real_catalog.exists(), msg="Missing auto-generated engine-catalog.md")

        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            catalog_path = repo / "skills" / "ask-agent-rsi" / "references" / "engine-catalog.md"
            site_js_path = repo / "site" / "ledger-data.js"

            # Delete engine-catalog.md -> doctor must fail with render_drift
            if catalog_path.exists():
                catalog_path.unlink()
            doc_missing = rsi.run_doctor(repo)
            self.assertFalse(doc_missing["ok"])
            self.assertTrue(
                any(
                    e["kind"] == "render_drift"
                    and e["file"] == "skills/ask-agent-rsi/references/engine-catalog.md"
                    for e in doc_missing["errors"]
                ),
                msg=f"Expected render_drift for engine-catalog.md, got: {doc_missing['errors']}",
            )

            # Single render --engine must achieve fixed-point idempotence immediately
            code1, _, err1 = run_cli(["--root", str(repo), "render", "--engine"])
            self.assertEqual(code1, 0, msg=err1)
            self.assertTrue(catalog_path.exists())
            self.assertTrue(site_js_path.exists())

            doc_after = rsi.run_doctor(repo)
            self.assertTrue(doc_after["ok"], msg=f"doctor errors: {doc_after['errors']}")
            self.assertEqual(doc_after["errorCount"], 0)
            self.assertEqual(doc_after["warningCount"], 0)

            cat_1 = catalog_path.read_text(encoding="utf-8")
            js_1 = site_js_path.read_text(encoding="utf-8")
            for expected_skill in (
                "ask-agent-rsi",
                "rsi-console",
                "rsi-steward",
                "openui-workbench",
                "jira-issue-delivery",
                "design-director",
            ):
                self.assertIn(f"`{expected_skill}`", cat_1)
            for expected_cmd in ("`update`", "`catalog`", "`console`"):
                self.assertIn(expected_cmd, cat_1)

            payload_str = js_1.split("window.AGENT_RSI_DATA = ", 1)[1].rstrip().rstrip(";")
            payload = json.loads(payload_str)
            ask_entry = next(s for s in payload["skills"] if s["id"] == "ask-agent-rsi")
            self.assertIn(
                "skills/ask-agent-rsi/references/engine-catalog.md",
                ask_entry["references"],
            )

            # Second render --engine must produce byte-for-byte identical output
            code2, _, err2 = run_cli(["--root", str(repo), "render", "--engine"])
            self.assertEqual(code2, 0, msg=err2)
            self.assertEqual(cat_1, catalog_path.read_text(encoding="utf-8"))
            self.assertEqual(js_1, site_js_path.read_text(encoding="utf-8"))

    def test_catalog_panoramic_three_tier_discovery_and_update_autosync(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"
            business_project = base / "business-project"
            business_project.mkdir()

            # Tier 1: Business project instruction files & skills (including engine override)
            (business_project / "AGENTS.md").write_text("# Project Rules\n- Use strict types.\n", encoding="utf-8")
            (business_project / "notes.local.md").write_text("# Local Notes\n- Private draft.\n", encoding="utf-8")
            proj_deploy = business_project / ".agents" / "skills" / "proj-deploy" / "SKILL.md"
            proj_deploy.parent.mkdir(parents=True, exist_ok=True)
            proj_deploy.write_text(
                "---\nname: proj-deploy\ndescription: Project deployment helper.\n---\n\n# Deploy\n",
                encoding="utf-8",
            )
            proj_jira = business_project / ".claude" / "skills" / "jira-issue-delivery" / "SKILL.md"
            proj_jira.parent.mkdir(parents=True, exist_ok=True)
            proj_jira.write_text(
                "---\nname: jira-issue-delivery\ndescription: Project-specific Jira override.\n---\n\n# Jira\n",
                encoding="utf-8",
            )

            # Tier 2: Personal skills (one unique, one overriding engine openui-workbench)
            my_habit = rsi_home / "skills" / "my-habit" / "SKILL.md"
            my_habit.parent.mkdir(parents=True, exist_ok=True)
            my_habit.write_text(
                "---\nname: my-habit\ndescription: Personal habit skill.\n---\n\n# Habit\n",
                encoding="utf-8",
            )
            pers_openui = rsi_home / "skills" / "openui-workbench" / "SKILL.md"
            pers_openui.parent.mkdir(parents=True, exist_ok=True)
            pers_openui.write_text(
                "---\nname: openui-workbench\ndescription: Personal OpenUI override.\n---\n\n# OpenUI\n",
                encoding="utf-8",
            )

            # Standalone sync without config.json must NOT create catalog.md
            code_pre, _, err_pre = run_cli(
                ["--root", str(engine), "sync", "--agents", "auto", "--home", str(fake_home)]
            )
            self.assertEqual(code_pre, 0, msg=err_pre)
            self.assertFalse((rsi_home / "config.json").exists())
            self.assertFalse((rsi_home / "catalog.md").exists())

            # Bootstrap must auto-generate ~/.agent-rsi/catalog.md & ignore it in .gitignore
            code_b, _, err_b = run_cli(
                ["--root", str(engine), "bootstrap", "--home", str(fake_home)]
            )
            self.assertEqual(code_b, 0, msg=err_b)
            personal_catalog = rsi_home / "catalog.md"
            self.assertTrue(personal_catalog.exists())
            cat_text = personal_catalog.read_text(encoding="utf-8")
            self.assertIn("my-habit", cat_text)
            self.assertIn("ask-agent-rsi", cat_text)
            self.assertIn("catalog.md", (rsi_home / ".gitignore").read_text(encoding="utf-8"))
            self.assertTrue(
                rsi.is_link_or_junction(fake_home / ".agents" / "skills" / "ask-agent-rsi")
            )

            # Panoramic 3-tier JSON catalog against business_project
            code_c, out_c, err_c = run_cli(
                [
                    "--root",
                    str(engine),
                    "catalog",
                    "--project",
                    str(business_project),
                    "--home",
                    str(fake_home),
                    "--json",
                ]
            )
            self.assertEqual(code_c, 0, msg=err_c)
            report = json.loads(out_c)

            # Tier 1 checks
            self.assertTrue(report["project"]["provided"])
            self.assertTrue(report["project"]["exists"])
            self.assertFalse(report["project"]["isEngineRepo"])
            proj_skill_ids = {s["id"] for s in report["project"]["skills"]}
            self.assertEqual(proj_skill_ids, {"proj-deploy", "jira-issue-delivery"})
            instr_paths = {f["path"] for f in report["project"]["instructionFiles"]}
            self.assertIn("AGENTS.md", instr_paths)
            self.assertIn("notes.local.md", instr_paths)

            # Tier 2 checks
            self.assertTrue(report["personal"]["initialized"])
            pers_map = {s["id"]: s for s in report["personal"]["personalSkills"]}
            self.assertFalse(pers_map["my-habit"]["overridesEngine"])
            self.assertTrue(pers_map["openui-workbench"]["overridesEngine"])

            # Effective 3-tier precedence resolution checks
            eff_map = {s["id"]: s for s in report["effectiveSkills"]}
            self.assertEqual(eff_map["proj-deploy"]["scope"], "project")
            self.assertEqual(eff_map["proj-deploy"]["overrides"], [])
            self.assertEqual(eff_map["jira-issue-delivery"]["scope"], "project")
            self.assertEqual(eff_map["jira-issue-delivery"]["overrides"], ["engine"])
            self.assertEqual(eff_map["openui-workbench"]["scope"], "personal")
            self.assertEqual(eff_map["openui-workbench"]["overrides"], ["engine"])
            self.assertEqual(eff_map["my-habit"]["scope"], "personal")
            self.assertEqual(eff_map["my-habit"]["overrides"], [])
            self.assertEqual(eff_map["ask-agent-rsi"]["scope"], "engine")
            self.assertEqual(eff_map["rsi-steward"]["scope"], "engine")

            # Human-readable catalog summary
            code_h, out_h, err_h = run_cli(
                [
                    "--root",
                    str(engine),
                    "catalog",
                    "--project",
                    str(business_project),
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_h, 0, msg=err_h)
            self.assertIn("=== AgentRSI Panoramic Catalog ===", out_h)
            self.assertIn("proj-deploy", out_h)
            self.assertIn("my-habit", out_h)
            self.assertIn("ask-agent-rsi", out_h)

            # Update & sync must automatically refresh ~/.agent-rsi/catalog.md
            new_habit = rsi_home / "skills" / "update-synced-habit" / "SKILL.md"
            new_habit.parent.mkdir(parents=True, exist_ok=True)
            new_habit.write_text(
                "---\nname: update-synced-habit\ndescription: Added before update.\n---\n\n# Updated\n",
                encoding="utf-8",
            )
            code_u, _, err_u = run_cli(
                [
                    "--root",
                    str(engine),
                    "update",
                    "--skip-pull",
                    "--home",
                    str(fake_home),
                ]
            )
            self.assertEqual(code_u, 0, msg=err_u)
            self.assertIn("update-synced-habit", personal_catalog.read_text(encoding="utf-8"))

            sync_habit = rsi_home / "skills" / "sync-refreshed-habit" / "SKILL.md"
            sync_habit.parent.mkdir(parents=True, exist_ok=True)
            sync_habit.write_text(
                "---\nname: sync-refreshed-habit\ndescription: Added before sync.\n---\n\n# Synced\n",
                encoding="utf-8",
            )
            code_sy, _, err_sy = run_cli(
                ["--root", str(engine), "sync", "--agents", "auto", "--home", str(fake_home)]
            )
            self.assertEqual(code_sy, 0, msg=err_sy)
            self.assertIn("sync-refreshed-habit", personal_catalog.read_text(encoding="utf-8"))

            # Pointing --project at the engine repo itself must NOT misclassify official skills as project overrides
            code_e, out_e, err_e = run_cli(
                [
                    "--root",
                    str(engine),
                    "catalog",
                    "--project",
                    str(engine),
                    "--home",
                    str(fake_home),
                    "--json",
                ]
            )
            self.assertEqual(code_e, 0, msg=err_e)
            eng_proj_report = json.loads(out_e)
            self.assertTrue(eng_proj_report["project"]["isEngineRepo"])
            self.assertEqual(eng_proj_report["project"]["skills"], [])
            eng_eff_map = {s["id"]: s for s in eng_proj_report["effectiveSkills"]}
            self.assertEqual(eng_eff_map["jira-issue-delivery"]["scope"], "engine")
            self.assertEqual(eng_eff_map["ask-agent-rsi"]["scope"], "engine")
            self.assertEqual(eng_eff_map["openui-workbench"]["scope"], "personal")

    def test_console_snapshot_and_orca_modes_escape_xss_and_stay_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"
            scratch_dir = base / "orca-scratch"
            scratch_dir.mkdir()
            before = snapshot_tree(engine)

            # Snapshot works cleanly even before bootstrap initializes rsi_home
            pre_snap = base / "pre-boot.local.html"
            code_pre, _, err_pre = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "console",
                    "--snapshot",
                    "--home",
                    str(fake_home),
                    "--no-open",
                    "--out",
                    str(pre_snap),
                ]
            )
            self.assertEqual(code_pre, 0, msg=err_pre)
            self.assertTrue(pre_snap.exists())
            self.assertFalse((rsi_home / "config.json").exists())

            # Bootstrap + inject XSS payloads into staged.jsonl and rules/personal.md
            code_b, _, err_b = run_cli(
                ["--root", str(engine), "bootstrap", "--home", str(fake_home)]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            xss_1 = '</script><script>alert(1)</script>'
            xss_2 = '<img src=x onerror=alert(1)>'
            (rsi_home / "rules" / "personal.md").write_text(
                f"- 个人偏好测试：{xss_1} 与 {xss_2}\n", encoding="utf-8"
            )
            code_add, _, err_add = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "编码与审查",
                    "--signal",
                    "blindspot",
                    "--scenario",
                    f"处理富文本时遇到 {xss_1}",
                    "--action",
                    f"统一转义 {xss_2} 防止脚本突破。",
                ]
            )
            self.assertEqual(code_add, 0, msg=err_add)

            biz_proj = base / "biz-project"
            biz_proj.mkdir()
            (biz_proj / "AGENTS.md").write_text("# Biz Rules\n", encoding="utf-8")

            # Default --snapshot writes to rsi_home/learning/console.html
            code_s, _, err_s = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "console",
                    "--snapshot",
                    "--project",
                    str(biz_proj),
                    "--home",
                    str(fake_home),
                    "--no-open",
                ]
            )
            self.assertEqual(code_s, 0, msg=err_s)
            snap_file = rsi_home / "learning" / "console.html"
            self.assertTrue(snap_file.exists())
            snap_html = snap_file.read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", snap_html)
            self.assertNotIn("<img src=x onerror=alert(1)>", snap_html)
            m_json = re.search(
                r'<script id="console-data" type="application/json">(.*?)</script>',
                snap_html,
                re.DOTALL,
            )
            self.assertIsNotNone(m_json)
            parsed = json.loads(m_json.group(1))
            self.assertEqual(parsed["mode"], "snapshot")
            self.assertIsNone(parsed["apiToken"])
            self.assertIn(xss_1, parsed["ledgers"]["personalStaged"][0]["scenario"])
            self.assertTrue(parsed["catalog"]["project"]["provided"])
            self.assertTrue(parsed["catalog"]["project"]["exists"])
            self.assertEqual(parsed["catalog"]["project"]["root"], str(biz_proj.resolve()))
            self.assertIn(
                json.dumps(str(biz_proj.resolve()), ensure_ascii=False), snap_html
            )
            self.assertIn("projInfo.root", snap_html)
            console_js = (
                engine / "templates" / "console" / "console.js"
            ).read_text(encoding="utf-8")
            self.assertIn("projInfo.root", console_js)
            self.assertIn("info.pluginLinked && info.configEnabled", console_js)
            self.assertIn("全局协作规则体积预算（上限 ${ruleLimit} Bytes）", console_js)

            # --orca writes unique rsi-console-<6hex>.html under 512 KB with ::orca-visual tag
            code_o1, out_o1, err_o1 = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "console",
                    "--orca",
                    "--home",
                    str(fake_home),
                    "--no-open",
                ],
                env_override={"ORCA_CHAT_SCRATCH_DIR": str(scratch_dir)},
            )
            self.assertEqual(code_o1, 0, msg=err_o1)
            m_orca = re.search(
                r'::orca-visual\{file="(rsi-console-[0-9a-f]{6}\.html)" title="AgentRSI 可视化控制台"\}',
                out_o1,
            )
            self.assertIsNotNone(m_orca, msg=out_o1)
            orca_path_1 = scratch_dir / m_orca.group(1)
            self.assertTrue(orca_path_1.exists())
            self.assertLess(len(orca_path_1.read_bytes()), 512 * 1024)
            self.assertIn('class="is-orca"', orca_path_1.read_text(encoding="utf-8"))

            code_o2, out_o2, err_o2 = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "console",
                    "--orca",
                    "--home",
                    str(fake_home),
                    "--no-open",
                ],
                env_override={"ORCA_CHAT_SCRATCH_DIR": str(scratch_dir)},
            )
            self.assertEqual(code_o2, 0, msg=err_o2)
            m_orca2 = re.search(r'file="(rsi-console-[0-9a-f]{6}\.html)"', out_o2)
            self.assertIsNotNone(m_orca2)
            self.assertNotEqual(m_orca.group(1), m_orca2.group(1))
            self.assertEqual(before, snapshot_tree(engine))

    def test_console_live_http_server_auth_explorer_mutations_and_zero_engine_pollution(
        self,
    ) -> None:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def _req(
            url: str,
            method: str = "GET",
            headers: dict[str, str] | None = None,
            json_body: dict[str, object] | None = None,
        ) -> tuple[int, str]:
            hdrs = dict(headers or {})
            body_bytes = None
            if json_body is not None:
                body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
                hdrs["Content-Type"] = "application/json"
            request = urllib.request.Request(
                url, data=body_bytes, headers=hdrs, method=method
            )
            try:
                with opener.open(request, timeout=5.0) as resp:
                    return int(resp.status), resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as exc:
                with exc:
                    return int(exc.code), exc.read().decode("utf-8", errors="replace")

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            (fake_home / ".codex").mkdir()
            (fake_home / ".claude").mkdir()
            rsi_home = fake_home / ".agent-rsi"
            before = snapshot_tree(engine)

            code_b, _, err_b = run_cli(
                ["--root", str(engine), "bootstrap", "--home", str(fake_home)]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            # Seed one clean and one leaky staged candidate
            code_c, _, _ = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "协作与输出",
                    "--signal",
                    "decision",
                    "--scenario",
                    "本地可视化控制台在独立目录中完成在线批阅。",
                    "--action",
                    "所有网页写操作仅落入个人空间并保持只读引擎零改动。",
                ]
            )
            self.assertEqual(code_c, 0)
            synth_ticket = "ACME" + "-" + "404"
            code_l, _, _ = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "排障与验证",
                    "--signal",
                    "blindspot",
                    "--scenario",
                    f"排查工单 {synth_ticket} 时模拟敏感词拦截。",
                    "--action",
                    "确认控制台 API 拒绝包含工单号的沉淀请求。",
                ]
            )
            self.assertEqual(code_l, 0)
            staged = rsi.read_jsonl(rsi_home / "learning" / "staged.jsonl")
            clean_id = staged[0]["id"]
            leaky_id = staged[1]["id"]

            state_file = rsi_home / ".console-server.json"
            try:
                code_d, out_d, err_d = run_cli(
                    [
                        "--root",
                        str(engine),
                        "--rsi-home",
                        str(rsi_home),
                        "console",
                        "--home",
                        str(fake_home),
                        "--detach",
                        "--no-open",
                        "--port",
                        "0",
                        "--idle-timeout",
                        "30",
                        "--json",
                    ]
                )
                self.assertEqual(code_d, 0, msg=f"stderr={err_d}\nstdout={out_d}")
                receipt = json.loads(out_d)
                port = receipt["port"]
                url = receipt["url"]
                parsed_u = urllib.parse.urlparse(url)
                token = urllib.parse.parse_qs(parsed_u.query)["token"][0]
                base_url = f"http://127.0.0.1:{port}"
                self.assertTrue(state_file.exists())

                # 1. Health & root auth
                st_h, body_h = _req(f"{base_url}/api/health")
                self.assertEqual(st_h, 200)
                self.assertTrue(json.loads(body_h)["ok"])

                st_no_tok, _ = _req(f"{base_url}/")
                self.assertEqual(st_no_tok, 403)

                st_root, body_root = _req(url)
                self.assertEqual(st_root, 200)
                self.assertIn("AgentRSI 可视化控制台", body_root)

                # 2. Token & Host DNS-rebinding guards on /api/state
                st_unauth, _ = _req(f"{base_url}/api/state")
                self.assertEqual(st_unauth, 403)

                st_bad_host, _ = _req(
                    f"{base_url}/api/state",
                    headers={"X-RSI-Token": token, "Host": "evil.example.com"},
                )
                self.assertEqual(st_bad_host, 403)

                st_ok, body_state = _req(
                    f"{base_url}/api/state", headers={"X-RSI-Token": token}
                )
                self.assertEqual(st_ok, 200)
                self.assertEqual(json.loads(body_state)["mode"], "live")

                # 3. File explorer & path traversal protection
                auth_hdr = {"X-RSI-Token": token}
                st_f1, body_f1 = _req(
                    f"{base_url}/api/file?scope=personal&path=rules/personal.md",
                    headers=auth_hdr,
                )
                self.assertEqual(st_f1, 200)
                self.assertTrue(json.loads(body_f1)["ok"])

                st_f2, body_f2 = _req(
                    f"{base_url}/api/file?scope=engine&path=rules/AGENTS.md",
                    headers=auth_hdr,
                )
                self.assertEqual(st_f2, 200)
                self.assertIn("AgentRSI", json.loads(body_f2)["content"])

                for bad_q in (
                    "scope=personal&path=../../etc/passwd",
                    "scope=personal&path=..\\secret",
                    "scope=personal&path=.console-server.json",
                    "scope=engine&path=../outside.md",
                ):
                    st_bad, _ = _req(f"{base_url}/api/file?{bad_q}", headers=auth_hdr)
                    self.assertIn(st_bad, (400, 403), msg=bad_q)

                # 4. Live mutation: personal-rules + fenced sync
                new_rule = "- 控制台在线写入规则：提交前先核对回滚开关。"
                st_pr, body_pr = _req(
                    f"{base_url}/api/personal-rules",
                    method="POST",
                    headers=auth_hdr,
                    json_body={"content": f"{new_rule}\n", "autoSync": True},
                )
                self.assertEqual(st_pr, 200, msg=body_pr)
                self.assertIn(
                    new_rule,
                    (rsi_home / "rules" / "personal.md").read_text(encoding="utf-8"),
                )
                self.assertIn(
                    new_rule,
                    (fake_home / ".codex" / "AGENTS.md").read_text(encoding="utf-8"),
                )

                # 5. Live mutation: promote clean succeeds, leaky blocked with 400
                st_p_ok, _ = _req(
                    f"{base_url}/api/promote",
                    method="POST",
                    headers=auth_hdr,
                    json_body={"obsId": clean_id, "status": "confirmed"},
                )
                self.assertEqual(st_p_ok, 200)
                confirmed = rsi.read_jsonl(rsi_home / "learning" / "observations.jsonl")
                self.assertTrue(any(r["id"] == clean_id for r in confirmed))

                st_p_leak, body_leak = _req(
                    f"{base_url}/api/promote",
                    method="POST",
                    headers=auth_hdr,
                    json_body={"obsId": leaky_id, "status": "confirmed"},
                )
                self.assertEqual(st_p_leak, 400)
                self.assertIn("ticket_key", json.loads(body_leak)["error"])

                # 6. Sync & Selftest 6/6
                st_sy, _ = _req(
                    f"{base_url}/api/sync", method="POST", headers=auth_hdr, json_body={}
                )
                self.assertEqual(st_sy, 200)

                st_sf, body_sf = _req(
                    f"{base_url}/api/selftest",
                    method="POST",
                    headers=auth_hdr,
                    json_body={},
                )
                self.assertEqual(st_sf, 200)
                sf_json = json.loads(body_sf)
                self.assertTrue(sf_json["ok"])
                self.assertEqual(sf_json["selftest"]["passed"], 6)
            finally:
                code_stop, _, err_stop = run_cli(
                    [
                        "--root",
                        str(engine),
                        "--rsi-home",
                        str(rsi_home),
                        "console",
                        "--stop",
                    ]
                )
                self.assertEqual(code_stop, 0, msg=err_stop)

            self.assertFalse(state_file.exists())
            self.assertEqual(before, snapshot_tree(engine))

    def test_console_detach_windows_breakaway_fallback_and_tilde_paths(self) -> None:
        popen_calls: list[dict[str, object]] = []
        sentinel_proc = mock.MagicMock()
        sentinel_proc.pid = 42424
        sentinel_proc.poll.return_value = None
        breakaway_bit = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
        detached_bit = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)

        def _fake_popen(cmd: list[str], **kwargs: object) -> object:
            popen_calls.append({"cmd": list(cmd), **kwargs})
            flags = int(kwargs.get("creationflags", 0))  # type: ignore[arg-type]
            if flags & breakaway_bit:
                raise PermissionError(5, "Access is denied")
            return sentinel_proc

        with (
            mock.patch.object(rsi.os, "name", "nt"),
            mock.patch.object(rsi.subprocess, "Popen", side_effect=_fake_popen),
        ):
            proc = rsi._spawn_detached_console_process(["python", "rsi.py"])
        self.assertIs(proc, sentinel_proc)
        self.assertEqual(len(popen_calls), 2)
        first_flags = int(popen_calls[0]["creationflags"])  # type: ignore[arg-type]
        second_flags = int(popen_calls[1]["creationflags"])  # type: ignore[arg-type]
        self.assertTrue(first_flags & breakaway_bit)
        self.assertTrue(first_flags & detached_bit)
        self.assertFalse(second_flags & breakaway_bit)
        self.assertTrue(second_flags & detached_bit)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"
            tilde_proj = fake_home / "demo-proj"
            tilde_proj.mkdir()

            detach_calls: list[int] = []

            def _fake_detach_popen(cmd: list[str], **kwargs: object) -> object:
                flags = int(kwargs.get("creationflags", 0))  # type: ignore[arg-type]
                detach_calls.append(flags)
                if flags & breakaway_bit:
                    raise PermissionError(5, "Access is denied")
                rsi._write_console_state_file(
                    rsi_home / ".console-server.json",
                    {
                        "pid": 42424,
                        "port": 51234,
                        "token": "tok-test",
                        "url": "http://127.0.0.1:51234/?token=tok-test",
                    },
                )
                return sentinel_proc

            with (
                mock.patch.object(rsi.os, "name", "nt"),
                mock.patch.object(
                    rsi.subprocess, "Popen", side_effect=_fake_detach_popen
                ),
                mock.patch.object(
                    rsi, "_local_http_json", return_value=(200, {"ok": True})
                ),
            ):
                code_det, out_det, err_det = run_cli(
                    [
                        "--root",
                        str(engine),
                        "--rsi-home",
                        str(rsi_home),
                        "console",
                        "--home",
                        str(fake_home),
                        "--detach",
                        "--no-open",
                        "--json",
                    ],
                    env_override={
                        "HOME": str(fake_home),
                        "USERPROFILE": str(fake_home),
                    },
                )
            self.assertEqual(code_det, 0, msg=f"stderr={err_det}\nstdout={out_det}")
            self.assertEqual(len(detach_calls), 2)
            det_receipt = json.loads(out_det)
            self.assertTrue(det_receipt["detached"])
            self.assertEqual(det_receipt["port"], 51234)

            code_tilde, out_tilde, err_tilde = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "console",
                    "--snapshot",
                    "--home",
                    str(fake_home),
                    "--project",
                    "~/demo-proj",
                    "--out",
                    "~/snap-out.html",
                    "--no-open",
                    "--json",
                ],
                env_override={
                    "HOME": str(fake_home),
                    "USERPROFILE": str(fake_home),
                },
            )
            self.assertEqual(
                code_tilde, 0, msg=f"stderr={err_tilde}\nstdout={out_tilde}"
            )
            tilde_snap = fake_home / "snap-out.html"
            self.assertTrue(tilde_snap.exists())
            self.assertEqual(Path(json.loads(out_tilde)["out"]), tilde_snap.resolve())
            m_tilde = re.search(
                r'<script id="console-data" type="application/json">(.*?)</script>',
                tilde_snap.read_text(encoding="utf-8"),
                re.DOTALL,
            )
            self.assertIsNotNone(m_tilde)
            self.assertEqual(
                json.loads(m_tilde.group(1))["catalog"]["project"]["root"],
                str(tilde_proj.resolve()),
            )

    def test_windows_system_proxy_git_pull_fallback(self) -> None:
        with mock.patch.object(
            rsi, "_read_wininet_proxy_settings", return_value=(1, "127.0.0.1:7897")
        ):
            self.assertEqual(
                rsi._detect_windows_system_proxy(), "http://127.0.0.1:7897"
            )
        with mock.patch.object(
            rsi,
            "_read_wininet_proxy_settings",
            return_value=(1, "http=127.0.0.1:7897;https=127.0.0.1:7898"),
        ):
            self.assertEqual(
                rsi._detect_windows_system_proxy(), "http://127.0.0.1:7898"
            )
        with mock.patch.object(
            rsi, "_read_wininet_proxy_settings", return_value=(0, "127.0.0.1:7897")
        ):
            self.assertIsNone(rsi._detect_windows_system_proxy())

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            (engine / ".git").mkdir()
            fake_home = base / "home"
            fake_home.mkdir()
            (fake_home / ".codex").mkdir()

            git_calls: list[list[str]] = []

            def _fake_run_git(_root: Path, git_args: list[str]) -> tuple[int, str, str]:
                git_calls.append(list(git_args))
                if git_args == ["status", "--porcelain"]:
                    return 0, "", ""
                if git_args == ["remote"]:
                    return 0, "origin\n", ""
                if git_args == ["rev-parse", "--short", "HEAD"]:
                    return 0, "5d7dcdc\n", ""
                if git_args == ["pull", "--ff-only"]:
                    return 1, "", "fatal: unable to access remote"
                if git_args[:4] == [
                    "-c",
                    "http.proxy=http://127.0.0.1:7897",
                    "-c",
                    "https.proxy=http://127.0.0.1:7897",
                ]:
                    return 0, "Already up to date.\n", ""
                return 0, "", ""

            with (
                mock.patch.object(rsi, "_run_git", side_effect=_fake_run_git),
                mock.patch.object(rsi, "_has_explicit_proxy_env", return_value=False),
                mock.patch.object(
                    rsi,
                    "_detect_windows_system_proxy",
                    return_value="http://127.0.0.1:7897",
                ),
            ):
                code_u, out_u, err_u = run_cli(
                    ["--root", str(engine), "update", "--home", str(fake_home), "--json"]
                )
            self.assertEqual(code_u, 0, msg=f"stderr={err_u}\nstdout={out_u}")
            rep = json.loads(out_u)
            self.assertTrue(rep["ok"], msg=rep)
            self.assertTrue(rep["git"]["pulled"])
            self.assertEqual(rep["git"]["proxyFallback"], "http://127.0.0.1:7897")
            self.assertIn("via Windows system proxy", rep["git"]["note"])
            self.assertIn(["pull", "--ff-only"], git_calls)
            self.assertIn(
                [
                    "-c",
                    "http.proxy=http://127.0.0.1:7897",
                    "-c",
                    "https.proxy=http://127.0.0.1:7897",
                    "pull",
                    "--ff-only",
                ],
                git_calls,
            )

    def test_l1_noise_gate_and_plain_chinese_destination_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            rsi_home = base / "home" / ".agent-rsi"

            # 1. Single-occurrence `inbox` technical observation -> silent staging (no L1 prompt)
            code1, out1, err1 = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "编码与审查",
                    "--signal",
                    "blindspot",
                    "--scenario",
                    "合并主线新增的正文过滤正则时虽无代码冲突，但误拦了新分支正常代码块。",
                    "--action",
                    "合并双方均改过文本过滤或校验链路的分支后，交叉核对过滤边界并补跑双方单测。",
                    "--target",
                    "inbox",
                ]
            )
            self.assertEqual(code1, 0, msg=err1)
            self.assertIn("[L1 静默暂存]", out1)
            self.assertIn("记入经验备忘", out1)
            self.assertIn("请勿在回复末尾附加 L1 尾注", out1)

            staged = rsi.read_jsonl(rsi_home / "learning" / "staged.jsonl")
            self.assertEqual(len(staged), 1)
            obs_id = staged[0]["id"]
            self.assertFalse(rsi.should_surface_l1_hint(staged[0]))

            # 2. Same `inbox` pattern recurs (hit_count >= 2) -> surface plain-Chinese L1 guidance
            code_bump, out_bump, err_bump = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--bump",
                    obs_id,
                ]
            )
            self.assertEqual(code_bump, 0, msg=err_bump)
            self.assertIn("[L1 提示指引]", out_bump)
            self.assertIn("因<当轮具体起因> → 后续<大白话可执行做法>", out_bump)
            self.assertIn("拟去向：记入经验备忘", out_bump)

            # 3. Direct user correction (`target=rule`) -> immediately surface plain-Chinese L1 guidance
            code2, out2, err2 = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "add",
                    "--category",
                    "协作与编排",
                    "--signal",
                    "correction",
                    "--scenario",
                    "用户明确要求实施前必须先落盘技术规范文档再派发子任务。",
                    "--action",
                    "方案确认后先编写正式技术规范文档，再派发执行并执行独立代码审查。",
                    "--target",
                    "rule",
                ]
            )
            self.assertEqual(code2, 0, msg=err2)
            self.assertIn("[L1 提示指引]", out2)
            self.assertIn("拟去向：写入个人全局规矩", out2)

            # 4. Rules & steward skill both enforce cause->action plain Chinese and Chinese target labels
            rules_text = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
            steward_text = (REPO_ROOT / "skills" / "rsi-steward" / "SKILL.md").read_text(encoding="utf-8")
            for doc in (rules_text, steward_text):
                self.assertIn("写入个人全局规矩", doc)
                self.assertIn("提炼为个人技能", doc)
                self.assertIn("写入当前项目约定", doc)
                self.assertIn("记入经验备忘", doc)
                self.assertNotIn("（建议去向：skill/rule/inbox/local）", doc)

    def test_design_director_builtin_skill_assets_and_multi_agent_mount(self) -> None:
        skill_dir = REPO_ROOT / "skills" / "design-director"
        skill_md = skill_dir / "SKILL.md"
        styles_md = skill_dir / "references" / "styles.md"
        checklist_md = skill_dir / "references" / "checklist.md"
        screenshot_mjs = skill_dir / "scripts" / "screenshot.mjs"

        for required in (skill_md, styles_md, checklist_md, screenshot_mjs):
            self.assertTrue(required.is_file(), msg=f"Missing design-director asset: {required}")

        raw = skill_md.read_text(encoding="utf-8")
        meta, _ = rsi.parse_frontmatter(raw)
        self.assertEqual(meta.get("name"), "design-director")
        self.assertTrue(meta.get("description"))
        self.assertLessEqual(len(raw.splitlines()), rsi.SKILL_SOFT_LINE_LIMIT)
        self.assertIn("design-director", rsi.CORE_ENGINE_SKILLS)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            engine = clone_repo_subset(base / "engine")
            fake_home = base / "home"
            fake_home.mkdir()
            rsi_home = fake_home / ".agent-rsi"

            code_b, _, err_b = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "bootstrap",
                    "--home",
                    str(fake_home),
                    "--agents",
                    "all",
                ]
            )
            self.assertEqual(code_b, 0, msg=err_b)

            for link_path in (
                fake_home / ".agents" / "skills" / "design-director",
                fake_home / ".claude" / "skills" / "design-director",
            ):
                self.assertTrue(
                    rsi.is_link_or_junction(link_path),
                    msg=f"Missing skill link: {link_path}",
                )
                self.assertTrue(
                    rsi.same_resolved_path(link_path, engine / "skills" / "design-director"),
                    msg=f"Unexpected target for {link_path}",
                )
            self.assertTrue(
                (
                    fake_home
                    / ".gemini"
                    / "config"
                    / "plugins"
                    / "agent-rsi"
                    / "skills"
                    / "design-director"
                    / "SKILL.md"
                ).is_file()
            )

            code_c, out_c, err_c = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "catalog",
                    "--home",
                    str(fake_home),
                    "--json",
                ]
            )
            self.assertEqual(code_c, 0, msg=err_c)
            cat_payload = json.loads(out_c)
            eff_ids = [s["id"] for s in cat_payload["effectiveSkills"]]
            self.assertIn("design-director", eff_ids)

            code_s, out_s, err_s = run_cli(
                [
                    "--root",
                    str(engine),
                    "--rsi-home",
                    str(rsi_home),
                    "selftest",
                    "--home",
                    str(fake_home),
                    "--json",
                ]
            )
            self.assertEqual(code_s, 0, msg=err_s)
            self.assertTrue(json.loads(out_s)["ok"])


if __name__ == "__main__":
    unittest.main()
