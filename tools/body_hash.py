#!/usr/bin/env python3
"""Prove source-layer immutability across agent runs.

Hashes every source-layer and inbox note body (bytes after YAML frontmatter)
before a run and verifies after the run that no human prose changed. Moving a
note from Inbox/ into Notes/, Sources/, Meetings/, or Daily/ with identical
body bytes passes; changing even a single byte of body text fails non-zero.

Root working files (- FOCUS -.md, TODOS.md) are excluded from the snapshot so
owner edits during a run do not trip the gate.

Usage:
  python3 tools/body_hash.py snapshot [--vault DIR] [--out FILE]
  python3 tools/body_hash.py compare SNAPSHOT [--vault DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from frontmatter import (  # noqa: E402
    body_sha256,
    classify_layer,
    find_vault_root,
    is_marked_private,
    iter_vault_markdown,
    parse_note,
)

TRACKED_LAYERS = {"inbox", "source"}


def build_snapshot(vault_root: Path) -> dict[str, dict[str, str]]:
    """Build {rel_posix: {'sha256': hex, 'layer': str}} for all non-private source/inbox notes."""
    vault_root = vault_root.resolve()
    records: dict[str, dict[str, str]] = {}
    for path in iter_vault_markdown(vault_root, include_private=False):
        rel = path.relative_to(vault_root)
        layer = classify_layer(rel)
        if layer not in TRACKED_LAYERS:
            continue
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        fm, _, _ = parse_note(path)
        if is_marked_private(fm, raw_text):
            key = "private-hash:" + hashlib.sha256(rel.as_posix().encode("utf-8")).hexdigest()[:16]
            records[key] = {"sha256": body_sha256(path), "layer": "held-private"}
            continue
        records[rel.as_posix()] = {"sha256": body_sha256(path), "layer": layer}
    return records


def compare_snapshots(
    before: dict[str, dict[str, str]],
    after: dict[str, dict[str, str]],
) -> dict[str, list[str]]:
    """Compare before and after snapshots, allowing lossless Inbox -> source moves."""
    modified: list[str] = []
    deleted: list[str] = []
    moved: list[str] = []

    added_by_hash: dict[str, list[str]] = {}
    for path, meta in after.items():
        if path not in before:
            added_by_hash.setdefault(meta["sha256"], []).append(path)

    for path, meta in sorted(before.items()):
        old_hash = meta["sha256"]
        if path in after:
            if after[path]["sha256"] != old_hash:
                modified.append(path)
            continue
        candidates = added_by_hash.get(old_hash, [])
        if meta["layer"] == "inbox" and candidates:
            dest = candidates.pop(0)
            if after[dest]["layer"] == "source":
                moved.append(f"{path} -> {dest}")
                continue
        deleted.append(path)

    return {"modified": modified, "deleted": deleted, "moved": moved}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify source-layer body immutability.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot", help="Write a pre-run body-hash snapshot.")
    p_snap.add_argument("--vault", default=None, help="Vault root directory")
    p_snap.add_argument("--out", default=None, help="Snapshot output JSON (default: .wire/body-hash.json)")

    p_cmp = sub.add_parser("compare", help="Compare current source bodies against a snapshot.")
    p_cmp.add_argument("snapshot", help="Path to snapshot JSON")
    p_cmp.add_argument("--vault", default=None, help="Vault root directory")

    args = parser.parse_args(argv)
    vault_root = find_vault_root(args.vault)

    if args.cmd == "snapshot":
        out_path = Path(args.out).expanduser() if args.out else vault_root / ".wire" / "body-hash.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        snap = build_snapshot(vault_root)
        out_path.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Snapshotted {len(snap)} source/inbox notes to {out_path}")
        return 0

    snap_path = Path(args.snapshot).expanduser()
    before = json.loads(snap_path.read_text(encoding="utf-8"))
    after = build_snapshot(vault_root)
    diff = compare_snapshots(before, after)

    if diff["moved"]:
        print(f"Verified lossless moves ({len(diff['moved'])}):")
        for line in diff["moved"]:
            print(f"  - {line}")
    if diff["modified"] or diff["deleted"]:
        if diff["modified"]:
            print("FAIL: source body text changed:")
            for p in diff["modified"]:
                print(f"  - {p}")
        if diff["deleted"]:
            print("FAIL: source notes missing without lossless move:")
            for p in diff["deleted"]:
                print(f"  - {p}")
        return 1

    print(f"PASS: all {len(before)} tracked source bodies are intact.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
