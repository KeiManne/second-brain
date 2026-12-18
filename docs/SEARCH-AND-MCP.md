# Local Search & Read-Only Brain MCP

The vault ships with a zero-dependency read-only MCP server (`tools/brain_mcp.py`) that works immediately using stdlib BM25 + exact-phrase ranking, and seamlessly uses [`qmd`](https://github.com/tobi/qmd) for local hybrid BM25 + vector + reranked search once installed.

## 1. Read-only Brain MCP (`tools/brain_mcp.py`)

### Seven tools

| Tool | Role |
|---|---|
| `context` | First call for a question: returns orienting wiki hits, cited source excerpts, related open questions, and staleness flags. |
| `search` | Keyword / hybrid search scoped to `default` (wiki + sources), `wiki`, `sources`, or (`--profile code` only) `sessions`, `feeds`, `all`. |
| `read` | Reads a note directly from disk, refuses `Private/` and `sensitivity: private`, redacts secret shapes, and reports staleness. |
| `entity` | Looks up a person, company, project, or place across wiki entity pages and citing source notes. |
| `gather` | Exhaustive scan across `Notes/`, `Sources/`, `Meetings/`, `Daily/`, and `Wiki/` with optional `since` / `until` ISO dates. |
| `recent` | Lists recently touched notes and latest `Wiki/log.md` entries. |
| `working_file` | Reads root `- FOCUS -.md` or `TODOS.md` live with a timestamp (never indexed). |

### Two access profiles

- **`--profile code`** (T3 Code, Claude Code, Codex, Antigravity): allows searching `wiki`, `sources`, and (when explicitly asked) optional `sessions` and `feeds` archives.
- **`--profile desktop`** (Claude Desktop chat): restricts tool descriptions and results to `wiki` and `sources`, excluding raw chat/dictation feeds by default.

### Security guarantees

- **Disk serves, index ranks:** even when `qmd` is enabled, `brain_mcp.py` only uses `qmd` to rank candidate paths and always re-reads the actual Markdown file from disk, checking `Private/` and `sensitivity: private` live before returning any text.
- **Zero-text audit log:** appends `{ts, profile, tool, results, ms}` to `~/.local/state/second-brain/audit.jsonl` (disable with `BRAIN_AUDIT_LOG=off`). Never logs query text or note bodies.

## 2. Optional `qmd` dual-index setup

Why two separate `qmd` indexes? One `qmd` index is one full-text table. If you later archive thousands of weekly chat logs or coding sessions in `Voice/`, `Sessions/`, or `Messages/`, putting them in the same index lets noisy chats distort BM25 word frequencies for your core notes. Keeping two indexes solves that cleanly:

1. `<vault>.yml` (`sources` + `wiki` collections, excluding `**/[Pp][Rr][Ii][Vv][Aa][Tt][Ee]/**`)
2. `<vault>-feeds.yml` (optional `voice`, `sessions`, `messages` collections)

### Install steps

```sh
# 1. Install qmd (requires Node 22+)
npm install -g @tobilu/qmd

# 2. Copy the rendered index templates created by scripts/init_vault.py
mkdir -p ~/.config/qmd
cp <VAULT>/tools/qmd/*.yml ~/.config/qmd/

# 3. Gate every refresh on the vault integrity check (catches hardlinks to Private/)
python3 <VAULT>/tools/vault_check.py --dry-run && qmd --index <INDEX> update && qmd --index <INDEX> embed
```

Once `~/.config/qmd/<INDEX>.yml` exists and `qmd` is on `PATH`, `tools/brain_mcp.py` detects it automatically (set `BRAIN_DISABLE_QMD=1` to force the built-in stdlib search).
