"""Check the links in the README and the Markdown docs.

Relative links and #anchors are always checked; --external also requests the
http(s) links. Uses only the standard library.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATHS = (
    "README.md",
    "docs",
    "deploy",
    "tui/README.md",
    "mcp-stdio-http-bridge/README.md",
)

# Sites that refuse or throttle automated requests: never requested.
SKIPPED_EXTERNAL_PREFIXES = (
    "http://localhost",
    "http://127.0.0.1",
    "https://discord.gg/",
    "https://img.shields.io/",
    "https://www.linkedin.com/",
    "https://www.npmjs.com/",
    "https://x.com/",
)
EXTERNAL_ATTEMPTS = 3

_FENCE = re.compile(r"^ {0,3}(?:> ?)*\s*(`{3,}|~{3,})(.*)$")
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_TARGET = r"(?:<([^<>\n]*)>|((?:[^\s()<>\\]|\\.|\([^\s()]*\))+))"
_INLINE = re.compile(
    r"\]\(\s*" + _TARGET + r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)"
)
_REFERENCE = re.compile(r"^ {0,3}\[(?!\^)[^\]]+\]:\s*(?:<([^<>]*)>|(\S+))", re.M)
_ATTRIBUTE = re.compile(r"<[a-zA-Z][^<>]*?\s(?:href|src)\s*=\s*([\"'])(.*?)\1", re.S)
_ID = re.compile(r"<[a-zA-Z][^<>]*?\s(?:id|name)\s*=\s*([\"'])(.*?)\1", re.S)
_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


@dataclass(frozen=True)
class Problem:
    path: Path
    line: int
    link: str
    reason: str


def _blank(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def strip_code_blocks(text: str) -> str:
    """Blank out fenced code and comments, keeping every line number."""
    lines = []
    fence = ""
    for line in text.splitlines():
        match = _FENCE.match(line)
        if fence:
            closes = match and match[1].startswith(fence) and not match[2].strip()
            if closes:
                fence = ""
            lines.append("")
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
            lines.append("")
        else:
            lines.append(line)
    return _COMMENT.sub(_blank, "\n".join(lines))


def extract_links(text: str) -> list[tuple[int, str]]:
    """Return (line, target) for inline, reference and HTML links."""
    body = _CODE_SPAN.sub(_blank, strip_code_blocks(text))
    found = []
    for pattern, groups in (
        (_INLINE, (1, 2)),
        (_REFERENCE, (1, 2)),
        (_ATTRIBUTE, (2,)),
    ):
        for match in pattern.finditer(body):
            group = next(g for g in groups if match[g] is not None)
            line = body.count("\n", 0, match.start(group)) + 1
            found.append((line, match[group].strip()))
    return sorted(found)


def slugify(heading: str) -> str:
    """Turn heading text into the anchor GitHub gives it."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", heading)
    text = re.sub(r"\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"(?<!\w)_+(\S(?:.*?\S)?)_+(?!\w)", r"\1", text)
    # GitHub keeps combining marks, such as the variation selector after an emoji.
    kept = (
        char
        for char in text.strip().lower()
        if char.isalnum() or char in "_- " or unicodedata.category(char)[0] == "M"
    )
    return "".join(kept).replace(" ", "-")


def heading_anchors(text: str) -> set[str]:
    """Return every #anchor of a document: headings, then explicit ids."""
    anchors: set[str] = set()
    used: dict[str, int] = {}
    body = strip_code_blocks(text)
    lines = body.splitlines()
    for number, line in enumerate(lines):
        match = _HEADING.match(line)
        if match:
            heading = match[1]
        elif (
            line.strip()
            and number + 1 < len(lines)
            and _SETEXT.match(lines[number + 1])
            and not _SETEXT.match(line)
        ):
            heading = line
        else:
            continue
        base = slug = slugify(heading)
        while slug in used:
            used[base] += 1
            slug = f"{base}-{used[base]}"
        used[slug] = 0
        anchors.add(slug)
    return anchors | {match[2] for match in _ID.finditer(body)}


def check_relative(source: Path, target: str, root: Path) -> str | None:
    """Return why a relative link or anchor is broken, or None."""
    location, _, fragment = target.partition("#")
    location = unquote(location.partition("?")[0])
    if location.startswith("/"):
        path = root / location.lstrip("/")
    elif location:
        path = source.parent / location
    else:
        path = source
    if not path.resolve().is_relative_to(root.resolve()):
        return "points outside the repository"
    if not path.exists():
        return "file not found"
    if not fragment or path.suffix.lower() not in {".md", ".markdown"}:
        return None
    if unquote(fragment) in heading_anchors(path.read_text(encoding="utf-8")):
        return None
    return f"no heading or id for #{fragment}"


def check_external(url: str, timeout: float) -> str | None:
    """Request a URL and return why it failed, or None."""
    reason = ""
    for attempt in range(EXTERNAL_ATTEMPTS):
        if attempt:
            time.sleep(attempt)
        request = urllib.request.Request(
            url.partition("#")[0], headers={"User-Agent": "markdown-link-check"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout):
                return None
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
            if error.code < 500 and error.code != 429:
                return reason
        except (OSError, ValueError) as error:
            reason = str(getattr(error, "reason", error)) or type(error).__name__
    return reason


def markdown_files(paths: Iterable[Path]) -> Iterator[Path]:
    for path in paths:
        if path.is_dir():
            yield from sorted(path.rglob("*.md"))
        else:
            yield path


def check_file(
    source: Path, root: Path, timeout: float | None, seen: dict[str, str | None]
) -> list[Problem]:
    """Check one file. External links are requested only with a timeout."""
    problems = []
    for line, target in extract_links(source.read_text(encoding="utf-8")):
        if target.startswith(("http://", "https://")):
            if timeout is None or target.startswith(SKIPPED_EXTERNAL_PREFIXES):
                continue
            if target not in seen:
                seen[target] = check_external(target, timeout)
            reason = seen[target]
        elif _SCHEME.match(target) or target.startswith("//"):
            continue
        else:
            reason = check_relative(source, target, root)
        if reason:
            problems.append(Problem(source, line, target, reason))
    return problems


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help=f"files or folders (default: {', '.join(DEFAULT_PATHS)})",
    )
    parser.add_argument(
        "--external", action="store_true", help="also request http(s) links"
    )
    parser.add_argument(
        "--timeout", type=float, default=10.0, help="seconds per request"
    )
    options = parser.parse_args(argv)

    paths = options.paths or [root / path for path in DEFAULT_PATHS]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        print(f"No such file or folder: {', '.join(missing)}", file=sys.stderr)
        return 2

    files = list(markdown_files(paths))
    timeout = options.timeout if options.external else None
    seen: dict[str, str | None] = {}
    problems = [
        problem
        for source in files
        for problem in check_file(source, root, timeout, seen)
    ]
    for problem in problems:
        path = problem.path.resolve()
        if path.is_relative_to(root.resolve()):
            path = path.relative_to(root.resolve())
        print(f"{path}:{problem.line}: {problem.link}: {problem.reason}")
    print(f"{len(files)} files checked, {len(problems)} broken links")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
