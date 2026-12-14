#!/usr/bin/env python
"""Ask a question over one, several or all versions of a crawled SAP Help library.

The whole corpus goes into a single SubQ Savant request (4M-token context), so
the answer can draw on every topic at once instead of a retrieved handful.

    # what a client on one release sees for one feature
    python sap-help-atlas/ask_sap_help.py --version 2023.003 --topic putaway

    # upgrade impact between two releases (packed as changes only)
    python sap-help-atlas/ask_sap_help.py --from 2023.003 --to 2025.002 --topic putaway

    # any question over the cumulative knowledge base (all versions)
    python sap-help-atlas/ask_sap_help.py --cumulative --topic goods receipt

    python sap-help-atlas/ask_sap_help.py --list-versions
    python sap-help-atlas/ask_sap_help.py --version 2025.002 --question-file my-question.md --dry-run

Requires SUBQ_API_KEY in the environment or in a .env file in the working
directory (see dangling/.env.example).
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "dangling"))

from dangling.ingest import Document, load_documents, room_stats  # noqa: E402
from dangling.llm import SubQClient, SubQError, load_dotenv  # noqa: E402
from dangling.pack import DEFAULT_MAX_TOKENS, pack_documents  # noqa: E402

SYSTEM_PROMPT = """You are an SAP documentation analyst. You receive the COMPLETE SAP Help \
library of one deliverable in a single context, preceded by a manifest of every topic present.

Answer strictly from the documents in context:
- Cite the topic title (and its breadcrumb when useful) for every claim.
- If the documentation does not cover something, say so explicitly instead of filling the gap \
from general SAP knowledge. If you add general knowledge anyway, mark it clearly as such.
- Prefer the documented terminology over synonyms.
- Be dense and structured: headings, short bullets, no filler."""

DEFAULT_QUESTION = """Map SAP EWM's functional areas from the complete documentation in context.

For each top-level area of the table of contents:
1. one sentence on what it covers;
2. its main sub-areas;
3. the key objects, documents or transactions it introduces.

Cover at most 15 areas, most important first, and cite the topic titles you rely on. If the \
documentation is thin for an area, say so instead of inventing detail."""


HEADER_META_RE = re.compile(r"^- (Version|Source|File path): .*$", re.MULTILINE)


def topic_key(text: str) -> str:
    """Stable identity of a topic across versions: its breadcrumb."""
    for line in text.splitlines():
        if line.startswith("- Breadcrumb: "):
            return line[len("- Breadcrumb: "):]
    return text.splitlines()[0] if text else ""


def topic_body(text: str) -> str:
    """Topic text without per-version metadata and without whitespace noise."""
    return re.sub(r"\s+", " ", HEADER_META_RE.sub("", text)).strip()


def dedupe_versions(documents: list[Document], latest_prefix: str):
    """Keep the latest version complete; from older ones keep only changed topics.

    Comparing three near-identical releases otherwise wastes most of the context
    on text that did not change. Returns (documents, stats).
    """
    latest = [d for d in documents if d.rel_path.startswith(latest_prefix)]
    latest_by_key = {topic_key(d.text): topic_body(d.text) for d in latest}
    kept: list[Document] = []
    dropped_by_version: dict[str, int] = {}
    for document in documents:
        version = document.rel_path.split("/", 1)[0]
        if document in latest:
            kept.append(document)
            continue
        key = topic_key(document.text)
        if key in latest_by_key and topic_body(document.text) == latest_by_key[key]:
            dropped_by_version[version] = dropped_by_version.get(version, 0) + 1
            continue
        kept.append(document)
    stats = {
        "kept": len(kept),
        "total": len(documents),
        "dropped": dropped_by_version,
        "unchanged_topics": len(latest_by_key),
    }
    return kept, stats


HOWTO_TEMPLATE = """How is {topic} used in this release? Use only what the version(s) in context document.

Cover:
1. the documented procedure, step by step;
2. the apps, transactions and Customizing activities, named exactly as this version names them;
3. prerequisites and required master data;
4. if the context contains more than one version, say which version each point belongs to.

