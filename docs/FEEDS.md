# Optional Capture Feeds Pattern

The core Second Brain needs zero feeds: dropping notes into `Inbox/` and running `"process my inbox"` is complete on its own.

If you later want automated archives of voice dictations, AI coding sessions, chats, or bookmarks searchable alongside your notes, follow these architectural rules so high-volume feeds never pollute your wiki.

## 1. The core rule: feeds are searchable archives, never wiki evidence

- High-volume personal logs (voice prompts, coding transcripts, chat threads) are mostly noise plus occasional gold.
- File them into dedicated feed folders (`Voice/`, `Sessions/`, `Messages/`) and index them in a **separate** `qmd` index (`<vault>-feeds.yml`) so they never skew BM25 search on your core notes.
- **Never compile feed notes into `Wiki/` and never cite them as wiki evidence.** `tools/vault_check.py` fails any wiki page that cites or links a note in `Voice/`, `Sessions/`, or `Messages/`.
- Only expose feed folders to `brain_mcp.py --profile code` (not `--profile desktop`).
- Exception: curated external saves you deliberately chose (such as visual bookmarks, saved articles, or meeting summaries) can enter `Inbox/` -> `Sources/` or `Meetings/` as normal evidence.

## 2. Five common feed shapes

| Feed type | Typical source | Landing folder | Unit rule |
|---|---|---|---|
| Voice dictations | Local dictation SQLite DB (e.g. Wispr Flow) | `Voice/` (dictations) and `Meetings/` (meeting summaries) | One note per completed day (`Dictations YYYY-MM-DD.md`) |
| Coding sessions | Local Claude Code, Codex, Antigravity, T3 transcripts | `Sessions/` | One note per session after 24h idle (prompts + final replies only; no raw tool dumps) |
| AI chat exports | Exported ChatGPT / Claude JSON archives | `Sessions/` | One weekly digest note per account (`Chat YYYY-MM-DD.md`) |
| Messaging | Local multi-network bridge (e.g. Beeper Desktop read-only API) | `Messages/` | One note per chat per completed week (`<Chat> week of YYYY-MM-DD.md`), skipping noisy work Slack channels if desired |
| Visual / web saves | Read-only bookmark/moodboard API or Obsidian Web Clipper | `Inbox/` -> `Sources/` | One note per collection or article, with local media under `Attachments/` |

## 3. Safety invariants for every feed script

1. **State outside the vault:** store cursors, last-run timestamps, and publish journals under `~/.local/state/second-brain/` (never inside the synced vault).
2. **Secret redaction before write:** pass every field through `tools/frontmatter.py:redact_secrets` before writing a single Markdown byte.
3. **Private path screening:** skip any coding session or capture that ran inside or references a `Private/` directory.
4. **Separate commits:** commit automated feed pulls separately from wired inbox runs so human edits are never mixed with feed diffs.
5. **Fail soft per feed:** if one external app is closed or an OAuth token expired, log the skip and continue processing the other feeds and inbox captures.
