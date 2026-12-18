#!/usr/bin/env python3
"""Unit tests for the Second Brain starter tools and bootstrapper."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

import body_hash  # noqa: E402
import brain_mcp  # noqa: E402
import frontmatter  # noqa: E402
import init_vault  # noqa: E402
import manifest  # noqa: E402
import vault_check  # noqa: E402


class SecondBrainTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.vault = self.root / "MyBrain"
        self.audit_log = self.root / "audit.jsonl"
        os.environ["BRAIN_AUDIT_LOG"] = str(self.audit_log)
        os.environ["BRAIN_DISABLE_QMD"] = "1"

    def tearDown(self) -> None:
        os.environ.pop("BRAIN_AUDIT_LOG", None)
        os.environ.pop("BRAIN_DISABLE_QMD", None)
        self.tmp.cleanup()

    def _scaffold(
        self,
        *,
        vault: Path | None = None,
        with_feeds: bool = True,
        with_working: bool = True,
        wire_mcp: bool = False,
        extra_args: list[str] | None = None,
    ) -> int:
        argv = [
            "--apply",
            "--vault",
            str(vault or self.vault),
            "--owner",
            "Alex Rivera",
            "--domains",
            "personal,work",
            "--home",
            str(self.home),
        ]
        if with_feeds:
            argv.append("--with-feeds")
        if with_working:
            argv.append("--with-working-files")
        if wire_mcp:
            argv.append("--wire-mcp")
        if extra_args:
            argv.extend(extra_args)
        return init_vault.main(argv)

    def test_init_vault_toml_preservation_non_ascii_and_partial_apply_guard(self) -> None:
        t3_cfg = self.home / ".t3" / "userdata" / "settings.json"
        t3_cfg.parent.mkdir(parents=True)
        t3_cfg.write_text(json.dumps({"theme": "dark"}) + "\n", encoding="utf-8")
        os.chmod(t3_cfg, 0o600)

        codex_cfg = self.home / ".codex" / "config.toml"
        codex_cfg.parent.mkdir(parents=True)
        codex_cfg.write_text(
            'model = "gpt"\n\n[mcp_servers.brain]\ncommand = "old"\nargs = []\n\n'
            '[mcp_servers.other]\ncommand = "keep-me"\nargs = ["ok"]\n\n'
            '[projects."/tmp/demo"]\ntrust_level = "trusted"\n',
            encoding="utf-8",
        )

        ag_cfg = self.home / ".gemini" / "config" / "mcp_config.json"
        ag_cfg.parent.mkdir(parents=True)
        ag_cfg.write_text("{}\n", encoding="utf-8")

        desktop_cfg = self.home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
        desktop_cfg.parent.mkdir(parents=True)
        # Broken JSON must abort BEFORE Codex is modified
        desktop_cfg.write_text("", encoding="utf-8")

        non_ascii_vault = self.root / "josé-brain"
        rc_fail = self._scaffold(vault=non_ascii_vault, wire_mcp=True)
        self.assertEqual(rc_fail, 1)
        self.assertIn('command = "old"', codex_cfg.read_text(encoding="utf-8"))
        self.assertFalse(non_ascii_vault.exists())

        # Fix desktop JSON and run twice (including non-ASCII path + --force-templates)
        desktop_cfg.write_text("{}\n", encoding="utf-8")
        self.assertEqual(self._scaffold(vault=non_ascii_vault, wire_mcp=True), 0)
        self.assertEqual(stat.S_IMODE(t3_cfg.stat().st_mode), 0o600)

        # Codex trailing sections MUST survive intact
        codex_text = codex_cfg.read_text(encoding="utf-8")
        self.assertEqual(codex_text.count("[mcp_servers.brain]"), 1)
        self.assertIn("[mcp_servers.other]", codex_text)
        self.assertIn('command = "keep-me"', codex_text)
        self.assertIn('[projects."/tmp/demo"]', codex_text)
        self.assertIn("--qmd-index", codex_text)

        # Customize working file, then re-run with --force-templates -> working file MUST NOT be wiped
        focus = non_ascii_vault / "- FOCUS -.md"
        focus.write_text("# My real priorities\n", encoding="utf-8")
        self.assertEqual(
            self._scaffold(vault=non_ascii_vault, wire_mcp=True, extra_args=["--force-templates"]),
            0,
        )
        self.assertEqual(focus.read_text(encoding="utf-8"), "# My real priorities\n")
        codex_text_2 = codex_cfg.read_text(encoding="utf-8")
        self.assertIn("[mcp_servers.other]", codex_text_2)
        self.assertIn('[projects."/tmp/demo"]', codex_text_2)

        # Verify every shipped category note embeds an existing .base file
        for cat_file in (non_ascii_vault / "Categories").glob("*.md"):
            text = cat_file.read_text(encoding="utf-8")
            links = frontmatter.extract_wikilinks(text)
            self.assertTrue(links, f"{cat_file.name} missing base embed")
            for target in links:
                self.assertTrue(
                    (non_ascii_vault / "Templates" / "Bases" / target).is_file(),
                    f"Missing base file {target} referenced by {cat_file.name}",
                )

        # Verify backups directory is mode 700 and preserves distinct runs
        backups_root = self.home / ".local" / "state" / "second-brain" / "backups"
        backup_dirs = list(backups_root.iterdir())
        self.assertGreaterEqual(len(backup_dirs), 2)
        self.assertEqual(stat.S_IMODE(backup_dirs[0].stat().st_mode), 0o700)

    def test_body_hash_allows_move_ignores_working_files_and_catches_prose_edit(self) -> None:
        self.assertEqual(self._scaffold(), 0)
        capture = self.vault / "Inbox" / "Idea.md"
        capture.write_text("---\ntags: [inbox]\ncreated: 2026-06-01\n---\n\nOriginal human thought.\n", encoding="utf-8")
        secret_cap = self.vault / "Inbox" / "UltraSecretTitle.md"
        secret_cap.write_text("---\nsensitivity: private\n---\n\nHidden.\n", encoding="utf-8")

        snap_file = self.vault / ".wire" / "snap.json"
        self.assertEqual(body_hash.main(["snapshot", "--vault", str(self.vault), "--out", str(snap_file)]), 0)
        self.assertNotIn("UltraSecretTitle", snap_file.read_text(encoding="utf-8"))

        # Owner editing TODOS.md mid-run must NOT trip body_hash gate
        (self.vault / "TODOS.md").write_text("# Todos\n\n- [x] Done\n", encoding="utf-8")

        # Lossless move from Inbox -> Notes with updated frontmatter must PASS
        wired = self.vault / "Notes" / "Idea.md"
        wired.write_text(
            '---\ncategories: ["[[Evergreen]]"]\ndescription: "A note."\ncreated: 2026-06-01\nwired: 2026-06-02\n---\n\nOriginal human thought.\n',
            encoding="utf-8",
        )
        capture.unlink()
        self.assertEqual(body_hash.main(["compare", str(snap_file), "--vault", str(self.vault)]), 0)

        # Editing a single byte of body prose must FAIL
        wired.write_text(
            '---\ncategories: ["[[Evergreen]]"]\ndescription: "A note."\ncreated: 2026-06-01\nwired: 2026-06-02\n---\n\nOriginal human thought!\n',
            encoding="utf-8",
        )
        self.assertEqual(body_hash.main(["compare", str(snap_file), "--vault", str(self.vault)]), 1)

    def test_sensitivity_private_yaml_variants_and_crlf_preservation(self) -> None:
        variants = [
            "\ufeff---\nsensitivity: private\n---\nBody\n",
            "---\nsensitivity:\n- private\n---\nBody\n",
            "---\nSensitivity: Private\n---\nBody\n",
            '---\nsensitivity: "private" # owner note\n---\nBody\n',
            '---\n"sensitivity": private\n---\nBody\n',
            "---\nsensitivity: normal\nsensitivity: private\n---\nBody\n",
            "---\nsensitivity: private\nBody without closing fence\n",
        ]
        for idx, raw in enumerate(variants):
            self.assertTrue(frontmatter.has_raw_private_marker(raw), f"Variant {idx} failed fail-closed private check")

        # CRLF body bytes must survive update_frontmatter_fields intact
        self.assertEqual(self._scaffold(), 0)
        crlf_note = self.vault / "Wiki" / "concepts" / "CRLF.md"
        crlf_note.write_bytes(b"---\r\ngenerated: true\r\ntags: [wiki]\r\n---\r\n\r\nLine one.\r\nLine two.\r\n")
        before_hash = frontmatter.body_sha256(crlf_note)
        frontmatter.update_frontmatter_fields(crlf_note, {"checked": "2026-06-01", "verified_hash": "abc123"})
        self.assertEqual(frontmatter.body_sha256(crlf_note), before_hash)
        self.assertIn(b"Line one.\r\nLine two.\r\n", crlf_note.read_bytes())

    def test_vault_check_privacy_symlinks_collisions_staleness_and_stamping(self) -> None:
        self.assertEqual(self._scaffold(), 0)
        code, report = vault_check.run_checks(self.vault, dry_run=True)
        self.assertEqual(code, 0, report)

        # Public source note + Private note sharing same stem (Daily/2026-06-01.md vs Private/2026-06-01.md)
        (self.vault / "Daily" / "2026-06-01.md").write_text(
            '---\ncategories: ["[[Reflections]]"]\ncreated: 2026-06-01\nwired: 2026-06-01\n---\n\nGood day.\n',
            encoding="utf-8",
        )
        (self.vault / "Private" / "2026-06-01.md").write_text("---\ncreated: 2026-06-01\n---\n\nSecret.\n", encoding="utf-8")
        wiki_daily = self.vault / "Wiki" / "concepts" / "Routine.md"
        wiki_daily.write_text(
            '---\ngenerated: true\ntags: [wiki]\nsources:\n  - "[[2026-06-01]]"\n---\n\nGood routine ([[2026-06-01]]).\n',
            encoding="utf-8",
        )
        code, report = vault_check.run_checks(self.vault, dry_run=False, stamp=True)
        self.assertEqual(code, 0, report)
        self.assertIn("checked: ", wiki_daily.read_text(encoding="utf-8"))

        # Malformed private-marked Inbox capture must NOT leak its filename without --verbose
        bad_inbox = self.vault / "Inbox" / "TopSecretBrokenYaml.md"
        bad_inbox.write_text("---\nsensitivity: private\nbroken line without colon\n---\n\nSecret.\n", encoding="utf-8")
        code, report = vault_check.run_checks(self.vault, dry_run=True, verbose=False)
        self.assertEqual(code, 0, report)
        self.assertNotIn("TopSecretBrokenYaml", report)
        bad_inbox.unlink()

        # Directory symlink Notes/link -> ../Private must FAIL private-placement
        dir_link = self.vault / "Notes" / "link"
        dir_link.symlink_to(self.vault / "Private")
        code, report = vault_check.run_checks(self.vault, dry_run=True, verbose=False)
        self.assertEqual(code, 1)
        self.assertIn("private-placement", report)
        dir_link.unlink()

        # --record-compiled normalizes case and rejects non-source notes
        self.assertEqual(vault_check.record_compiled_note(self.vault, "daily/2026-06-01.md"), 0)
        self.assertEqual(vault_check.record_compiled_note(self.vault, "Wiki/concepts/Routine.md"), 1)
        (self.vault / "Daily" / "2026-06-01.md").write_text(
            '---\ncategories: ["[[Reflections]]"]\ncreated: 2026-06-01\nwired: 2026-06-01\n---\n\nEdited day.\n',
            encoding="utf-8",
        )
        _, stale_report = vault_check.run_checks(self.vault, dry_run=True)
        self.assertIn("wiki-stale", stale_report)
        self.assertIn("Wiki/concepts/Routine.md", stale_report)

    def test_brain_mcp_security_boundaries_redaction_qmd_and_unicode(self) -> None:
        self.assertEqual(self._scaffold(), 0)
        tok_ghp = "ghp_" + "A1B2C3D4E5F6G7H8I9J0K1L2M3"
        tok_stripe = "sk_live_" + "1234567890abcdef123456"
        tok_hf = "hf_" + "AbCdEfGhIjKlMnOpQrStUvWx"
        pem = "-----BEGIN PRIVATE KEY-----\nLINE1\n\nLINE2\n-----END PRIVATE KEY-----"
        note_body = (
            f"The secret: consistency beats speed.\n"
            f"DB_PASSWORD=supersecretvalue123\n"
            f'STRIPE_API_KEY={tok_stripe}\n'
            f'{{"password": "jsonsecretvalue123"}}\n'
            f"Token: {tok_ghp} and {tok_hf}\n"
            f"Космос и батареи for solar project.\n\n{pem}\n"
        )
        (self.vault / "Notes" / "Solar Project.md").write_text(
            f'---\ncategories: ["[[Projects]]"]\ndescription: "Roof battery study."\ncreated: 2026-06-10\n---\n\n{note_body}',
            encoding="utf-8",
        )
        priv = self.vault / "Private" / "Tax Return.md"
        priv.write_text("---\ncreated: 2026-06-10\n---\n\nPrivate solar rebate.\n", encoding="utf-8")
        (self.vault / "Inbox" / "Archive" / "Withdrawn.md").write_text("Withdrawn text.\n", encoding="utf-8")
        (self.vault / "Messages" / "Alice week.md").write_text(
            "---\nsource: message\ncreated: 2026-06-15\n---\n\nChat about battery.\n",
            encoding="utf-8",
        )

        # Directory symlink into Private/ and hardlink from Private/
        dir_link = self.vault / "Notes" / "priv_dir"
        dir_link.symlink_to(self.vault / "Private")
        hardlink = self.vault / "Notes" / "HardLeaked.md"
        os.link(priv, hardlink)

        code_srv = brain_mcp.BrainServer(self.vault, profile="code", qmd_index="mybrain")
        desk_srv = brain_mcp.BrainServer(self.vault, profile="desktop", qmd_index="mybrain")

        # High #2, #3, #4, Medium #8: all blocked fail-closed
        self.assertIn("Refused", code_srv.call_tool("read", {"path": "Notes/priv_dir/Tax Return.md"}))
        self.assertIn("Refused", code_srv.call_tool("read", {"path": "Notes/HardLeaked.md"}))
        self.assertNotIn("Private solar rebate", code_srv.call_tool("search", {"query": "rebate"}))
        self.assertIn("Refused", code_srv.call_tool("read", {"path": ".git/config"}))
        self.assertIn("Refused", code_srv.call_tool("read", {"path": "tools/brain_mcp.py"}))
        self.assertIn("Refused", code_srv.call_tool("read", {"path": "Inbox/Archive/Withdrawn.md"}))
        self.assertIn("Refused", desk_srv.call_tool("read", {"path": "messages/Alice week.md"}))
        self.assertIn("Refused", desk_srv.call_tool("read", {"path": "Notes/../Messages/Alice week.md"}))

        dir_link.unlink()
        hardlink.unlink()

        # Secret redaction checks (including multiline PEM + no false positive on plain prose)
        read_out = code_srv.call_tool("read", {"path": "Notes/Solar Project.md"})
        self.assertIn("The secret: consistency beats speed.", read_out)
        self.assertNotIn("supersecretvalue123", read_out)
        self.assertNotIn("jsonsecretvalue123", read_out)
        self.assertNotIn(tok_ghp, read_out)
        self.assertNotIn(tok_stripe, read_out)
        self.assertNotIn(tok_hf, read_out)
        self.assertNotIn("LINE2", read_out)
        self.assertIn("[REDACTED PRIVATE KEY]", read_out)

        # Multiline PEM body is redacted before indexing and excerpting (no side-channel match or leak)
        search_pem = code_srv.call_tool("search", {"query": "LINE2"})
        self.assertIn("No matching notes found.", search_pem)
        search_solar = code_srv.call_tool("search", {"query": "solar"})
        self.assertNotIn("LINE2", search_solar)
        self.assertNotIn("supersecretvalue123", search_solar)

        # Unicode / Cyrillic search works
        cyr_out = code_srv.call_tool("search", {"query": "Космос"})
        self.assertIn("Solar Project", cyr_out)

        # qmd:// URI resolution + option injection protection
        (self.vault / "Wiki" / "concepts" / "Solar.md").write_text(
            '---\ngenerated: true\ntags: [wiki]\nsources:\n  - "[[Solar Project]]"\n---\n\nWiki solar.\n',
            encoding="utf-8",
        )
        self.assertEqual(
            brain_mcp._resolve_qmd_item_path("qmd://sources/Notes/Solar Project.md?index=mybrain", self.vault),
            (self.vault / "Notes" / "Solar Project.md").resolve(),
        )
        self.assertEqual(
            brain_mcp._resolve_qmd_item_path("qmd://wiki/concepts/Solar.md?index=mybrain", self.vault),
            (self.vault / "Wiki" / "concepts" / "Solar.md").resolve(),
        )
        self.assertIsNone(brain_mcp._resolve_qmd_item_path("qmd://sources/../../etc/passwd", self.vault))

        # Mock qmd CLI execution with `--` option terminator
        os.environ.pop("BRAIN_DISABLE_QMD", None)
        fake_proc = mock.Mock(
            returncode=0,
            stdout=json.dumps([{"file": "qmd://sources/Notes/Solar Project.md?index=mybrain"}]),
        )
        with mock.patch("brain_mcp.shutil.which", return_value="/usr/local/bin/qmd"), mock.patch.object(
            Path, "exists", return_value=True
        ), mock.patch("brain_mcp.subprocess.run", return_value=fake_proc) as run_mock:
            res = brain_mcp._try_qmd_search(self.vault, "--json", "mybrain", "sources", 5)
            self.assertEqual(res, [(self.vault / "Notes" / "Solar Project.md").resolve()])
            called_cmd = run_mock.call_args[0][0]
            self.assertIn("--", called_cmd)
            self.assertEqual(called_cmd[-1], "--json")
        os.environ["BRAIN_DISABLE_QMD"] = "1"

        # Unknown tool name never leaks caller string into audit log
        code_srv.call_tool("secret_caller_tool_name", {})
        audit_text = self.audit_log.read_text(encoding="utf-8")
        self.assertNotIn("secret_caller_tool_name", audit_text)
        self.assertIn('"tool": "unknown"', audit_text)


if __name__ == "__main__":
    unittest.main()
