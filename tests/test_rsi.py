"""Unit tests for scripts/rsi.py (AgentRSI 2.0 CLI)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import rsi  # noqa: E402


def run_cli(argv: list[str], env_override: dict[str, str] | None = None) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    old_env = {}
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


def clone_repo_subset(dest: Path) -> Path:
    """Create a hermetic copy of repo files needed by rsi.py without .git."""
    for folder in ("rules", "learning", "skills", "templates", "site"):
        src = REPO_ROOT / folder
        if src.exists():
            shutil.copytree(
                src,
                dest / folder,
                ignore=shutil.ignore_patterns("*.local.*"),
            )
    for fname in ("AGENTS.md", "README.md", ".gitignore"):
        src_file = REPO_ROOT / fname
        if src_file.exists():
            shutil.copy2(src_file, dest / fname)
    return dest


class TestAgentRSI(unittest.TestCase):
    def test_real_repo_doctor_passes_cleanly(self) -> None:
        report = rsi.run_doctor(REPO_ROOT)
        self.assertTrue(report["ok"], msg=f"doctor errors: {report['errors']}")
        self.assertEqual(report["errorCount"], 0)
        self.assertEqual(report["warningCount"], 0)

    def test_render_consistency_and_idempotence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            code, out, err = run_cli(["--root", str(repo), "render"])
            self.assertEqual(code, 0, msg=err)
            self.assertIn("27 observations", out)

            inbox_1 = (repo / "learning" / "inbox.md").read_text(encoding="utf-8")
            js_1 = (repo / "site" / "ledger-data.js").read_text(encoding="utf-8")
            self.assertIn("window.AGENT_RSI_DATA = ", js_1)

            # Parse JS JSON payload cleanly
            payload_str = js_1.split("window.AGENT_RSI_DATA = ", 1)[1].rstrip().rstrip(";")
            payload = json.loads(payload_str)
            self.assertEqual(payload["stats"]["total"], 27)
            self.assertEqual(len(payload["observations"]), 27)
            self.assertEqual(len(payload["skills"]), 3)

            # Second render must be byte-for-byte identical
            code2, _, err2 = run_cli(["--root", str(repo), "render"])
            self.assertEqual(code2, 0, msg=err2)
            self.assertEqual(inbox_1, (repo / "learning" / "inbox.md").read_text(encoding="utf-8"))
            self.assertEqual(js_1, (repo / "site" / "ledger-data.js").read_text(encoding="utf-8"))

    def test_add_bump_promote_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            code, out, err = run_cli(
                [
                    "--root",
                    str(repo),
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
            local_rows = rsi.read_jsonl(repo / "learning" / "ledger.local.jsonl")
            self.assertEqual(len(local_rows), 1)
            obs_id = local_rows[0]["id"]
            self.assertEqual(local_rows[0]["status"], "observed")
            self.assertEqual(local_rows[0]["hit_count"], 1)
            self.assertEqual(local_rows[0]["private_refs"], ["internal-note-only"])

            # Bump hit_count -> recurring
            code, _, err = run_cli(["--root", str(repo), "add", "--bump", obs_id])
            self.assertEqual(code, 0, msg=err)
            local_rows = rsi.read_jsonl(repo / "learning" / "ledger.local.jsonl")
            self.assertEqual(local_rows[0]["hit_count"], 2)
            self.assertEqual(local_rows[0]["status"], "recurring")
            self.assertEqual(local_rows[0]["status_label"], "重复观察")

            # Promote into public ledger -> strips private_refs & re-renders
            code, _, err = run_cli(
                [
                    "--root",
                    str(repo),
                    "promote",
                    obs_id,
                    "--status",
                    "promoted",
                    "--promoted-to",
                    "skills/rsi-steward/SKILL.md",
                ]
            )
            self.assertEqual(code, 0, msg=err)
            public_rows = rsi.read_jsonl(repo / "learning" / "observations.jsonl")
            promoted = next(r for r in public_rows if r["id"] == obs_id)
            self.assertEqual(promoted["status"], "promoted")
            self.assertEqual(promoted["promoted_to"], "skills/rsi-steward/SKILL.md")
            self.assertNotIn("private_refs", promoted)
            self.assertIn(
                "多页签切换时未重置局部筛选状态",
                (repo / "learning" / "inbox.md").read_text(encoding="utf-8"),
            )

            # Doctor must still pass on the mutated temp repo
            self.assertTrue(rsi.run_doctor(repo)["ok"])

    def test_promote_blocks_sensitive_leak(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            synthetic_ticket = "ACME" + "-" + "404"
            code, _, _ = run_cli(
                [
                    "--root",
                    str(repo),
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
            obs_id = rsi.read_jsonl(repo / "learning" / "ledger.local.jsonl")[0]["id"]
            code_p, _, err_p = run_cli(["--root", str(repo), "promote", obs_id])
            self.assertNotEqual(code_p, 0)
            self.assertIn("ticket_key", err_p)

    def test_doctor_catches_synthetic_leaks_and_oversized_skill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            # Dynamically assemble synthetic leak fixtures so this test file stays 100% clean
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

            # Create an oversized SKILL.md (> 150 lines)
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
                code, out, err = run_cli(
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
                for comp in ("CardHeader(", "TabItem(", "Col(", "StepsItem(", "Form(", "FormControl(", "Buttons(", "SelectItem("):
                    self.assertIn(comp, tpl_src, msg=f"{tpl.name} missing {comp}")

            # Test --orca scratch dir output: unique <stem>-<6hex>.html & orca-chat-visuals frame CSS
            scratch_dir = out_dir / "orca-scratch"
            scratch_dir.mkdir()
            code_o, out_o, err_o = run_cli(
                ["render-ui", str(templates[0]), "--orca", "--title", "架构沙盘"],
                env_override={"ORCA_CHAT_SCRATCH_DIR": str(scratch_dir)},
            )
            self.assertEqual(code_o, 0, msg=err_o)
            m1 = re.search(r'::orca-visual\{file="(architecture-tradeoff-[0-9a-f]{6}\.html)" title="架构沙盘"\}', out_o)
            self.assertIsNotNone(m1, msg=f"Unexpected orca tag output: {out_o}")
            orca_file_1 = scratch_dir / m1.group(1)
            self.assertTrue(orca_file_1.exists())
            orca_html = orca_file_1.read_text(encoding="utf-8")
            self.assertIn("padding: 0; background: transparent;", orca_html)
            self.assertIn(".shell { max-width: none; margin: 0; }", orca_html)
            self.assertIn("position: static; margin-top: 12px;", orca_html)
            self.assertNotIn("position: fixed; left: 0; right: 0; bottom: 0;", orca_html)

            # Second --orca render in the same scratch dir must NOT overwrite the first visual
            code_o2, out_o2, err_o2 = run_cli(
                ["render-ui", str(templates[0]), "--orca", "--title", "架构沙盘"],
                env_override={"ORCA_CHAT_SCRATCH_DIR": str(scratch_dir)},
            )
            self.assertEqual(code_o2, 0, msg=err_o2)
            m2 = re.search(r'::orca-visual\{file="(architecture-tradeoff-[0-9a-f]{6}\.html)" title="架构沙盘"\}', out_o2)
            self.assertIsNotNone(m2, msg=f"Unexpected second orca tag output: {out_o2}")
            self.assertNotEqual(m1.group(1), m2.group(1))
            self.assertTrue(orca_file_1.exists())
            self.assertTrue((scratch_dir / m2.group(1)).exists())

            # Invalid .oui must fail cleanly
            bad_oui = out_dir / "broken.oui"
            bad_oui.write_text('root = Card([CardHeader("unclosed"\n', encoding="utf-8")
            code_b, _, err_b = run_cli(["render-ui", str(bad_oui), "--out", str(out_dir / "bad.html")])
            self.assertNotEqual(code_b, 0)
            self.assertIn("syntax validation failed", err_b)

    def test_dashboard_generates_local_html(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "repo")
            # Stage a local observation with XSS payload & generic angle brackets
            xss_scenario = '处理 Promise<Result> 时触发 <script>alert("xss")</script> 注入。'
            xss_action = '渲染前对 <img src=x onerror=alert(1)> 与 Promise<Result> 做 HTML 转义。'
            code_add, _, err_add = run_cli(
                [
                    "--root",
                    str(repo),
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

            out_html = Path(td) / "dash.local.html"
            code, _, err = run_cli(["--root", str(repo), "dashboard", "--out", str(out_html)])
            self.assertEqual(code, 0, msg=err)
            self.assertTrue(out_html.exists())
            text = out_html.read_text(encoding="utf-8")
            self.assertIn("AgentRSI 本地复盘与健康看板", text)
            self.assertIn("OBS-20261211-01", text)
            # Must never emit unescaped <script>alert or raw HTML tags in payload or rendering
            self.assertNotIn("<script>alert", text)
            self.assertNotIn("<img src=x", text)
            self.assertIn("function esc(val)", text)
            self.assertIn("esc(c.scenario)", text)
            self.assertIn("esc(c.action)", text)
            self.assertIn("esc(o.scenario)", text)
            self.assertIn("esc(o.action)", text)
            # Embedded JSON must still decode back to the exact original strings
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
            repo = clone_repo_subset(base / "canonical-toolbox")
            stale_clone = clone_repo_subset(base / "stale-toolbox")
            fake_home = base / "home"
            fake_home.mkdir()

            # Pre-populate existing AGY config.json (must preserve unrelated keys!)
            agy_cfg = fake_home / ".gemini" / "config" / "config.json"
            agy_cfg.parent.mkdir(parents=True, exist_ok=True)
            agy_cfg.write_text(
                json.dumps({"theme": "dark", "plugins": {"other-plugin": {"enabled": True}}}),
                encoding="utf-8",
            )

            # Pre-populate Codex AGENTS.md with user private rules + legacy middle section + trailing section
            codex_md = fake_home / ".codex" / "AGENTS.md"
            codex_md.parent.mkdir(parents=True, exist_ok=True)
            codex_md.write_text(
                "# My Private Rules\n\n- Keep this private preference.\n\n"
                "## 工作习惯与经验沉淀\n\nLegacy block to replace.\n\n"
                "## Another User Rule\n\n- Keep this trailing section after sync.\n",
                encoding="utf-8",
            )

            # Create a split-brain skill link pointing to stale_clone
            stale_skill_link = fake_home / ".agents" / "skills" / "jira-issue-delivery"
            rsi.create_dir_link(
                stale_skill_link, stale_clone / "skills" / "jira-issue-delivery"
            )

            # Also create ~/.cursor so cursor gets linked automatically
            (fake_home / ".cursor").mkdir()

            # Dry-run first must NOT mutate config or links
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

            # Real sync into hermetic fake_home
            code, _, err = run_cli(
                ["--root", str(repo), "sync", "--home", str(fake_home)]
            )
            self.assertEqual(code, 0, msg=err)

            # Verify AGY plugin link + preserved config.json
            agy_link = fake_home / ".gemini" / "config" / "plugins" / "agent-toolbox"
            self.assertTrue(rsi.is_link_or_junction(agy_link))
            self.assertTrue(rsi.same_resolved_path(agy_link, repo))
            merged_cfg = json.loads(agy_cfg.read_text(encoding="utf-8"))
            self.assertEqual(merged_cfg["theme"], "dark")
            self.assertTrue(merged_cfg["plugins"]["other-plugin"]["enabled"])
            self.assertTrue(merged_cfg["plugins"]["agent-toolbox"]["enabled"])

            # Verify Codex split-brain repointed + private rules preserved + legacy replaced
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

            # Verify Claude Code skill links + CLAUDE.md
            claude_md = fake_home / ".claude" / "CLAUDE.md"
            self.assertTrue(claude_md.exists())
            self.assertIn(rsi.FENCE_BEGIN, claude_md.read_text(encoding="utf-8"))
            self.assertTrue(
                rsi.same_resolved_path(
                    fake_home / ".claude" / "skills" / "openui-workbench",
                    repo / "skills" / "openui-workbench",
                )
            )

            # Verify Cursor plugin mount
            cursor_link = fake_home / ".cursor" / "plugins" / "local" / "agent-toolbox"
            self.assertTrue(rsi.same_resolved_path(cursor_link, repo))

            # Status against fake_home should now report installed for all 4 agents
            status = rsi.build_status_report(repo, fake_home)
            for agent in ("agy", "codex", "claude", "cursor"):
                self.assertEqual(status["agents"][agent]["state"], "installed", msg=agent)

    def test_init_fork_resets_temp_repo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = clone_repo_subset(Path(td) / "forked")
            (repo / "learning" / "ledger.local.jsonl").write_text('{"id":"OBS-1"}\n', encoding="utf-8")

            # Refuses without --yes
            code_no, _, _ = run_cli(["--root", str(repo), "init-fork"])
            self.assertNotEqual(code_no, 0)

            # Resets with --yes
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
        # Second merge with fences present must remain idempotent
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
        codex_plugin = json.loads(
            (REPO_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        default_prompt = codex_plugin["interface"]["defaultPrompt"]
        self.assertIsInstance(default_prompt, list)
        self.assertEqual(len(default_prompt), 3)
        self.assertEqual(default_prompt, root_plugin["suggestedPrompts"])

        pages_yml = (REPO_ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn("timeout-minutes: 10", pages_yml)

        install_ps1 = (REPO_ROOT / "scripts" / "install.ps1").read_text(encoding="utf-8")
        self.assertIn('--version', install_ps1)
        self.assertIn('$LASTEXITCODE -eq 0', install_ps1)


if __name__ == "__main__":
    unittest.main()
