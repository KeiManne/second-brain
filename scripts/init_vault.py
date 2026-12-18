#!/usr/bin/env python3
"""Bootstrap and wire a personalised Second Brain vault safely.

Zero external dependencies (Python 3.9+ stdlib only, macOS/Linux).
Guarantees:
  - Read-only `--inspect` reports installed harnesses, Obsidian, git, Node, and qmd.
  - `--dry-run` validates target harness configs and previews every change before writing.
  - `--apply` never overwrites user notes or working files, backs up every modified
    file (including replaced templates/tools and harness configs) into a unique mode-700
    backup folder, and preserves existing file permissions.

Usage:
  python3 scripts/init_vault.py --inspect
  python3 scripts/init_vault.py --dry-run --vault ~/Documents/Brain --owner "Alex Rivera"
  python3 scripts/init_vault.py --apply --vault ~/Documents/Brain --owner "Alex Rivera" --wire-mcp
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ROOT = REPO_ROOT / "vault-template"
TOOLS_ROOT = REPO_ROOT / "tools"
TOOL_FILES = ("frontmatter.py", "body_hash.py", "vault_check.py", "manifest.py", "brain_mcp.py")
CORE_DIRS = (
    "Inbox",
    "Inbox/Archive",
    "Notes",
    "Sources",
    "Meetings",
    "Daily",
    "Attachments",
    "Private",
    "Wiki/concepts",
    "Wiki/entities",
    "Wiki/syntheses",
    "Wiki/drafts",
    "Wiki/observations",
)
FEED_DIRS = ("Voice", "Sessions", "Messages")
REQUIRED_GITIGNORE_LINES = (
    ".DS_Store",
    "__pycache__/",
    "*.pyc",
    ".wire/",
    "Wiki/health.md",
    ".obsidian/workspace*.json",
    ".obsidian/plugins/*/main.js",
)


def _home(override: str | None) -> Path:
    return Path(override).expanduser().resolve() if override else Path.home().resolve()


def _render_template(text: str, mapping: dict[str, str]) -> str:
    out = text
    for key, val in mapping.items():
        out = out.replace("{{" + key + "}}", val)
    return out


def _backup_file(src: Path, backup_dir: Path, home: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(backup_dir, 0o700)
    try:
        rel = src.relative_to(home)
    except ValueError:
        rel = Path("_external") / src.name
    dst = backup_dir / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst


def _write_preserve_mode(path: Path, content: str) -> None:
    mode = None
    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if mode is not None:
        os.chmod(path, mode)


def _upsert_toml_mcp_section(text: str, server_name: str, command: str, args: list[str]) -> str:
    """Replace only the [mcp_servers.<name>] section without touching following sections."""
    header = f"[mcp_servers.{server_name}]"
    args_json = json.dumps(args)
    block = f"{header}\ncommand = {json.dumps(command)}\nargs = {args_json}\n"
    # Match strictly line-by-line (no DOTALL) until the next section header `[...]`
    pattern = re.compile(
        rf"(?m)^[ \t]*\[mcp_servers\.{re.escape(server_name)}\][^\n]*\n(?:(?!^[ \t]*\[)[^\n]*\n?)*"
    )
    if pattern.search(text):
        return pattern.sub(lambda _m: block, text, count=1)
    sep = "" if (not text or text.endswith("\n\n")) else ("\n" if text.endswith("\n") else "\n\n")
    return text + sep + block


def _pick_python_executable() -> str:
    """Prefer sys.executable when resolvable, falling back to a working python3 on PATH."""
    if sys.executable and Path(sys.executable).exists():
        return sys.executable
    found = shutil.which("python3")
    return found or "python3"


def _load_json_config_checked(path: Path, label: str) -> tuple[dict[str, Any] | None, str | None]:
    """Validate an existing JSON config up front so --apply never fails halfway through."""
    if not path.exists():
        return {}, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"Invalid JSON in {label} ({path}): {exc}"
    if not isinstance(data, dict):
        return None, f"Expected a JSON object in {label} ({path})"
    return data, None


def inspect_machine(home: Path) -> dict[str, object]:
    return {
        "python": sys.version.split()[0],
        "python_executable": _pick_python_executable(),
        "git": bool(shutil.which("git")),
        "node": bool(shutil.which("node")),
        "qmd": bool(shutil.which("qmd")),
        "obsidian_app": Path("/Applications/Obsidian.app").exists(),
        "harnesses": {
            "t3_code": (home / ".t3" / "userdata" / "settings.json").exists(),
            "claude_code": (home / ".claude").exists() or bool(shutil.which("claude")),
            "codex": (home / ".codex").exists(),
            "antigravity": (home / ".gemini").exists(),
            "claude_desktop": (
                home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
            ).exists(),
        },
        "existing_qmd_configs": sorted(p.name for p in (home / ".config" / "qmd").glob("*.yml"))
        if (home / ".config" / "qmd").exists()
        else [],
    }


def plan_and_apply(args: argparse.Namespace) -> int:
    home = _home(args.home)
    if args.inspect:
        print(json.dumps(inspect_machine(home), indent=2))
        return 0

    vault = Path(args.vault).expanduser().resolve()
    owner = args.owner.strip() or "Your Name"
    vault_name = args.vault_name.strip() or vault.name
    domains = [d.strip() for d in args.domains.split(",") if d.strip()] or ["personal", "work"]
    qmd_index = re.sub(r"[^a-z0-9_-]+", "-", vault_name.lower()).strip("-") or "brain"
    today = dt.date.today().isoformat()

    mapping = {
        "OWNER_NAME": owner,
        "OWNER_NAME_YAML": json.dumps(owner),
        "VAULT_NAME": vault_name,
        "DOMAINS": " / ".join(domains),
        "DOMAINS_LIST": ", ".join(f"`{d}`" for d in domains),
        "QMD_INDEX": qmd_index,
        "VAULT_PATH": str(vault),
        "VAULT_PATH_YAML": json.dumps(str(vault)),
        "VAULT_WIKI_PATH_YAML": json.dumps(str(vault / "Wiki")),
        "TODAY": today,
        "WRITING_STYLE_HINT": args.style_skill.strip() or "Write in plain, direct third-person prose with zero filler.",
    }

    # Pre-validate all harness JSON configs before touching disk (prevents partial apply)
    t3_settings = home / ".t3" / "userdata" / "settings.json"
    codex_toml = home / ".codex" / "config.toml"
    ag_mcp = home / ".gemini" / "config" / "mcp_config.json"
    desktop_cfg = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"

    wire_t3 = args.wire_mcp and not args.skip_t3_mcp and t3_settings.exists()
    wire_codex = args.wire_mcp and not args.no_codex and ((home / ".codex").exists() or args.codex)
    wire_ag = args.wire_mcp and not args.no_antigravity and ((home / ".gemini").exists() or args.antigravity)
    wire_desktop = args.wire_mcp and not args.no_claude_desktop and (args.claude_desktop or desktop_cfg.exists())

    parsed_configs: dict[str, dict[str, Any]] = {}
    validation_errors: list[str] = []
    for key, enabled, cfg_path, label in (
        ("t3", wire_t3, t3_settings, "T3 Code settings.json"),
        ("ag", wire_ag, ag_mcp, "Antigravity mcp_config.json"),
        ("desktop", wire_desktop, desktop_cfg, "Claude Desktop claude_desktop_config.json"),
    ):
        if enabled:
            data, err = _load_json_config_checked(cfg_path, label)
            if err:
                validation_errors.append(err)
            elif data is not None:
                parsed_configs[key] = data

    if validation_errors:
        for err in validation_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        print("Aborted before writing any files.", file=sys.stderr)
        return 1

    actions: list[str] = []
    apply = bool(args.apply)
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = home / ".local" / "state" / "second-brain" / "backups" / ts

    # 1. Core + optional feed directories
    dirs = (
        list(CORE_DIRS)
        + (list(FEED_DIRS) if args.with_feeds else [])
        + ["Categories", "Templates/Bases", "tools", "tools/qmd"]
    )
    for rel_d in dirs:
        target = vault / rel_d
        if not target.exists():
            actions.append(f"mkdir {target}")
            if apply:
                target.mkdir(parents=True, exist_ok=True)

    # 2. System templates (eligible for --force-templates with backup)
    system_templates = [
        (TEMPLATE_ROOT / "AGENTS.md.tmpl", vault / "AGENTS.md"),
        (TEMPLATE_ROOT / "CLAUDE.md.tmpl", vault / "CLAUDE.md"),
        (TEMPLATE_ROOT / "qmd" / "brain.yml.tmpl", vault / "tools" / "qmd" / f"{qmd_index}.yml"),
    ]
    if args.with_feeds:
        system_templates.append(
            (TEMPLATE_ROOT / "qmd" / "brain-feeds.yml.tmpl", vault / "tools" / "qmd" / f"{qmd_index}-feeds.yml")
        )

    for src, dst in system_templates:
        if not src.exists():
            continue
        if dst.exists() and not args.force_templates:
            actions.append(f"keep existing {dst}")
            continue
        label = "replace (backup)" if dst.exists() else "write"
        actions.append(f"{label} {dst}")
        if apply:
            if dst.exists():
                _backup_file(dst, backup_dir, home)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(_render_template(src.read_text(encoding="utf-8"), mapping), encoding="utf-8")

    # 3. Working files (NEVER overwritten even with --force-templates)
    if args.with_working_files:
        for src, dst in (
            (TEMPLATE_ROOT / "FOCUS.md.tmpl", vault / "- FOCUS -.md"),
            (TEMPLATE_ROOT / "TODOS.md.tmpl", vault / "TODOS.md"),
        ):
            if dst.exists():
                actions.append(f"keep existing {dst}")
                continue
            actions.append(f"write {dst}")
            if apply:
                dst.write_text(_render_template(src.read_text(encoding="utf-8"), mapping), encoding="utf-8")

    # 4. Copy static vault-template folders without overwriting existing notes
    for sub in ("Categories", "Templates", "Wiki"):
        src_dir = TEMPLATE_ROOT / sub
        if not src_dir.exists():
            continue
        for src in sorted(src_dir.rglob("*")):
            if src.is_dir():
                continue
            rel = src.relative_to(TEMPLATE_ROOT)
            dst = vault / rel
            if dst.exists():
                actions.append(f"keep existing {dst}")
                continue
            actions.append(f"copy {dst}")
            if apply:
                dst.parent.mkdir(parents=True, exist_ok=True)
                content = _render_template(src.read_text(encoding="utf-8"), mapping)
                dst.write_text(content, encoding="utf-8")

    # 5. Install or update Python tools (backing up any existing tool file that differs)
    for tool_name in TOOL_FILES:
        src = TOOLS_ROOT / tool_name
        dst = vault / "tools" / tool_name
        if dst.exists():
            if dst.read_bytes() == src.read_bytes():
                actions.append(f"keep unchanged tool {dst}")
                continue
            actions.append(f"replace tool (backup) {dst}")
            if apply:
                _backup_file(dst, backup_dir, home)
                shutil.copy2(src, dst)
                os.chmod(dst, 0o755)
        else:
            actions.append(f"install tool {dst}")
            if apply:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                os.chmod(dst, 0o755)

    # 6. Create or amend vault .gitignore so .wire/ and Wiki/health.md stay untracked
    gitignore = vault / ".gitignore"
    if not gitignore.exists():
        actions.append(f"write {gitignore}")
        if apply:
            gitignore.write_text("\n".join(REQUIRED_GITIGNORE_LINES) + "\n", encoding="utf-8")
    else:
        existing_text = gitignore.read_text(encoding="utf-8", errors="replace")
        existing_lines = {ln.strip() for ln in existing_text.splitlines()}
        missing = [ln for ln in REQUIRED_GITIGNORE_LINES if ln not in existing_lines]
        if missing:
            actions.append(f"amend {gitignore} (+{len(missing)} ignore rule(s))")
            if apply:
                _backup_file(gitignore, backup_dir, home)
                sep = "" if (not existing_text or existing_text.endswith("\n")) else "\n"
                gitignore.write_text(existing_text + sep + "\n".join(missing) + "\n", encoding="utf-8")

    # 7. Initialize local git repo if missing
    if not (vault / ".git").exists():
        actions.append(f"git init {vault}")
        if apply and shutil.which("git"):
            subprocess.run(["git", "init", "-q"], cwd=vault, check=False)

    # 8. Optional read-only Brain MCP wiring across validated harnesses
    py_exe = _pick_python_executable()
    brain_script = str(vault / "tools" / "brain_mcp.py")
    mcp_args_code = ["-B", brain_script, "serve", "--vault", str(vault), "--profile", "code", "--qmd-index", qmd_index]
    mcp_args_desktop = ["-B", brain_script, "serve", "--vault", str(vault), "--profile", "desktop", "--qmd-index", qmd_index]

    if wire_t3:
        data = parsed_configs["t3"]
        exists_entry = "brain" in (data.get("mcpServers") or {})
        verb = "update existing 'brain' entry (backup)" if exists_entry else "wire 'brain' MCP (backup)"
        actions.append(f"{verb} in {t3_settings}")
        if apply:
            _backup_file(t3_settings, backup_dir, home)
            data.setdefault("mcpServers", {})["brain"] = {
                "enabled": True,
                "transport": {"type": "stdio", "command": py_exe, "args": mcp_args_code},
            }
            _write_preserve_mode(t3_settings, json.dumps(data, indent=2) + "\n")

    if wire_codex:
        existing = codex_toml.read_text(encoding="utf-8") if codex_toml.exists() else ""
        has_entry = bool(re.search(r"(?m)^[ \t]*\[mcp_servers\.brain\]", existing))
        verb = "update existing 'brain' entry (backup)" if has_entry else "wire 'brain' MCP"
        actions.append(f"{verb} in {codex_toml}")
        if apply:
            if codex_toml.exists():
                _backup_file(codex_toml, backup_dir, home)
            updated = _upsert_toml_mcp_section(existing, "brain", py_exe, mcp_args_code)
            _write_preserve_mode(codex_toml, updated)

    if wire_ag:
        data = parsed_configs["ag"]
        exists_entry = "brain" in (data.get("mcpServers") or {})
        verb = "update existing 'brain' entry (backup)" if exists_entry else "wire 'brain' MCP"
        actions.append(f"{verb} in {ag_mcp}")
        if apply:
            if ag_mcp.exists():
                _backup_file(ag_mcp, backup_dir, home)
            data.setdefault("mcpServers", {})["brain"] = {"command": py_exe, "args": mcp_args_code}
            _write_preserve_mode(ag_mcp, json.dumps(data, indent=2) + "\n")

    if wire_desktop:
        data = parsed_configs["desktop"]
        exists_entry = "brain" in (data.get("mcpServers") or {})
        verb = "update existing 'brain' entry (backup)" if exists_entry else "wire 'brain' MCP (--profile desktop)"
        actions.append(f"{verb} in {desktop_cfg}")
        if apply:
            if desktop_cfg.exists():
                _backup_file(desktop_cfg, backup_dir, home)
            data.setdefault("mcpServers", {})["brain"] = {"command": py_exe, "args": mcp_args_desktop}
            _write_preserve_mode(desktop_cfg, json.dumps(data, indent=2) + "\n")

    mode_label = "APPLIED" if apply else "DRY RUN"
    print(f"=== Second Brain Setup ({mode_label}) ===")
    for item in actions:
        print(f"  - {item}")

    if args.wire_mcp:
        print("\nFor standalone Claude Code CLI, run:")
        print(
            f'  claude mcp add --scope user brain -- {py_exe} -B "{brain_script}" serve --vault "{vault}" --profile code --qmd-index "{qmd_index}"'
        )
    if apply:
        print(f"\nNext: run `python3 {vault}/tools/vault_check.py --dry-run` to verify the vault.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialise a personalised Second Brain Obsidian vault.")
    parser.add_argument("--inspect", action="store_true", help="Read-only machine inspection (JSON)")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes and validate configs without writing")
    parser.add_argument("--apply", action="store_true", help="Scaffold vault and apply selected wiring")
    parser.add_argument("--vault", default="~/Documents/Brain", help="Target vault path")
    parser.add_argument("--vault-name", default="", help="Vault display name (defaults to folder name)")
    parser.add_argument("--owner", default="Your Name", help="Vault owner name for AGENTS.md / CLAUDE.md")
    parser.add_argument("--domains", default="personal,work", help="Comma-separated domain tags")
    parser.add_argument("--style-skill", default="", help="Optional path or note describing writing style")
    parser.add_argument("--with-working-files", action="store_true", help="Create root '- FOCUS -.md' and 'TODOS.md' if missing")
    parser.add_argument("--with-feeds", action="store_true", help="Create optional Voice/, Sessions/, Messages/ archive folders")
    parser.add_argument("--wire-mcp", action="store_true", help="Register read-only 'brain' MCP in detected harnesses")
    parser.add_argument("--skip-t3-mcp", action="store_true", help="Skip editing ~/.t3/userdata/settings.json")
    parser.add_argument("--codex", action="store_true", help="Force Codex MCP registration")
    parser.add_argument("--no-codex", action="store_true", help="Skip Codex MCP registration")
    parser.add_argument("--antigravity", action="store_true", help="Force Antigravity MCP registration")
    parser.add_argument("--no-antigravity", action="store_true", help="Skip Antigravity MCP registration")
    parser.add_argument("--claude-desktop", action="store_true", help="Force Claude Desktop MCP registration")
    parser.add_argument("--no-claude-desktop", action="store_true", help="Skip Claude Desktop MCP registration")
    parser.add_argument(
        "--force-templates",
        action="store_true",
        help="Overwrite existing AGENTS.md, CLAUDE.md, and tools/qmd/*.yml (with backup; never touches user notes or working files)",
    )
    parser.add_argument("--home", default=None, help="Override HOME directory (useful for tests)")

    args = parser.parse_args(argv)
    if not (args.inspect or args.dry_run or args.apply):
        args.dry_run = True
    return plan_and_apply(args)


if __name__ == "__main__":
    raise SystemExit(main())
