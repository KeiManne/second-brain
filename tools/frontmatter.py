#!/usr/bin/env python3
"""Shared stdlib helpers for the Second Brain vault tools.

Zero external dependencies (Python 3.9+): parses flat/list YAML frontmatter,
classifies vault layers case-insensitively, enforces fail-closed Private/
exclusions (including parent directory symlinks and hardlinks), extracts
wikilinks, and redacts common secrets in linear time.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

SOURCE_DIRS = ("Notes", "Sources", "Meetings", "Daily")
SOURCE_DIRS_LOWER = {d.lower() for d in SOURCE_DIRS}
FEED_DIRS = ("Voice", "Sessions", "Messages")
FEED_DIRS_LOWER = {d.lower() for d in FEED_DIRS}
WIKI_DIR = "Wiki"
INBOX_DIR = "Inbox"
PRIVATE_DIR = "Private"

# Root-level system directories excluded from note walks and MCP reads.
ROOT_SKIP_DIRS = {
    ".git",
    ".obsidian",
    ".wire",
    ".claude",
    ".agents",
    "archive",
    "attachments",
    "categories",
    "skills",
    "templates",
    "docs",
    "tools",
    "node_modules",
    "build",
    "dist",
    "vendor",
}

WORKING_FILES = ("- FOCUS -.md", "TODOS.md")
WORKING_FILES_LOWER = {f.lower() for f in WORKING_FILES}

WIKILINK_RE = re.compile(r"\[\[([^\[\]]+)\]\]")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Fail-closed raw frontmatter check for sensitivity: private across YAML variants
RAW_SENSITIVITY_KEY_RE = re.compile(r"(?im)^[ \t]*['\"]?sensitivity['\"]?[ \t]*:(.*)$")

# Linear-time secret patterns (no nested quantifiers)
SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]{0,8000}?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED PRIVATE KEY]",
    ),
    (re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{12,}|sk-proj-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9_-]{20,})\b"), "[REDACTED]"),
    (re.compile(r"\b(?:sk_live|sk_test|rk_live|rk_test)_[A-Za-z0-9]{16,}\b"), "[REDACTED]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}\b"), "[REDACTED]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED]"),
    (re.compile(r"\bxapp-\d-[A-Za-z0-9-]{16,}\b"), "[REDACTED]"),
    (re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]{16,}"), "[REDACTED SLACK WEBHOOK]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), "[REDACTED]"),
    (re.compile(r"\bsbp_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bntn_[A-Za-z0-9]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED JWT]"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{16,}"), r"\1[REDACTED]"),
    # URL userinfo credentials (allows '@' inside password up to the final '@' before host)
    (re.compile(r"(?i)\b([A-Za-z][A-Za-z0-9+.-]{1,15}://[^/\s:@]{1,64}:)[^\s/]{3,128}(@[^\s/@]{1,128})"), r"\1[REDACTED]\2"),
    # Env/config/JSON secret assignments: supports prefixed keys (DB_PASSWORD=, STRIPE_API_KEY=, "password": "...")
    # Avoids plain prose like "The secret: consistency beats" by requiring '=', quotes, or an identifier prefix/underscore.
    (
        re.compile(
            r"(?i)(?<![A-Za-z0-9])("
            r"(?:['\"][A-Za-z0-9_.-]*(?:api[_-]?key|secret|token|password|passwd|pwd|private[_-]?key)[A-Za-z0-9_.-]*['\"]\s*[:=]\s*['\"]?)"
            r"|(?:[A-Za-z0-9_]+_(?:api[_-]?key|secret|token|password|passwd|pwd|private[_-]?key)[A-Za-z0-9_]*\s*[:=]\s*['\"]?)"
            r"|(?:[A-Za-z0-9_]*(?:api[_-]?key|secret|token|password|passwd|pwd|private[_-]?key)[A-Za-z0-9_]*\s*=\s*['\"]?)"
            r"|(?:(?:api[_-]?key|client[_-]?secret|access[_-]?token|refresh[_-]?token|auth[_-]?token|private[_-]?key|password|passwd|pwd)\s*:\s*['\"]?)"
            r")([^\s'\",;]{8,128})(['\"]?)"
        ),
        r"\1[REDACTED]\3",
    ),
]


def redact_secrets(text: str) -> str:
    """Redact common credentials and keys from text."""
    out = text
    for pattern, repl in SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def find_vault_root(start: str | Path | None = None) -> Path:
    """Resolve vault root from explicit path, env var, or parent of tools/."""
    if start is not None:
        return Path(start).expanduser().resolve()
    env = os.environ.get("SECOND_BRAIN_VAULT")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    if here.parent.name == "tools":
        return here.parent.parent.resolve()
    return Path.cwd().resolve()


def is_private_relpath(rel: Path | str) -> bool:
    """Return True if any path segment is 'Private' (case-insensitive)."""
    parts = Path(rel).parts
    return any(part.lower() == PRIVATE_DIR.lower() for part in parts)


def path_points_into_private(path: Path, vault_root: Path) -> bool:
    """Fail-closed check: True if path or any ancestor symlink resolves outside vault or into Private/."""
    vault_root = vault_root.resolve()
    try:
        rel_raw = path.relative_to(vault_root)
        if is_private_relpath(rel_raw):
            return True
    except ValueError:
        pass

    try:
        resolved = path.resolve()
    except OSError:
        return True

    try:
        rel_resolved = resolved.relative_to(vault_root)
    except ValueError:
        return True  # symlink escapes vault_root

    if is_private_relpath(rel_resolved):
        return True
    return False


def split_frontmatter(text: str) -> tuple[str | None, str]:
    """Split a Markdown file into (raw_yaml_or_None, body), stripping a leading UTF-8 BOM."""
    if text.startswith("\ufeff"):
        text = text[1:]
    if not text.startswith("---"):
        return None, text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return None, text
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            raw_yaml = "".join(lines[1:idx])
            body = "".join(lines[idx + 1 :])
            return raw_yaml, body
    return None, text


def has_raw_private_marker(text: str) -> bool:
    """Fail-closed raw scan for sensitivity: private, even on malformed/unclosed YAML or BOM."""
    clean = text[1:] if text.startswith("\ufeff") else text
    if not clean.startswith("---"):
        return False
    lines = clean.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    # Bound the raw scan to the frontmatter block (or first 80 lines if unclosed)
    end_idx = min(len(lines), 80)
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    fm_lines = lines[1:end_idx]

    for i, line in enumerate(fm_lines):
        m = RAW_SENSITIVITY_KEY_RE.match(line)
        if not m:
            continue
        rest = m.group(1).strip()
        if re.search(r"(?i)\bprivate\b", rest):
            return True
        # Inspect following list or block-scalar lines until the next top-level key
        for follow in fm_lines[i + 1 :]:
            s = follow.strip()
            if not s or s.startswith("#"):
                continue
            is_list_item = s.startswith("- ") or s == "-"
            is_indented = follow.startswith((" ", "\t"))
            if not is_indented and not is_list_item:
                break
            if re.search(r"(?i)\bprivate\b", s):
                return True
    return False


def _strip_trailing_comment(val: str) -> str:
    """Strip an unquoted trailing '# ...' comment while respecting quoted strings."""
    quote: str | None = None
    escaped = False
    for idx, ch in enumerate(val):
        if escaped:
            escaped = False
            continue
        if quote:
            if ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == "#" and (idx == 0 or val[idx - 1].isspace()):
            return val[:idx].rstrip()
    return val.strip()


def _unquote(val: str) -> str:
    s = _strip_trailing_comment(val)
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        inner = s[1:-1]
        if s[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    return s


def _parse_inline_list(raw: str) -> list[str]:
    cleaned = _strip_trailing_comment(raw)
    if not (cleaned.startswith("[") and cleaned.endswith("]")):
        return [_unquote(cleaned)] if cleaned else []
    inner = cleaned[1:-1].strip()
    if not inner:
        return []
    items: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in inner:
        if quote:
            if ch == quote:
                quote = None
            buf.append(ch)
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch == ",":
            token = "".join(buf).strip()
            if token:
                items.append(_unquote(token))
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(_unquote(tail))
    return items


def parse_yaml_block(raw_yaml: str) -> tuple[dict[str, Any], list[str]]:
    """Parse flat + list YAML frontmatter cleanly with stdlib only.

    Returns (mapping, errors). Flags duplicate keys and YAML anchors/aliases.
    Supports both indented and unindented block list items.
    """
    data: dict[str, Any] = {}
    errors: list[str] = []
    current_key: str | None = None

    for lineno, raw_line in enumerate(raw_yaml.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        # Block list item (indented OR unindented `- item`) under current_key
        if stripped.startswith("- "):
            if current_key is None:
                errors.append(f"line {lineno}: list item without key")
                continue
            val = stripped[2:].strip()
            if not isinstance(data.get(current_key), list):
                data[current_key] = []
            data[current_key].append(_unquote(val))
            continue

        if raw_line.startswith((" ", "\t")):
            continue

        if ":" not in raw_line:
            errors.append(f"line {lineno}: expected 'key: value'")
            continue

        key, rest = raw_line.split(":", 1)
        key = _unquote(key.strip())
        if not key:
            errors.append(f"line {lineno}: empty key")
            continue
        if key in data:
            errors.append(f"line {lineno}: duplicate key '{key}'")
            continue

        val = _strip_trailing_comment(rest.strip())
        if val.startswith(("&", "*", "<<")):
            errors.append(f"line {lineno}: YAML anchors/aliases are not allowed")
            continue

        current_key = key
        if val == "":
            data[key] = ""
        elif val.startswith("[") and val.endswith("]"):
            data[key] = _parse_inline_list(val)
        elif val.lower() == "true":
            data[key] = True
        elif val.lower() == "false":
            data[key] = False
        elif val.lower() in ("null", "~"):
            data[key] = None
        else:
            data[key] = _unquote(val)

    return data, errors


def parse_note(path: Path) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Read a Markdown note and return (frontmatter_dict_or_None, body, parse_errors)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    raw_yaml, body = split_frontmatter(text)
    if raw_yaml is None:
        return None, body, []
    data, errors = parse_yaml_block(raw_yaml)
    return data, body, errors


def body_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a note's body bytes (everything after frontmatter)."""
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="surrogateescape")
    _, body = split_frontmatter(text)
    return hashlib.sha256(body.encode("utf-8", errors="surrogateescape")).hexdigest()


