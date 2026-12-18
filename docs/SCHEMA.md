# Schema & Integrity Protocol

This system keeps **human source notes** and **AI-generated synthesis (`Wiki/`)** in two strictly separate layers. It builds on [Andrej Karpathy's LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f), [Steph Ango's (kepano) Obsidian vault template](https://stephango.com/vault), and [Google Cloud's Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/knowledge-catalog/tree/main/okf).

## 1. Two layers

```text
 Inbox/ ──wire (frontmatter + one move; prose untouched)──► SOURCE LAYER (human, immutable)
(capture)                                                    Notes/ · Sources/ · Meetings/ · Daily/ · Attachments/ · Private/
                                                                   │  ▲
                                                     compile (reads│  │ cite the source note on every claim
                                                      sources only)▼  │
                                                             WIKI LAYER (AI-generated, disposable)
                                                             Wiki/  concepts · entities · syntheses · drafts · observations
```

### Source layer (human-owned, immutable)
- `Inbox/`: raw captures waiting to be wired. `Inbox/Archive/` holds captures the owner withdraws manually.
- `Notes/`: original notes, thoughts, dumps, goals, and decisions.
- `Sources/`: external articles, papers, PDFs, transcripts, clippings, and saved emails.
- `Meetings/`: meeting notes and transcripts.
- `Daily/`: daily notes and reflections.
- `Attachments/`: images, audio, and embedded files.
- `Private/`: fail-closed privacy barrier. Never indexed, served, compiled, listed in `MANIFEST.md`, or printed by default checks.
- Root working files (optional): `- FOCUS -.md` and `TODOS.md`, read live via `working_file` and never edited by agents.
- Feed archives (optional): `Voice/`, `Sessions/`, `Messages/`. Searchable only under `brain` MCP `--profile code`, never compiled into or cited by `Wiki/`.

### Wiki layer (`Wiki/`, AI-generated and disposable)
- `Wiki/concepts/`: one page per topic or mental model.
- `Wiki/entities/`: one page per person, organisation, product, or place (including a dedicated page about the vault owner).
- `Wiki/syntheses/`: cross-source syntheses, filed-back query answers, and `Wiki/syntheses/Open questions.md`.
- `Wiki/drafts/`: drafts in the owner's voice (`status: draft | approved | sent | dropped`).
- `Wiki/observations/`: weekly observation pages (`YYYY-Www.md`).
- System files inside `Wiki/`: `index.md`, `log.md`, `corrections.md`, `.compiled.json`, and untracked `health.md`.

## 2. How kepano and OKF fields map

| OKF field | Vault frontmatter | Meaning |
|---|---|---|
| `type` | `categories: ["[[Type]]"]` | kepano category note driving Obsidian Bases views |
| `title` | filename | Human-readable filename; no `title:` field |
| `description` | `description:` | One queryable sentence written by the agent at Wire |
| `tags` | `tags:` + `topics:` | `tags` = kind/status (`inbox`, `needs-review`, `daily`); `topics` = `[[wikilink]]` concepts |
| `resource` | `source:` + `url:` + `via:` | Provenance (`manual`, `voice`, `meeting`, `clipping`, `web`, `email`, `import`, `agent`, `message`) |
| `timestamp` | `created:` / `date:` | Absolute ISO `YYYY-MM-DD` |
| (extension) | `domain:` | Soft filter (for example `personal`, `work`) |
| (extension) | `related:` | `[[wikilink]]` links set in frontmatter only, never injected into source prose |
| (extension) | `wired:` / `compiled:` | ISO dates recording completion of each pipeline phase |
| (extension) | `sensitivity:` | `private`, set by the owner only, never by agents |

## 3. Nine-layer integrity protocol

1. **Sources are ground truth; the wiki is disposable.** Deleting and recompiling any wiki page loses zero human knowledge.
2. **Cite everything.** Every claim in a wiki page carries an inline citation `([[Source note]])` and matching entry in `sources:`.
3. **Cite sources directly.** Wiki pages link to one another for navigation, but no claim may cite another wiki page, a draft, an observation page, or a feed archive (`Voice/`, `Sessions/`, `Messages/`).
4. **Keep load-bearing facts exact.** Quote the owner sparingly and verbatim; paraphrase the rest faithfully without inventing connective tissue.
5. **Separate fact from inference.** Label readings and inferences explicitly rather than presenting them as stated facts.
6. **Surface contradictions.** When two notes disagree, cite both with dates instead of manufacturing consensus.
7. **Weigh by salience.** Spend full prose on durable beliefs, decisions, active projects, and key relationships; compress routine meeting play-by-play to one cited sentence pointing back to the source note.
8. **Split long pages into hub and facets.** Above 8,000 words, convert a page into a brief hub (`1,000` to `1,500` words) linked to sibling facet pages (`<Subject> (<facet>)`). Facets never reuse their hub's aliases.
9. **Prove immutability and health mechanically.** Snapshot source bodies before runs (`tools/body_hash.py snapshot`), verify afterwards (`tools/body_hash.py compare`), and gate every run on `python3 tools/vault_check.py --stamp`.