Cite the version and the topic title for every claim. If {topic} is not documented in this
version, say so and give the closest equivalent that is."""

UPGRADE_TEMPLATE = """A client upgrades from {older} to {newer}. Focus: {topic}.

List what changed between those two releases in this area: steps, app names, transactions,
exception handling and changed behaviour. For each item give the before ({older}) and the after
({newer}) in one or two sentences, so a consultant knows what to retrain and what to re-test.

Only include changes documented in the deltas between those versions. Cite the topic title and
the version for every claim."""


def available_versions(root: Path, library: str) -> dict[str, Path]:
    versions = {}
    for directory in sorted(root.rglob(f"{library}-*")):
        version = directory.name[len(library) + 1:]
        # A hyphen means the folder belongs to a longer library name (SD vs SD-SLS);
        # a folder without crawled topics is a product folder, not a version.
        if directory.is_dir() and "-" not in version and any(directory.glob("*.md")):
            versions[version] = directory
    return versions


def slugify(text: str, limit: int = 40) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return value[:limit].rstrip("-") or "ewm"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--corpus",
        action="append",
        default=None,
        help="Low-level: directory or file to load. Repeat it to combine several.",
    )
    parser.add_argument("--question", default=None)
    parser.add_argument("--question-file", default=None, help="Read the question from a file instead.")
    parser.add_argument("--topic", default=None, help="Feature to ask about, e.g. putaway.")
    parser.add_argument("--version", action="append", default=None, help="Crawled version to use, e.g. 2023.003. Repeatable.")
    parser.add_argument("--from", dest="from_version", default=None, help="Older version for an upgrade question.")
    parser.add_argument("--to", dest="to_version", default=None, help="Newer version for an upgrade question.")
    parser.add_argument("--cumulative", action="store_true", help="Use the cumulative knowledge document (all versions).")
    parser.add_argument("--library", default="EWM")
    parser.add_argument("--corpus-root", default=str(ROOT / "corpus"))
    parser.add_argument("--list-versions", action="store_true", help="List crawled versions and exit.")
    parser.add_argument("--effort", default="high", choices=["low", "high", "max"])
    parser.add_argument("--max-tokens", type=int, default=16_000)
    parser.add_argument("--budget", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--out", default=str(ROOT / "answers"))
    parser.add_argument("--dry-run", action="store_true", help="Pack and print stats without calling the API.")
    parser.add_argument(
        "--dedupe-versions",
        default=None,
        help="Low-level: latest version label; keep it complete and only changed topics from older ones.",
    )
    args = parser.parse_args()

    load_dotenv()
    versions = available_versions(Path(args.corpus_root), args.library)
    if args.list_versions:
        for version in versions:
            print(version)
        return 0

    if args.from_version or args.to_version:
        if not (args.from_version and args.to_version):
            parser.error("--from and --to must be used together")
        missing = [v for v in (args.from_version, args.to_version) if v not in versions]
        if missing:
            parser.error(f"version(s) {missing} not crawled; available: {', '.join(versions)}")
        corpora = [str(versions[args.from_version]), str(versions[args.to_version])]
        dedupe_label = versions[args.to_version].name
    elif args.version:
        missing = [v for v in args.version if v not in versions]
        if missing:
            parser.error(f"version(s) {missing} not crawled; available: {', '.join(versions)}")
        corpora = [str(versions[v]) for v in args.version]
        dedupe_label = args.dedupe_versions
    elif args.corpus:
        corpora = args.corpus
        dedupe_label = args.dedupe_versions
    elif args.cumulative:
        corpora = []
        dedupe_label = None
    else:
        if not versions:
            parser.error(f"no crawled versions under {args.corpus_root}")
        corpora = [str(list(versions.values())[-1])]
        dedupe_label = args.dedupe_versions

    if args.cumulative:
        knowledge_files = sorted((ROOT / "knowledge").glob(f"{args.library}-cumulative-*.md"))
        if not knowledge_files:
            print("error: no cumulative knowledge document; run build_knowledge_base.py first", file=sys.stderr)
            return 1
        corpora = [str(knowledge_files[-1])]
        dedupe_label = None

    if args.question_file:
        question = Path(args.question_file).read_text(encoding="utf-8").strip()
    elif args.question:
        question = args.question
    elif args.from_version and args.to_version:
        question = UPGRADE_TEMPLATE.format(
            older=args.from_version, newer=args.to_version, topic=args.topic or "all documented areas"
        )
    elif args.topic:
        question = HOWTO_TEMPLATE.format(topic=args.topic)
    else:
        question = DEFAULT_QUESTION

    documents = []
    for corpus in corpora:
        label = Path(corpus).name if Path(corpus).is_dir() else Path(corpus).stem
        for document in load_documents([corpus]):
            # Prefix the path so topics from different versions stay distinguishable.
            documents.append(replace(document, rel_path=f"{label}/{document.rel_path}"))
    documents.sort(key=lambda d: d.rel_path.lower())

    if dedupe_label:
        documents, dedupe_stats = dedupe_versions(documents, dedupe_label)
        dropped = ", ".join(f"{k}: {v}" for k, v in sorted(dedupe_stats["dropped"].items()))
        print(
            f"[sap-help] dedupe: kept {dedupe_stats['kept']} of {dedupe_stats['total']} topics "
            f"({dedupe_label} complete; unchanged topics dropped - {dropped})"
        )
        note = (
            "PACKING NOTE - read before concluding that something was removed.\n\n"
            f"This context contains the COMPLETE {dedupe_label} library, plus only the\n"
            "topics whose content differs from it in the older versions listed in the manifest.\n"
            "Topics from the older versions that are byte-identical (apart from version/source\n"
            "headers) were omitted on purpose: their absence from the context does NOT mean the\n"
            "topic was added in the newer version. A topic counts as new or removed only when it\n"
            "is present in one version's manifest section and not in another's.\n"
        )
        documents.insert(
            0, Document(rel_path="0000-packing-note.md", kind="text", text=note, n_bytes=len(note))
        )

    stats = room_stats(documents)
    if not stats["readable"]:
        print(f"error: no readable documents in {corpora}", file=sys.stderr)
        return 1
    packed = pack_documents(documents, max_tokens=args.budget)
    print(
        f"[sap-help] {len(packed.documents)} topics, {packed.chars:,} chars, "
        f"~{packed.est_tokens:,} tokens (estimated), fingerprint {packed.fingerprint}"
    )

    if args.dry_run:
        return 0

    client = SubQClient()
    started = time.monotonic()
    result = client.chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": packed.text},
            {"role": "user", "content": f"=== QUESTION ===\n{question}"},
        ],
        reasoning_effort=args.effort,
        max_tokens=args.max_tokens,
        cache_key=f"sap-help-{packed.fingerprint}",
    )
    elapsed = time.monotonic() - started
    usage = result.usage
    print(
        f"[sap-help] {elapsed:,.0f}s | {usage.prompt_tokens:,} input ({usage.cached_tokens:,} cached) | "
        f"{usage.completion_tokens:,} output | ~${usage.cost_usd():.4f}"
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{slugify(args.topic or question[:40])}.md"
    target.write_text(
        f"# {question}\n\n"
        f"- corpus: `{', '.join(corpora)}`\n"
        f"- {len(packed.documents)} topics, ~{packed.est_tokens:,} tokens (estimated)\n"
        f"- model: `{result.model}`, reasoning effort `{args.effort}`\n"
        f"- usage: {usage.prompt_tokens:,} input ({usage.cached_tokens:,} cached), "
        f"{usage.completion_tokens:,} output, ~${usage.cost_usd():.4f}, {elapsed:,.0f}s\n\n"
        f"---\n\n{result.content}\n",
        encoding="utf-8",
    )
    print(f"[sap-help] wrote {target}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SubQError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(3)
