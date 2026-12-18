# Agent Setup Protocol

When a user points you at this repository and asks you to set up their personal Second Brain vault, follow these four steps in order. Never overwrite existing user notes or edit harness configs without showing the dry run and backing up modified files first.

## Step 1. Inspect the machine (read-only)

Run the read-only inspector first so you ask only relevant questions:

```sh
python3 scripts/init_vault.py --inspect
```

Note from the output:
- Whether Obsidian, git, Node, and `qmd` are already installed
- Which agent harnesses exist (`t3_code`, `claude_code`, `codex`, `antigravity`, `claude_desktop`)
- Whether any `~/.config/qmd/*.yml` indexes already exist

## Step 2. Interview the user (short, one or two questions at a time)

Keep the interview fast (at most 6 questions total; skip any already answered):

1. **Vault path and name:** Where should the Obsidian vault live (for example `~/Documents/Brain`, or an existing Obsidian vault they want to upgrade non-destructively)?
2. **Owner name and domains:** What name should appear in their vault's `AGENTS.md` / `CLAUDE.md` and owner entity page, and what domains do they want to tag notes by (default: `personal,work`)?
3. **Writing style:** Do they have an existing writing-style skill or preference for how wiki articles should be written (default: plain, direct third-person prose)?
4. **Root working files:** Do they want live root working files (`- FOCUS -.md` and `TODOS.md`) that agents can read on demand via `working_file` without ever editing them?
5. **MCP wiring and optional `qmd` search:** Confirm which harnesses should get the read-only `brain` MCP (`code` profile for coding harnesses; `desktop` profile for Claude Desktop), and whether they also want local hybrid search via `qmd` (`docs/SEARCH-AND-MCP.md`).
6. **Optional extras (skip unless they want them):**
   - Feed archive folders (`Voice/`, `Sessions/`, `Messages/` via `--with-feeds`, searchable only and never compiled into the wiki; see `docs/FEEDS.md`)
   - A recurring twice-weekly scheduled task to run `"process my inbox"` automatically (`docs/SCHEDULE.md`)

## Step 3. Preview and apply safely

1. Run a dry run first with the flags matching their answers and show the planned changes:

```sh
python3 scripts/init_vault.py --dry-run \
  --vault "<VAULT_PATH>" \
  --owner "<OWNER_NAME>" \
  --domains "<DOMAINS>" \
  [--style-skill "<STYLE_HINT>"] \
  [--with-working-files] \
  [--with-feeds] \
  [--wire-mcp] \
  [--skip-t3-mcp] [--no-codex] [--no-antigravity] [--no-claude-desktop]
```

> **Existing `AGENTS.md` or `CLAUDE.md`:** if upgrading an existing vault and the dry run prints `keep existing .../AGENTS.md` or `CLAUDE.md`, read the existing file and merge the two-layer contract and seven prohibitions from `vault-template/AGENTS.md.tmpl` rather than passing `--force-templates` blindly.

> **Note on T3 Code (`settings.json` vs live UI):** when running **inside T3 Code**, pass `--skip-t3-mcp` and register `brain` via T3's `t3_mcp_server_update` tool (server name `brain`, stdio command `/usr/bin/python3` or your active Python 3.9+ executable, args `["-B", "<VAULT_PATH>/tools/brain_mcp.py", "serve", "--vault", "<VAULT_PATH>", "--profile", "code", "--qmd-index", "<QMD_INDEX>"]`) so a running T3 app does not overwrite `settings.json`.

2. Once the user confirms (or immediately if they asked for sensible defaults), run the same command with `--apply`.
3. Post-install steps:
   - If standalone Claude Code CLI is installed and `--wire-mcp` was requested, run the exact `claude mcp add` command printed at the end of `--apply` (do not hand-edit `~/.claude.json`).
   - If they use Obsidian, tell them to open `<VAULT_PATH>` as a vault in Obsidian, optionally add `AGENTS.md`, `CLAUDE.md`, `MANIFEST.md`, `tools/`, and `Wiki/health.md` under **Settings > Files and links > Excluded files**, and enable Obsidian's core **Bases** plugin (plus optional Auto Template Trigger pointing `Inbox/` to `Templates/Inbox Template.md`).
   - If they want `qmd` hybrid search now, install `@tobilu/qmd` and copy `<VAULT_PATH>/tools/qmd/*.yml` to `~/.config/qmd/` per `docs/SEARCH-AND-MCP.md`.
   - If they want a scheduled inbox run in T3 Code, set it up with `schedule_task` using the prompt template in `docs/SCHEDULE.md`.
   - Remind them to point the vault's git remote at a **private** GitHub repository if they want cloud git backup (and never push private personal notes to a public repo).

## Step 4. Verify and run the first smoke test

Run all three verification commands on the new vault:

```sh
python3 "<VAULT_PATH>/tools/vault_check.py" --dry-run
python3 "<VAULT_PATH>/tools/manifest.py"
python3 "<VAULT_PATH>/tools/brain_mcp.py" call recent '{"days": 7}'
```

Then hand over with a 30-second smoke test: have the user drop one short note into `Inbox/` and say `"process my inbox"`, confirming that the agent snapshots body hashes, wires frontmatter without altering a single body byte, compiles a cited wiki page, passes `vault_check.py --stamp`, and answers a test query through `brain` MCP `context`.
