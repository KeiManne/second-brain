# Optional Scheduled Inbox Processing

Once your vault has a steady flow of captures, you can automate `"process my inbox"` on a recurring schedule (for example Sunday and Wednesday evenings) using T3 Code's `schedule_task` or Claude Code scheduled tasks.

## Starter scheduled-task prompt

Replace `<VAULT_PATH>` and `<OWNER_NAME>` with your own values before scheduling:

```text
You are running the scheduled "process my inbox" job for <OWNER_NAME>'s Second Brain vault at <VAULT_PATH>. Work only inside <VAULT_PATH>.

1. Pre-flight:
   - Read AGENTS.md, CLAUDE.md, Wiki/health.md, the newest entries of Wiki/log.md, and the newest entries of Wiki/corrections.md.
   - If git status shows uncommitted edits under Wiki/ that you did not make, stop and report rather than overwriting hand edits.
   - Run `python3 tools/vault_check.py --dry-run`. If any Integrity gate fails, stop and report.
   - Run `python3 tools/body_hash.py snapshot`.

2. Wire and compile:
   - Wire each clear capture directly inside Inbox/ (frontmatter + one move to Notes/, Sources/, Meetings/, or Daily/; never touch body prose; leave ambiguous captures in Inbox/ tagged needs-review with a review: line; never open captures marked sensitivity: private).
   - Reconcile any previously compiled source notes listed under wiki-stale in Wiki/health.md.
   - Compile new sources into Wiki/concepts/ and Wiki/entities/ with inline citations ([[Source]]) matching sources: frontmatter. Add owner-only ambiguities to Wiki/syntheses/Open questions.md.
   - Record each compiled source via `python3 tools/vault_check.py --record-compiled "<path>"`.

3. Verify and gate:
   - Re-read every new or updated wiki claim against its cited source note and fix any unsupported claim or attribution mistake.
   - Run `python3 tools/body_hash.py compare .wire/body-hash.json` (must pass).
   - Run `python3 tools/vault_check.py --stamp` (must pass).
   - Run `python3 tools/manifest.py`.
   - Prepend a concise entry to Wiki/log.md and commit locally (do not push automatically unless configured).

4. Sundays only (optional):
   - Write `Wiki/observations/<ISO-YEAR>-W<WEEK>.md` summarising what <OWNER_NAME> worked on (cited), emerging patterns (inference labelled), proposed suggestions (`status: proposed`), decisions due for revisit, and the week's corrections.

5. Refresh search (if qmd is configured) and end with a short summary of what was wired, compiled, reconciled, left for review, or stopped.

Never edit source note bodies, never move notes into or out of Private/, never touch - FOCUS -.md or TODOS.md, and never publish anything externally.
```