def is_marked_private(fm: dict[str, Any] | None, raw_text: str | None = None) -> bool:
    """Fail-closed check for sensitivity: private across parsed YAML and raw frontmatter."""
    if raw_text is not None and has_raw_private_marker(raw_text):
        return True
    if not fm:
        return False
    for k, val in fm.items():
        if str(k).strip().lower() != "sensitivity":
            continue
        if isinstance(val, str) and val.strip().lower() == "private":
            return True
        if isinstance(val, list) and any(str(v).strip().lower() == "private" for v in val):
            return True
    return False


def extract_wikilinks(text: str) -> list[str]:
    """Return normalized wikilink targets (stripped of alias and heading)."""
    targets: list[str] = []
    for raw in WIKILINK_RE.findall(text):
        target = raw.split("|", 1)[0].split("#", 1)[0].strip()
        if target:
            targets.append(target)
    return targets


def as_list(val: Any) -> list[str]:
    if val is None or val == "":
        return []
    if isinstance(val, list):
        return [str(v).strip() for v in val if str(v).strip()]
    return [str(val).strip()]


def classify_layer(rel: Path) -> str:
    """Classify a vault-relative Markdown path into its architectural layer (case-insensitive)."""
    if is_private_relpath(rel):
        return "private"
    parts = rel.parts
    if not parts:
        return "root"
    if any(p.startswith(".") for p in parts):
        return "system"
    top_low = parts[0].lower()
    if len(parts) == 1:
        if top_low in WORKING_FILES_LOWER:
            return "working"
        return "root"
    if top_low == INBOX_DIR.lower():
        if len(parts) >= 2 and parts[1].lower() == "archive":
            return "inbox-archive"
        return "inbox"
    if top_low in SOURCE_DIRS_LOWER:
        return "source"
    if top_low in FEED_DIRS_LOWER:
        return "feed"
    if top_low == WIKI_DIR.lower():
        return "wiki"
    if top_low in ROOT_SKIP_DIRS:
        return "system"
    return "other"


