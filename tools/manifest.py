#!/usr/bin/env python3
"""Generate MANIFEST.md: a one-row-per-note metadata table for exhaustive search.

Excludes Private/ and sensitivity: private notes completely, and summarizes
optional raw feed folders (Voice/, Sessions/, Messages/) as counts only so
thousands of feed notes do not bloat the manifest.

Usage:
  python3 tools/manifest.py [--vault DIR] [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from frontmatter import (  # noqa: E402
    FEED_DIRS,
    as_list,
    classify_layer,
    find_vault_root,
    is_marked_private,
    iter_vault_markdown,
    parse_note,
)

SKIP_WIKI_FILES = {"health.md", "log.md", "README.md"}


def _clean_cell(val: str) -> str:
    return " ".join(val.replace("|", "/").splitlines()).strip()


def build_manifest(vault_root: Path) -> str:
    vault_root = vault_root.resolve()
    rows: list[tuple[str, str, str, str, str]] = []
    feed_counts: Counter[str] = Counter()

    for path in iter_vault_markdown(vault_root, include_private=False):
        rel = path.relative_to(vault_root)
        layer = classify_layer(rel)
        if layer in ("system", "root", "working", "private", "inbox-archive"):
            continue
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        fm, _, _ = parse_note(path)
        if is_marked_private(fm, raw_text):
            continue
        if layer == "feed":
            feed_counts[rel.parts[0]] += 1
            continue
        if layer == "wiki" and path.name in SKIP_WIKI_FILES:
            continue

        fm = fm or {}
        created = str(fm.get("created") or fm.get("date") or "").strip()
        cats = ", ".join(as_list(fm.get("categories")) or as_list(fm.get("tags")))
        desc = str(fm.get("description") or "").strip()
        rows.append((rel.as_posix(), layer, created, cats, desc))

    rows.sort(key=lambda r: (r[1], r[0].lower()))
    today = dt.date.today().isoformat()
    lines = [
        "# Vault Manifest",
        "",
        f"Generated: {today} | Notes indexed: {len(rows)}",
        "",
        "Private notes are omitted. Optional feed archives are listed by count only.",
        "",
    ]

    if any(feed_counts.values()):
        lines.append("## Feed counts")
        lines.append("")
        for folder in FEED_DIRS:
            if feed_counts[folder]:
                lines.append(f"- `{folder}/`: {feed_counts[folder]} note(s)")
        lines.append("")

    lines.extend(
        [
            "## Notes",
            "",
            "| Path | Layer | Created | Categories / Tags | Description |",
            "|---|---|---|---|---|",
        ]
    )
    for rel_s, layer, created, cats, desc in rows:
        lines.append(
            f"| `{_clean_cell(rel_s)}` | {layer} | {_clean_cell(created)} | {_clean_cell(cats)} | {_clean_cell(desc)} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate vault MANIFEST.md.")
    parser.add_argument("--vault", default=None, help="Vault root directory")
    parser.add_argument("--dry-run", action="store_true", help="Print manifest instead of writing")
    args = parser.parse_args(argv)

    vault_root = find_vault_root(args.vault)
    content = build_manifest(vault_root)
    if args.dry_run:
        print(content)
        return 0
    out = vault_root / "MANIFEST.md"
    out.write_text(content, encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
