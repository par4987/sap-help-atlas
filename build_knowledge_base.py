#!/usr/bin/env python
"""Build one cumulative knowledge document from every crawled version of a SAP Help library.

The oldest version is included complete; each later version contributes only
its delta: added topics in full, changed topics as a before/after diff, removed
topics by title. Replaying base + deltas reconstructs any version exactly, and
the result is one file that still fits in a 4M-token context.

    python sap-help-atlas/build_knowledge_base.py
    python sap-help-atlas/build_knowledge_base.py --library EWM --changed full

The corpus is SAP's copyrighted content: the output lives under ``knowledge/``,
which is gitignored, and is not redistributed.
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "dangling"))

from dangling.ingest import Document, load_documents  # noqa: E402

META_RE = re.compile(r"^- (Version|Source|File path): .*$", re.MULTILINE)


def topic_key(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("- Breadcrumb: "):
            return line[len("- Breadcrumb: "):]
    return text.splitlines()[0] if text else ""


def topic_title(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return topic_key(text)


def body_of(text: str) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("- File path:"):
            return "\n".join(lines[index + 1:]).strip("\n")
    return text


def normalized_lines(text: str) -> list[str]:
    """Body lines with whitespace collapsed and blank lines dropped (for diffing)."""
    lines = []
    for line in body_of(text).splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    return lines


def natural_key(label: str) -> list[tuple[int, object]]:
    return [
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in re.split(r"(\d+)", label)
        if part
    ]


def discover_versions(corpus_root: Path, library: str) -> list[tuple[str, Path]]:
    versions = []
    for directory in corpus_root.rglob(f"{library}-*"):
        version = directory.name[len(library) + 1:]
        # A hyphen means the folder belongs to a longer library name (SD vs SD-SLS);
        # a folder without crawled topics is a product folder, not a version.
        if directory.is_dir() and "-" not in version and any(directory.glob("*.md")):
            versions.append((version, directory))
    versions.sort(key=lambda item: natural_key(item[0]))
    return versions


def load_version(directory: Path) -> "dict[str, Document]":
    topics: dict[str, Document] = {}
    for document in load_documents([directory]):
        key = topic_key(document.text)
        topics.setdefault(key, document)  # first wins on duplicate breadcrumbs
    return topics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--corpus", default=str(ROOT / "corpus"))
    parser.add_argument("--library", default="EWM")
    parser.add_argument("--out", default=str(ROOT / "knowledge"))
    parser.add_argument(
        "--changed",
        choices=["diff", "full"],
        default="diff",
        help="For changed topics: a unified diff (default) or the full new text.",
    )
    parser.add_argument("--diff-context", type=int, default=1)
    args = parser.parse_args()

    versions = discover_versions(Path(args.corpus), args.library)
    if not versions:
        print(f"error: no crawled versions under {args.corpus}", file=sys.stderr)
        return 1

    print(f"versions: {[version for version, _ in versions]}")
    loaded = [(version, load_version(directory)) for version, directory in versions]

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    first, last = loaded[0][0], loaded[-1][0]
    if len(versions) == 1:
        target = out_dir / f"{args.library}-complete-{first}.md"
    else:
        target = out_dir / f"{args.library}-cumulative-{first}-to-{last}.md"

    lines: list[str] = []
    lines += [
        f"# SAP {args.library} - cumulative knowledge base ({first} to {last})",
        "",
        "Built by `sap-help-atlas/build_knowledge_base.py` from the complete SAP Help library.",
        "",
        f"- Part 1 is the complete {first} documentation.",
        f"- Each later part lists only what that version changed: ADDED topics in full,",
        f"  CHANGED topics as a before/after diff, REMOVED topics by title.",
        "- Replaying the parts in order reconstructs any version exactly.",
        "",
        "## Versions",
        "",
        "| Part | Version | Topics | Added | Changed | Removed | Unchanged |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: |",
    ]

    parts: list[tuple[str, str]] = []  # (heading, content)
    stats_rows: list[str] = []
    previous_version, previous = loaded[0]
    base_lines = [
        f"# Part 1 - {previous_version} (complete)",
        "",
    ]
    for key, document in previous.items():
        base_lines += [
            f"## 1.{len(base_lines):04d} {topic_title(document.text)}",
            "",
            f"_{key}_",
            "",
            body_of(document.text).strip(),
            "",
        ]
    parts.append((f"Part 1 - {previous_version} (complete)", "\n".join(base_lines)))
    stats_rows.append(f"| 1 | {previous_version} | {len(previous)} | - | - | - | - |")

    for part_number, (version, topics) in enumerate(loaded[1:], start=2):
        added = [key for key in topics if key not in previous]
        removed = [key for key in previous if key not in topics]
        changed = [
            key
            for key in topics
            if key in previous and normalized_lines(topics[key].text) != normalized_lines(previous[key].text)
        ]
        unchanged = len(topics) - len(added) - len(changed)
        part: list[str] = [f"# Part {part_number} - {version} (changes from {previous_version})", ""]
        if added:
            part += [f"## ADDED ({len(added)})", ""]
            for index, key in enumerate(added, start=1):
                document = topics[key]
                part += [
                    f"### {part_number}.{index:03d} {topic_title(document.text)}",
                    "",
                    f"_{key}_",
                    "",
                    body_of(document.text).strip(),
                    "",
                ]
        if changed:
            part += [f"## CHANGED ({len(changed)})", ""]
            for index, key in enumerate(changed, start=1):
                old_lines = normalized_lines(previous[key].text)
                new_lines = normalized_lines(topics[key].text)
                part += [f"### {part_number}.C{index:03d} {topic_title(topics[key].text)}", "", f"_{key}_", ""]
                if args.changed == "full":
                    part += [body_of(topics[key].text).strip(), ""]
                else:
                    diff = difflib.unified_diff(
                        old_lines,
                        new_lines,
                        fromfile=previous_version,
                        tofile=version,
                        n=args.diff_context,
                        lineterm="",
                    )
                    part += ["```diff", *diff, "```", ""]
        if removed:
            part += [f"## REMOVED ({len(removed)})", ""]
            part += [f"- {topic_title(previous[key].text)} - _{key}_" for key in removed]
            part += [""]
        parts.append((f"Part {part_number} - {version}", "\n".join(part)))
        stats_rows.append(
            f"| {part_number} | {version} | {len(topics)} | {len(added)} | {len(changed)} | "
            f"{len(removed)} | {unchanged} |"
        )
        previous_version, previous = version, topics

    lines += stats_rows
    lines += ["", "---", ""]
    for heading, content in parts:
        lines += [content, "", "---", ""]

    text = "\n".join(lines)
    target.write_text(text, encoding="utf-8")
    tokens = round(len(text) / 4)
    print(f"wrote {target}")
    print(f"chars {len(text):,}  ~tokens {tokens:,}")
    print("note: SAP's content stays local and is gitignored; do not redistribute it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