def iter_vault_markdown(vault_root: Path, include_private: bool = False) -> list[Path]:
    """Walk Markdown files in vault_root, skipping root system directories and symlinks into Private/."""
    vault_root = vault_root.resolve()
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(vault_root, followlinks=False):
        cur = Path(dirpath)
        rel_dir = cur.relative_to(vault_root)
        at_root = len(rel_dir.parts) == 0
        kept: list[str] = []
        for d in sorted(dirnames):
            d_low = d.lower()
            if d.startswith("."):
                continue
            if at_root and d_low in ROOT_SKIP_DIRS:
                continue
            if not include_private and d_low == PRIVATE_DIR.lower():
                continue
            if rel_dir.parts and rel_dir.parts[0].lower() == INBOX_DIR.lower() and len(rel_dir.parts) == 1 and d_low == "archive":
                continue
            sub = cur / d
            if sub.is_symlink() and not include_private and path_points_into_private(sub, vault_root):
                continue
            kept.append(d)
        dirnames[:] = kept

        for fname in sorted(filenames):
            if not fname.lower().endswith(".md"):
                continue
            full = cur / fname
            if not include_private and path_points_into_private(full, vault_root):
                continue
            found.append(full)
    return found


def format_yaml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if val is None:
        return ""
    s = str(val)
    if s == "":
        return ""
    needs_quote = (
        any(ch in s for ch in (":", "#", "[", "]", "{", "}", '"', "\n"))
        or s.startswith((" ", "-", "?", "*", "&", "!", "%", "@", "`"))
        or s.endswith(" ")
        or s.lower() in ("true", "false", "null", "yes", "no")
    )
    if needs_quote:
        escaped = s.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return s


