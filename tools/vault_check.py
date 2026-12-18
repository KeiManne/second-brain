#!/usr/bin/env python3
"""Deterministic integrity and health checker for the Second Brain vault.

Writes Wiki/health.md (unless --dry-run) with three sections:
  - Integrity (hard gate: exit 1 if any check fails)
  - Backlog (informational counts: inbox pending, needs-review, unreviewed wiki, stale wiki)
  - Quality (informational hints: long pages ready for hub/facet split)

Privacy guarantee: never prints filenames inside Private/ or of sensitivity: private
captures unless the owner explicitly passes --verbose.

Usage:
  python3 tools/vault_check.py [--vault DIR] [--dry-run] [--stamp] [--verbose]
  python3 tools/vault_check.py --record-compiled Notes/Example.md [--vault DIR]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from frontmatter import (  # noqa: E402
    ISO_DATE_RE,
    PRIVATE_DIR,
    WIKI_DIR,
    as_list,
    body_sha256,
    classify_layer,
    extract_wikilinks,
    find_vault_root,
    is_marked_private,
    is_private_relpath,
    iter_vault_markdown,
    parse_note,
    path_points_into_private,
    update_frontmatter_fields,
)

WIKI_SYSTEM_FILES = {"index.md", "log.md", "health.md", "corrections.md", "README.md"}
BANNED_DASH_RE = re.compile(r"[\u2012-\u2015]")
INLINE_CITE_RE = re.compile(r"\(\[\[([^\[\]]+)\]\]\)")
SPLIT_WORD_THRESHOLD = 8000


def _compiled_record_path(vault_root: Path) -> Path:
    return vault_root / WIKI_DIR / ".compiled.json"


def load_compiled_record(vault_root: Path) -> dict[str, dict[str, Any]]:
    p = _compiled_record_path(vault_root)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_compiled_record(vault_root: Path, data: dict[str, dict[str, Any]]) -> None:
    p = _compiled_record_path(vault_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _canonical_case_path(path: Path, vault_root: Path) -> Path:
    """Resolve the true on-disk casing of path relative to vault_root (matters on case-insensitive macOS)."""
    cur = vault_root
    rel = path.relative_to(vault_root)
    for part in rel.parts:
        try:
            entries = os.listdir(cur)
        except OSError:
            return path
        matched = next((e for e in entries if e == part), None)
        if matched is None:
            matched = next((e for e in entries if e.lower() == part.lower()), part)
        cur = cur / matched
    return cur


def record_compiled_note(vault_root: Path, note_arg: str) -> int:
    vault_root = vault_root.resolve()
    target = Path(note_arg)
    full = target.resolve() if target.is_absolute() else (vault_root / target).resolve()
    if not full.exists() or not full.is_file():
        print(f"ERROR: note not found: {note_arg}", file=sys.stderr)
        return 1
    try:
        full = _canonical_case_path(full, vault_root)
        rel = full.relative_to(vault_root)
    except ValueError:
        print(f"ERROR: note is outside vault: {note_arg}", file=sys.stderr)
        return 1
    if is_private_relpath(rel) or path_points_into_private(full, vault_root):
        print("ERROR: refusing to record a Private/ note in .compiled.json", file=sys.stderr)
        return 1
    if classify_layer(rel) != "source":
        print(f"ERROR: only source-layer notes can be recorded as compiled (got layer '{classify_layer(rel)}')", file=sys.stderr)
        return 1
    raw_text = full.read_text(encoding="utf-8", errors="replace")
    fm, _, _ = parse_note(full)
    if is_marked_private(fm, raw_text):
        print("ERROR: refusing to record a sensitivity: private note in .compiled.json", file=sys.stderr)
        return 1
    rec = load_compiled_record(vault_root)
    rec[rel.as_posix()] = {
        "body_sha256": body_sha256(full),
        "recorded": dt.date.today().isoformat(),
    }
    save_compiled_record(vault_root, rec)
    print(f"Recorded compiled baseline for {rel.as_posix()}")
    return 0


def _build_note_index(vault_root: Path) -> tuple[dict[str, Path], dict[str, list[Path]], dict[str, Path]]:
    """Return (source_by_name_lower, all_by_name_lower, feed_by_name_lower)."""
    source_by_name: dict[str, Path] = {}
    all_by_name: dict[str, list[Path]] = {}
    feed_by_name: dict[str, Path] = {}

    for path in iter_vault_markdown(vault_root, include_private=False):
        rel = path.relative_to(vault_root)
        layer = classify_layer(rel)
        if layer in ("system", "root", "working"):
            continue
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        fm, _, _ = parse_note(path)
        if is_marked_private(fm, raw_text):
            continue

        stem = path.stem.lower()
        rel_no_ext = rel.with_suffix("").as_posix().lower()
        all_by_name.setdefault(stem, []).append(path)
        all_by_name.setdefault(rel_no_ext, []).append(path)

        aliases = [a.lower() for a in as_list((fm or {}).get("aliases"))]

        if layer == "source":
            source_by_name[stem] = path
            source_by_name[rel_no_ext] = path
            for alias in aliases:
                source_by_name.setdefault(alias, path)
        elif layer == "feed":
            feed_by_name[stem] = path
            feed_by_name[rel_no_ext] = path

    return source_by_name, all_by_name, feed_by_name


def _verify_hash(body: str, fm: dict[str, Any], cited_hashes: dict[str, str]) -> str:
    payload = {
        "body": body,
        "fm": {k: v for k, v in sorted(fm.items()) if k not in ("checked", "verified_hash", "reviewed")},
        "cited": dict(sorted(cited_hashes.items())),
        "checker_version": "1",
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def run_checks(
    vault_root: Path,
    *,
    dry_run: bool = False,
    stamp: bool = False,
    verbose: bool = False,
    strict_dashes: bool = False,
) -> tuple[int, str]:
    vault_root = vault_root.resolve()
    integrity_fails: list[tuple[str, str]] = []
    backlog_lines: list[str] = []
    quality_lines: list[str] = []

    # 1. Scan Private/ safely (count only; check for hardlinks)
    private_dir = vault_root / PRIVATE_DIR
    private_count = 0
    private_hardlinks = 0
    private_names_lower: set[str] = set()
    if private_dir.exists():
        for dirpath, _, filenames in os.walk(private_dir, followlinks=False):
            for fname in filenames:
                if not fname.lower().endswith(".md"):
                    continue
                p = Path(dirpath) / fname
                private_count += 1
                private_names_lower.add(p.stem.lower())
                try:
                    if p.stat().st_nlink > 1:
                        private_hardlinks += 1
                except OSError:
                    pass
    if private_hardlinks:
        integrity_fails.append(
            ("private-placement", f"{private_hardlinks} file(s) inside Private/ have hardlinks (st_nlink > 1).")
        )

    # 2. Scan for ANY file or directory symlink outside Private/ pointing into Private/
    symlink_private: list[str] = []
    for dirpath, dirnames, filenames in os.walk(vault_root, followlinks=False):
        cur = Path(dirpath)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d.startswith(".") or d.lower() == PRIVATE_DIR.lower():
                continue
            sub = cur / d
            if sub.is_symlink():
                if path_points_into_private(sub, vault_root):
                    symlink_private.append(sub.relative_to(vault_root).as_posix() + "/")
                continue  # never recurse into symlinked directories
            kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fname in filenames:
            p = cur / fname
            if p.is_symlink() and path_points_into_private(p, vault_root):
                symlink_private.append(p.relative_to(vault_root).as_posix())

    if symlink_private:
        detail = f"{len(symlink_private)} symlink(s) outside Private/ resolve into Private/"
        if verbose:
            detail += ": " + ", ".join(symlink_private)
        integrity_fails.append(("private-placement", detail))

    source_by_name, all_by_name, feed_by_name = _build_note_index(vault_root)
    compiled_record = load_compiled_record(vault_root)

    source_names_and_aliases: dict[str, str] = {}
    inbox_pending = 0
    inbox_needs_review = 0
    inbox_held_private = 0
    misplaced_private: list[str] = []
    fm_errors: list[str] = []
    wiki_source_errors: list[str] = []
    wiki_citation_errors: list[str] = []
    collision_errors: list[str] = []
    stale_wiki_pages: list[str] = []
    unreviewed_wiki = 0
    long_wiki_pages: list[tuple[str, int]] = []
    stamped_count = 0

    all_paths = iter_vault_markdown(vault_root, include_private=False)

    # First pass over sources & inbox (check privacy BEFORE recording parse errors!)
    for path in all_paths:
        rel = path.relative_to(vault_root)
        layer = classify_layer(rel)
        if layer in ("system", "root", "working"):
            continue

        raw_text = path.read_text(encoding="utf-8", errors="replace")
        fm, _, parse_errs = parse_note(path)

        if is_marked_private(fm, raw_text):
            if layer == "inbox":
                inbox_held_private += 1
            else:
                misplaced_private.append(rel.as_posix())
            continue

        if parse_errs:
            fm_errors.append(f"{rel.as_posix()}: {'; '.join(parse_errs)}")

        if layer == "inbox":
            inbox_pending += 1
            tags = [t.lower() for t in as_list((fm or {}).get("tags"))]
            if "needs-review" in tags:
                inbox_needs_review += 1
            continue

        if layer == "source":
            source_names_and_aliases[path.stem.lower()] = rel.as_posix()
            for alias in as_list((fm or {}).get("aliases")):
                source_names_and_aliases.setdefault(alias.lower(), rel.as_posix())

            if fm is not None and fm.get("wired"):
                if not as_list(fm.get("categories")):
                    fm_errors.append(f"{rel.as_posix()}: wired source missing categories")
                created = str(fm.get("created") or fm.get("date") or "").strip()
                if created and not ISO_DATE_RE.match(created):
                    fm_errors.append(f"{rel.as_posix()}: non-ISO date '{created}'")

    if misplaced_private:
        detail = f"{len(misplaced_private)} note(s) outside Private/ carry sensitivity: private"
        if verbose:
            detail += ": " + ", ".join(misplaced_private)
        integrity_fails.append(("private-placement", detail))

    # Second pass over wiki pages
    today = dt.date.today().isoformat()
    for path in all_paths:
        rel = path.relative_to(vault_root)
        if classify_layer(rel) != "wiki":
            continue
        if path.name in WIKI_SYSTEM_FILES or rel.as_posix() == "Wiki/syntheses/Open questions.md":
            continue

        raw_text = path.read_text(encoding="utf-8", errors="replace")
        fm, body, parse_errs = parse_note(path)
        if is_marked_private(fm, raw_text):
            # Already counted in misplaced_private during pass 1; never print filename here
            continue
        if parse_errs:
            fm_errors.append(f"{rel.as_posix()}: {'; '.join(parse_errs)}")
        if fm is None:
            fm_errors.append(f"{rel.as_posix()}: wiki page missing YAML frontmatter")
            continue

        page_ok = True
        if fm.get("generated") is not True:
            fm_errors.append(f"{rel.as_posix()}: wiki page missing 'generated: true'")
            page_ok = False
        tags = [t.lower() for t in as_list(fm.get("tags"))]
        if "wiki" not in tags:
            fm_errors.append(f"{rel.as_posix()}: wiki page missing 'wiki' tag")
            page_ok = False

        if path.stem.lower() in source_names_and_aliases:
            collision_errors.append(
                f"{rel.as_posix()} collides with source {source_names_and_aliases[path.stem.lower()]}"
            )
            page_ok = False

        raw_sources = as_list(fm.get("sources"))
        resolved_source_keys: set[str] = set()
        cited_hashes: dict[str, str] = {}
        if not raw_sources:
            wiki_source_errors.append(f"{rel.as_posix()}: missing 'sources:' entries")
            page_ok = False

        for entry in raw_sources:
            links = extract_wikilinks(entry) or [entry]
            for target in links:
                t_low = target.lower()
                # Check public sources FIRST so a Private/ note with the same stem never causes false failures or leaks existence
                if t_low in source_by_name:
                    src_path = source_by_name[t_low]
                    src_rel = src_path.relative_to(vault_root).as_posix()
                    resolved_source_keys.add(src_path.stem.lower())
                    resolved_source_keys.add(src_path.relative_to(vault_root).with_suffix("").as_posix().lower())
                    cur_hash = body_sha256(src_path)
                    cited_hashes[src_rel] = cur_hash

                    rec = compiled_record.get(src_rel)
                    if rec and rec.get("body_sha256") and rec["body_sha256"] != cur_hash:
                        stale_wiki_pages.append(f"{rel.as_posix()} (source changed: {src_rel})")
                    continue
                if t_low in feed_by_name:
                    wiki_source_errors.append(
                        f"{rel.as_posix()}: cites feed note '{target}' (feeds are never wiki evidence)"
                    )
                    page_ok = False
                    continue
                if t_low in private_names_lower or is_private_relpath(target):
                    wiki_source_errors.append(f"{rel.as_posix()}: cites a private note")
                    page_ok = False
                    continue
                hits = all_by_name.get(t_low, [])
                if any(classify_layer(h.relative_to(vault_root)) == "wiki" for h in hits):
                    wiki_source_errors.append(f"{rel.as_posix()}: 'sources:' points to wiki page '{target}'")
                else:
                    wiki_source_errors.append(f"{rel.as_posix()}: unresolved source '{target}'")
                page_ok = False

        for target in extract_wikilinks(body):
            t_low = target.lower()
            if t_low in source_by_name:
                continue
            if t_low in feed_by_name:
                wiki_citation_errors.append(f"{rel.as_posix()}: body names feed note '{target}'")
                page_ok = False
            elif t_low in private_names_lower or is_private_relpath(target):
                wiki_citation_errors.append(f"{rel.as_posix()}: body links a private note")
                page_ok = False

        for raw_cite in INLINE_CITE_RE.findall(body):
            target = raw_cite.split("|", 1)[0].split("#", 1)[0].strip()
            t_low = target.lower()
            if t_low in source_by_name and t_low not in resolved_source_keys:
                wiki_citation_errors.append(
                    f"{rel.as_posix()}: inline citation '[[{target}]]' missing from 'sources:' frontmatter"
                )
                page_ok = False

        if strict_dashes and BANNED_DASH_RE.search(body):
            fm_errors.append(f"{rel.as_posix()}: banned dash character in wiki prose")
            page_ok = False

        if not str(fm.get("reviewed") or "").strip():
            unreviewed_wiki += 1
        words = len(body.split())
        if words >= SPLIT_WORD_THRESHOLD:
            long_wiki_pages.append((rel.as_posix(), words))

        if stamp and not dry_run:
            if page_ok:
                vhash = _verify_hash(body, fm, cited_hashes)
                if fm.get("verified_hash") != vhash or not fm.get("checked"):
                    update_frontmatter_fields(path, {"checked": today, "verified_hash": vhash})
                    stamped_count += 1
            elif fm.get("checked") or fm.get("verified_hash"):
                update_frontmatter_fields(path, {"checked": "", "verified_hash": ""})

    for err in fm_errors:
        integrity_fails.append(("frontmatter", err))
    for err in wiki_source_errors:
        integrity_fails.append(("wiki-sources", err))
    for err in wiki_citation_errors:
        integrity_fails.append(("wiki-citations", err))
    for err in collision_errors:
        integrity_fails.append(("name-collisions", err))

    backlog_lines.append(
        f"- inbox-age: {inbox_pending} pending capture(s), {inbox_needs_review} needs-review, {inbox_held_private} held private"
    )
    backlog_lines.append(f"- private-count: {private_count} note(s) in Private/ (paths withheld)")
    backlog_lines.append(f"- wiki-unreviewed: {unreviewed_wiki} wiki page(s) without a human `reviewed:` date")
    if stale_wiki_pages:
        backlog_lines.append(f"- wiki-stale: {len(stale_wiki_pages)} wiki page(s) cite edited sources:")
        for item in sorted(set(stale_wiki_pages)):
            backlog_lines.append(f"  - {item}")

    if long_wiki_pages:
        quality_lines.append(f"- split-candidates (>= {SPLIT_WORD_THRESHOLD} words):")
        for rel_s, words in sorted(long_wiki_pages, key=lambda x: -x[1]):
            quality_lines.append(f"  - {rel_s}: {words} words")
    else:
        quality_lines.append(f"- split-candidates: none over {SPLIT_WORD_THRESHOLD} words")

    status = "PASS" if not integrity_fails else "FAIL"
    lines = [
        "# Vault Health",
        "",
        f"Updated: {today} | Status: **{status}**",
        "",
        "## Integrity (gate)",
        "",
    ]
    if not integrity_fails:
        lines.append("- All integrity checks passed.")
    else:
        for check, msg in integrity_fails:
            lines.append(f"- FAIL [{check}]: {msg}")

    lines.extend(["", "## Backlog (informational)", ""])
    lines.extend(backlog_lines)
    lines.extend(["", "## Quality (informational)", ""])
    lines.extend(quality_lines)
    if stamp and not dry_run:
        lines.extend(["", f"Stamped {stamped_count} verified wiki page(s)."])
    lines.append("")

    report = "\n".join(lines)
    if not dry_run:
        health_path = vault_root / WIKI_DIR / "health.md"
        health_path.parent.mkdir(parents=True, exist_ok=True)
        health_path.write_text(report, encoding="utf-8")

    return (0 if not integrity_fails else 1), report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Second Brain vault integrity checks.")
    parser.add_argument("--vault", default=None, help="Vault root directory")
    parser.add_argument("--dry-run", action="store_true", help="Print report without writing Wiki/health.md")
    parser.add_argument("--stamp", action="store_true", help="Stamp passing wiki pages with checked + verified_hash")
    parser.add_argument("--verbose", action="store_true", help="Owner-only: include misplaced private paths in errors")
    parser.add_argument("--strict-dashes", action="store_true", help="Fail if wiki prose contains em/en/figure dashes")
    parser.add_argument("--record-compiled", default=None, help="Record a source note's current body digest in Wiki/.compiled.json")
    args = parser.parse_args(argv)

    vault_root = find_vault_root(args.vault)
    if args.record_compiled:
        return record_compiled_note(vault_root, args.record_compiled)

    code, report = run_checks(
        vault_root,
        dry_run=args.dry_run,
        stamp=args.stamp,
        verbose=args.verbose,
        strict_dashes=args.strict_dashes,
    )
    print(report)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
