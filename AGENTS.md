# Second Brain: Agent & Technical Reference

If a user asked you to set up their personal Second Brain vault from this repository, read and follow [SETUP.md](SETUP.md) in order. Never overwrite existing user notes or modify harness configs without showing the dry run and backing up modified files first.

## Architecture (two layers)

```text
  Inbox/ ──wire (frontmatter + one move; body untouched)──► SOURCE LAYER (human, immutable)
 (capture)                                                    Notes/ · Sources/ · Meetings/ · Daily/ · Attachments/ · Private/
                                                                     │  ▲
                                                       compile (reads│  │ cite source on every claim
                                                        sources only)▼  │
                                                               WIKI LAYER (AI-generated, disposable)
                                                               Wiki/  concepts · entities · syntheses · drafts · observations
                                                                     │
                                                                     ▼
                                                       tools/brain_mcp.py (read-only stdio MCP + CLI)
                                                       T3 Code · Claude Code · Codex · Antigravity · Claude Desktop
```

## Components and tooling (Python 3.9+ stdlib only, macOS and Linux)

- **`scripts/init_vault.py`:** Safe interactive/CLI bootstrapper (`--inspect`, `--dry-run`, `--apply`). Scaffolds the user's vault from `vault-template/`, installs `tools/`, renders personalised `AGENTS.md`, `CLAUDE.md`, and dual-index `qmd` configs, initializes git, and optionally wires the `brain` MCP across detected harnesses (creating mode-700 backups and preserving file permissions).
- **`tools/frontmatter.py`:** Zero-dependency YAML frontmatter parser/updater, layer classifier, fail-closed `Private/` and symlink guard, wikilink parser, and linear-time secret redactor.
- **`tools/body_hash.py`:** Proves source immutability across runs (`snapshot` before a run, `compare` after). Permits lossless moves from `Inbox/` into `Notes/`, `Sources/`, `Meetings/`, or `Daily/`; fails non-zero if a single byte of source body prose changes.
- **`tools/vault_check.py`:** Deterministic integrity checker writing untracked `Wiki/health.md` (`--dry-run`, `--stamp`, `--record-compiled`, `--verbose`, `--strict-dashes`). Enforces `private-placement` (including `st_nlink > 1` hardlink checks and symlinks into `Private/`), `frontmatter`, `wiki-sources` (no citing wiki pages, `Private/`, or feed archives), `wiki-citations`, `name-collisions`, and `wiki-stale` detection against `Wiki/.compiled.json`.
- **`tools/manifest.py`:** Generates `MANIFEST.md` (one metadata row per source/wiki note; omits `Private/` completely; summarises optional feed folders by count only).
- **`tools/brain_mcp.py`:** Read-only stdio MCP server and CLI exposing seven tools (`context`, `search`, `read`, `entity`, `gather`, `recent`, `working_file`). Uses `qmd` automatically when configured and available, and falls back to built-in stdlib BM25 + exact-phrase ranking. Supports `--profile code` (includes optional `sessions` and `feeds` scopes) and `--profile desktop` (excludes feeds from both schemas and results). Re-reads every hit from disk, redacts secrets, flags stale wiki pages, and appends zero-text metrics to `~/.local/state/second-brain/audit.jsonl`.

## Reference docs

- [SETUP.md](SETUP.md): four-step agent interview and setup protocol
- [docs/SCHEMA.md](docs/SCHEMA.md): two-layer boundary, kepano + OKF frontmatter mapping, nine-layer integrity protocol
- [docs/OPERATIONS.md](docs/OPERATIONS.md): step-by-step runbooks for Process, Query, Lint, Weekly observations, and moving a note into `Private/`
- [docs/SEARCH-AND-MCP.md](docs/SEARCH-AND-MCP.md): read-only `brain` MCP profiles and dual-index `qmd` setup
- [docs/FEEDS.md](docs/FEEDS.md): optional raw archive feed architecture (`Voice/`, `Sessions/`, `Messages/`)
- [docs/SCHEDULE.md](docs/SCHEDULE.md): optional twice-weekly automated inbox processing prompt

## Manual CLI usage

```sh
python3 scripts/init_vault.py --inspect
python3 scripts/init_vault.py --dry-run --vault ~/Documents/Brain --owner "Your Name" --with-working-files --wire-mcp
python3 scripts/init_vault.py --apply --vault ~/Documents/Brain --owner "Your Name" --with-working-files --wire-mcp
python3 ~/Documents/Brain/tools/vault_check.py --dry-run
python3 ~/Documents/Brain/tools/manifest.py
python3 ~/Documents/Brain/tools/brain_mcp.py call context '{"question": "project priorities"}'
```

Run the test suite with:

```sh
python3 -m unittest discover -s tests -v
```

## Repository invariants (when editing this repo)

- Keep everything zero-dependency (Python 3 standard library + plain Markdown).
- Never hardcode personal usernames, private company names, secrets, or personal vault paths.
- Keep `Private/` fail-closed everywhere: never leak private paths unless the owner explicitly runs `--verbose`.
- Run `python3 -m unittest discover -s tests -v` after any script change.