def update_frontmatter_fields(path: Path, updates: dict[str, Any]) -> None:
    """Update top-level scalar fields in YAML frontmatter while preserving body bytes and line endings."""
    raw_bytes = path.read_bytes()
    raw_text = raw_bytes.decode("utf-8", errors="surrogateescape")
    bom = "\ufeff" if raw_text.startswith("\ufeff") else ""
    body_text = raw_text[1:] if bom else raw_text
    raw_yaml, body = split_frontmatter(body_text)
    if raw_yaml is None:
        raise ValueError(f"{path} has no YAML frontmatter block")

    eol = "\r\n" if "\r\n" in raw_yaml or body_text.startswith("---\r\n") else "\n"
    lines = raw_yaml.splitlines()
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in lines:
        matched = False
        if not line.startswith((" ", "\t")) and ":" in line:
            k = line.split(":", 1)[0].strip()
            if k in remaining:
                val = remaining.pop(k)
                if val is not None:
                    new_lines.append(f"{k}: {format_yaml_value(val)}")
                matched = True
        if not matched:
            new_lines.append(line)

    for k, val in remaining.items():
        if val is not None:
            new_lines.append(f"{k}: {format_yaml_value(val)}")

    rebuilt = bom + "---" + eol + eol.join(new_lines) + eol + "---" + eol + body
    path.write_bytes(rebuilt.encode("utf-8", errors="surrogateescape"))
