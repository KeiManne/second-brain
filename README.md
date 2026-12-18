# Second Brain

![Two-layer Second Brain with immutable notes and a compounding wiki](assets/cover.png)

Keep an Obsidian vault where your own notes stay untouched and your coding agents maintain a cited wiki on top of them. Drop anything that sticks into `Inbox/`, let an agent file and synthesise it into `Wiki/`, and query your whole history from Claude, Codex, Antigravity, or [T3 Code](https://t3.codes) through one read-only `brain` MCP server. Everything runs on plain Markdown and standard-library Python, with optional local hybrid search via `qmd`.

## Get started

Open [T3 Code](https://t3.codes), Claude Code, or Codex and paste this prompt:

```text
Clone https://github.com/KeiManne/second-brain and follow AGENTS.md and SETUP.md to interview me, scaffold my personalised Obsidian vault, and wire the read-only brain MCP into my agents.
```

Your agent checks what you already have installed, asks up to six short questions about your vault and workflow, previews every file before writing, and leaves any existing notes untouched.

## What it sets up

| Part | What it does |
|---|---|
| Two-layer vault | Separates your own notes (`Notes/`, `Sources/`, `Meetings/`, `Daily/`) from an AI-written `Wiki/` folder. Agents add frontmatter only and never rewrite your prose. |
| Cited, disposable wiki | Compiles concept, entity, and synthesis pages where every claim links back to a source note. If a synthesis goes stale, delete and rebuild it without losing a word you wrote. |
| Mechanical safety checks | Verifies source bodies stayed byte-for-byte unchanged, blocks wiki pages from citing private notes or raw feeds, and flags wiki pages when a cited source changes. |
| Read-only Brain MCP | Lets Claude, Codex, Antigravity, T3 Code, and Claude Desktop search and read your vault on demand, with instant built-in search and optional `qmd` local hybrid search. |
| Obsidian Views and templates | Ships starter category notes, frontmatter templates, and Obsidian Bases so the vault feels clean inside Obsidian from day one. |

## How you use it day to day

- Drop half-formed ideas, articles, or meeting notes into `Inbox/` whenever something sticks.
- Say `process my inbox` (or run a twice-weekly schedule) to file captures, update the wiki, and verify every citation.
- Ask any agent a question about your past work, decisions, or notes, and check the cited source before publishing or acting.
- Answer numbered items in `Wiki/syntheses/Open questions.md` when the wiki spots a gap only you can settle.

## Privacy

Move any note you want hidden into `Private/` by hand. The integrity check, manifest, search index, and `brain` MCP skip `Private/` completely, and common API keys, tokens, and passwords are redacted before text reaches an agent. Optional raw feed archives (`Voice/`, `Sessions/`, `Messages/`) stay searchable only in code agents and never enter the wiki. Note that `Private/` is still tracked by git unless you add it to `.gitignore`, so always back up your vault to a private repository.

## Built on

This layout builds on [Andrej Karpathy's LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) and [LLM knowledge bases write-up](https://x.com/karpathy/status/2039805659525644595), [Steph Ango's (kepano) Obsidian vault template](https://stephango.com/vault), [Google Cloud's Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/tree/main/okf), and the capture filter Tim Ferriss credits to Cal Fussman ("the good shit sticks"). It pairs with [multi-agent-setup](https://github.com/KeiManne/multi-agent-setup) if you also want shared rules, skills, and cross-app session pickup across Claude, Codex, Antigravity, and T3 Code.

## Technical details

The full folder map, tool commands, privacy mechanics, and MCP interface live in [AGENTS.md](AGENTS.md). See [SETUP.md](SETUP.md) for the agent interview protocol, plus [SCHEMA.md](docs/SCHEMA.md), [OPERATIONS.md](docs/OPERATIONS.md), [SEARCH-AND-MCP.md](docs/SEARCH-AND-MCP.md), [FEEDS.md](docs/FEEDS.md), and [SCHEDULE.md](docs/SCHEDULE.md).
