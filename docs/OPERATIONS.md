# Operations Runbook

How an agent runs every recurring workflow inside a Second Brain vault.

## 1. Process (`"process my inbox"`)

Run these phases in order:

1. **Pre-flight:**
   - Read `AGENTS.md`, `CLAUDE.md`, `Wiki/health.md`, the newest entries of `Wiki/log.md`, and the newest entries of `Wiki/corrections.md`.
   - Run `python3 tools/vault_check.py --dry-run`. If any Integrity gate fails, stop and fix or report before processing new captures.
   - Snapshot all source and inbox bodies: `python3 tools/body_hash.py snapshot`.
2. **Optional feeds:** if the user enabled optional feed scripts (`docs/FEEDS.md`), run them first and commit raw feed notes separately before wiring inbox captures.
3. **Wire (`Inbox/` -> Source layer):**
   - Inspect each note directly inside `Inbox/` (never `Inbox/Archive/` and never any capture carrying `sensitivity: private`).
   - Add or complete YAML frontmatter only (`categories`, `description`, `topics`, `related`, `source`, `created`, `domain`, `wired`). Never edit below the closing `---` delimiter. (If a capture arrived without any YAML frontmatter block, add the `---` block directly above the first body byte without inserting or deleting blank lines so `body_hash.py` still matches the exact original body bytes.)
   - Move each clear capture once to `Notes/`, `Sources/`, `Meetings/`, or `Daily/`.
   - If placement or meaning is ambiguous, leave it in `Inbox/`, add `needs-review` to `tags`, and add a one-line `review:` reason.
4. **Reconcile edited sources:**
   - Check `Wiki/health.md` (`wiki-stale`) for any previously compiled source note whose body changed since `Wiki/.compiled.json` recorded it.
   - Re-read every wiki page citing that note, bring claims into line with the updated note, and re-record its digest with `python3 tools/vault_check.py --record-compiled "<path>"`.
5. **Compile (`Wiki/`):**
   - Update existing concept and entity pages touched by the newly wired sources, or create a new page when a source centres on a subject (or three notes mention it).
   - Never create a wiki page with the same filename or alias as a source note; use `<Name> (wiki)` if a source owns the base name.
   - Add inline citations `([[Source note]])` and list every cited source in `sources:` frontmatter (the checker verifies that every `([[Source]])` inline citation appears in `sources:`).
   - Add ambiguities only the owner can settle to `Wiki/syntheses/Open questions.md` as numbered questions.
   - Update `Wiki/index.md`, set `compiled: YYYY-MM-DD` on each compiled source note's frontmatter, and record each compiled source digest via `python3 tools/vault_check.py --record-compiled "<path>"`.
6. **Verify (fresh-context check):**
   - Re-read every new or edited wiki claim against its cited source note (ideally in a read-only subagent). Fix any unsupported claim, wrong attribution, invented causal link, or feed citation.
7. **Gate and commit:**
   - Run `python3 tools/body_hash.py compare .wire/body-hash.json` (must exit 0).
   - Run `python3 tools/vault_check.py --stamp` (must exit 0).
   - Run `python3 tools/manifest.py`.
   - Prepend one entry to `Wiki/log.md` (`## [YYYY-MM-DD] process | <summary>`).
   - Commit changes to git and refresh `qmd` if installed.

## 2. Query

1. Call the `brain` MCP `context` tool first (supplying `question`, plus optional exact `lex` terms and descriptive `vec` phrase).
2. Read the returned wiki hits to orient, then call `read` on the cited source notes before answering anything the user will act on, publish, or send.
3. For exhaustive coverage over a topic or date range ("every note I wrote about X in 2026"), call `gather` and report what folders were searched and what was excluded.
4. Cite `[[Note]]` and the exact passage behind each claim. If the user approves, file a valuable synthesis back into `Wiki/syntheses/`.

## 3. Lint and verify

Periodically (or before high-stakes use):
- Re-check sampled wiki claims against their cited sources and add `reviewed: YYYY-MM-DD` once the owner confirms them.
- Act on `Quality` hints in `Wiki/health.md` (splitting pages over 8,000 words into hub + facets, tightening bloated paraphrases).
- Resolve answered questions in `Wiki/syntheses/Open questions.md`: save the owner's answer verbatim as a note in `Notes/`, apply it to the wiki, log it in `Wiki/corrections.md`, and remove the resolved item.

## 4. Weekly observations (optional)

On Sunday runs, write `Wiki/observations/YYYY-Www.md` (with `tags: [wiki, wiki/observation]` and `sources:` citing source notes only):
- What the owner worked on this week (cited)
- Emerging patterns (cited, inference labelled)
- Concrete suggestions marked `status: proposed` (never applied automatically)
- Decisions due for revisit (from `Decisions.base`)
- Corrections logged during the week

## 5. Moving a note into `Private/`

1. The owner moves the note into `Private/` by hand (agents never move notes into or out of `Private/`). If the owner wants to keep any affected wiki pages private, the owner moves those wiki pages into `Private/Wiki/` by hand as well.
2. On request, an agent deletes any remaining derived `Wiki/` pages that cite the moved note (or removes its claims from shared pages), removes its entry from `Wiki/.compiled.json`, runs `python3 tools/vault_check.py --stamp`, regenerates `MANIFEST.md`, and refreshes `qmd` so no quotation stays searchable.
