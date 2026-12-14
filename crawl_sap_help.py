#!/usr/bin/env python
"""Crawl SAP Help documentation for one product into a local text corpus.

The corpus is SAP's copyrighted content. It is downloaded on your machine and
kept out of version control (see .gitignore): this repository ships the crawler,
not the documents.

    # every maintained version of EWM (2021 onward) - long, run it in background
    python sap-help-atlas/crawl_sap_help.py --all-versions --workers 3

    # one version only
    python sap-help-atlas/crawl_sap_help.py --deliverable 41810909 --label 2025.002

    # smoke test
    python sap-help-atlas/crawl_sap_help.py --versions 2025.002 --limit 5

How it works (discovered from the Help Portal web app):
1. ``/http.svc/deliverableInfo?deliverable_id=<id>`` lists every release of a
   documentation set, each with its own numeric deliverable id;
2. one ``/http.svc/pagecontent`` request per version returns its complete table
   of contents (``fullToc``);
3. every TOC node is a topic page, fetched with ``deliverableInfo=0`` (24x less
   traffic than the default) and converted from HTML to text.
   ``buildNo`` is not required: the numeric id selects the version.

Everything is resumable: existing files are skipped, so an interrupted crawl can
be restarted safely.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://help.sap.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; dangling-corpus-fetcher)",
    "Accept": "application/json, text/plain, */*",
}
ROOT = Path(__file__).resolve().parent
DEFAULT_CORPUS = ROOT / "corpus"

DEFAULTS = {
    "product": "SAP_EXTENDED_WAREHOUSE_MANAGEMENT",
    "deliverable": "41810909",
    "seed": "4ecb88b8b2422afee10000000a42189e.html",
}

_print_lock = threading.Lock()


def log(message: str) -> None:
    with _print_lock:
        print(message, flush=True)


class _TextExtractor(HTMLParser):
    """Small HTML to text converter: keeps block structure, drops scripts/styles."""

    SKIP = {"script", "style", "noscript", "svg", "template"}
    BLOCK = {
        "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
        "tr", "td", "th", "table", "section", "article", "header", "footer",
        "pre", "blockquote", "dd", "dt", "dl",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in raw.splitlines()]
        output: list[str] = []
        blank = 0
        for line in lines:
            if line:
                output.append(line)
                blank = 0
            elif blank == 0:
                output.append("")
                blank = 1
        return "\n".join(output).strip()


def html_to_text(markup: str) -> str:
    parser = _TextExtractor()
    parser.feed(markup)
    parser.close()
    return parser.text()


def _request(url: str, timeout: int = 180, retries: int = 3) -> bytes:
    request = urllib.request.Request(url, headers=HEADERS)
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
            last_error = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"could not fetch {url}: {last_error!r}")


def fetch_deliverable_info(deliverable_id: str) -> dict:
    url = f"{BASE}/http.svc/deliverableInfo?{urllib.parse.urlencode({'deliverable_id': deliverable_id})}"
    return json.loads(_request(url)).get("data", {})


def fetch_page(deliverable_id: str, file_path: str, with_info: bool) -> dict:
    params = {
        "deliverableInfo": 1 if with_info else 0,
        "deliverable_id": deliverable_id,
        "file_path": file_path,
    }
    url = f"{BASE}/http.svc/pagecontent?{urllib.parse.urlencode(params)}"
    return json.loads(_request(url))["data"]


def flatten(toc: list[dict]) -> list[dict]:
    entries: list[dict] = []

    def walk(nodes: list[dict], breadcrumb: list[str], depth: int) -> None:
        for node in nodes:
            title = re.sub(r"\s+", " ", str(node.get("t") or "")).strip()
            path = breadcrumb + ([title] if title else [])
            if node.get("u"):
                entries.append({"title": title, "u": node["u"], "breadcrumb": path, "depth": depth})
            walk(node.get("c") or [], path, depth + 1)

    walk(toc, [], 1)
    return entries


def slug(text: str, limit: int = 70) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return (value[:limit].rstrip("-")) or "topic"


def releases_of(deliverable_id: str, include_oom: bool = False) -> list[dict]:
    data = fetch_deliverable_info(deliverable_id)
    by_version: dict[str, dict] = {}
    for release in data.get("releases", []):
        version = str(release.get("v", ""))
        if release.get("l") != "en-US" or version.endswith(".latest"):
            continue
        if release.get("versionOom") and not include_oom:
            continue
        if not release.get("id"):
            continue
        current = by_version.get(version)
        # The same version can appear twice (legacy format and html5): keep the
        # html5.uacp one, which is the format the crawler can read.
        if current is None or (
            release.get("transtype") == "html5.uacp"
            and current.get("transtype") != "html5.uacp"
        ):
            by_version[version] = release

    def sort_key(release: dict) -> tuple[int, str]:
        match = re.match(r"(\d{4})", str(release.get("v", "")))
        return (int(match.group(1)) if match else 0, str(release.get("v", "")))

    return sorted(by_version.values(), key=sort_key)


def raw_releases(deliverable_id: str) -> list[dict]:
    return fetch_deliverable_info(deliverable_id).get("releases") or []


def resolve_seed(deliverable_id: str, seed: str | None) -> str:
    """Find the root page of a deliverable from its release list when none was captured."""
    if seed:
        return seed
    try:
        releases = raw_releases(deliverable_id)
    except Exception:  # noqa: BLE001 - best effort
        releases = []
    for release in releases:
        if str(release.get("id")) == str(deliverable_id) and release.get("p"):
            return str(release["p"])
    for release in releases:
        if release.get("p"):
            return str(release["p"])
    return DEFAULTS["seed"]


def crawl_version(release: dict, args: argparse.Namespace) -> dict:
    deliverable_id = str(release["id"])
    seed = release.get("p") or DEFAULTS["seed"]

    log(f"[{release.get('v') or '?'}] deliverable {deliverable_id}: reading table of contents...")
    try:
        page = fetch_page(deliverable_id, seed, with_info=True)
    except Exception as exc:  # noqa: BLE001
        log(f"[{release.get('v') or '?'}] FAILED to read TOC: {exc}")
        return {
            "version": str(release.get("v") or "?"), "topics": 0, "saved": 0,
            "skipped": 0, "failed": 1, "chars": 0,
        }
    deliverable = page.get("deliverable") or {}
    # The document itself knows its version; that is the honest folder name.
    version = str(release.get("v") or deliverable.get("version") or "unknown")
    target = Path(args.corpus) / args.product / f"{args.library}-{version}"
    target.mkdir(parents=True, exist_ok=True)
    entries = flatten(deliverable.get("fullToc") or [])
    if args.limit:
        entries = entries[: args.limit]
    log(
        f"[{version}] {deliverable.get('title')} | {len(entries)} topics | "
        f"loio {deliverable.get('loio')}"
    )
    if not entries:
        return {"version": version, "topics": 0, "saved": 0, "skipped": 0, "failed": 1}

    meta_path = target / "_toc.json"
    meta_path.write_text(
        json.dumps(
            {"release": release, "deliverable": deliverable, "entries": entries},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    counters = {"saved": 0, "skipped": 0, "failed": 0, "chars": 0}
    counter_lock = threading.Lock()

    def fetch_one(index: int, entry: dict) -> None:
        name = f"{index:04d}-{slug(entry['title'])}.md"
        destination = target / name
        if destination.exists() and destination.stat().st_size > 0 and not args.force:
            with counter_lock:
                counters["skipped"] += 1
                counters["chars"] += destination.stat().st_size
            return
        try:
            data = fetch_page(deliverable_id, entry["u"], with_info=False)
        except Exception:  # noqa: BLE001
            with counter_lock:
                counters["failed"] += 1
            return
        if args.delay:
            time.sleep(args.delay)
        body = html_to_text(data.get("body") or "")
        source = (
            f"{BASE}/docs/{args.product}/{deliverable.get('loio', '')}/{entry['u']}"
            f"?version={deliverable.get('version', '')}&state=PRODUCTION"
        )
        content = (
            f"# {entry['title']}\n\n"
            f"- Version: {version}\n"
            f"- Breadcrumb: {' > '.join(entry['breadcrumb'])}\n"
            f"- Source: {source}\n"
            f"- File path: {entry['u']}\n\n"
            f"{body}\n"
        )
        destination.write_text(content, encoding="utf-8")
        with counter_lock:
            counters["saved"] += 1
            counters["chars"] += len(content)
            done = counters["saved"] + counters["skipped"] + counters["failed"]
            if done % 200 == 0:
                log(f"[{version}] {done}/{len(entries)} ({counters['chars']:,} chars)")

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fetch_one, index, entry) for index, entry in enumerate(entries, 1)]
        for future in as_completed(futures):
            future.result()
    elapsed = time.monotonic() - started
    missing = [
        {"title": entry["title"], "file_path": entry["u"], "breadcrumb": " > ".join(entry["breadcrumb"])}
        for index, entry in enumerate(entries, start=1)
        if not (target / f"{index:04d}-{slug(entry['title'])}.md").exists()
    ]
    if missing:
        (target / "_missing.json").write_text(
            json.dumps(missing, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    log(
        f"[{version}] done: {counters['saved']} saved, {counters['skipped']} skipped, "
        f"{counters['failed']} failed ({len(missing)} topics still missing) | "
        f"{counters['chars']:,} chars | {elapsed:.0f}s"
    )
    return {"version": version, "topics": len(entries), **counters}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--product", default=DEFAULTS["product"])
    parser.add_argument("--library", default="EWM", help="Short name used for the corpus folders, e.g. EWM or MM.")
    parser.add_argument("--deliverable", default=DEFAULTS["deliverable"], help="numeric deliverable id")
    parser.add_argument("--seed", default=None, help="Topic file path used as TOC seed (resolved automatically if omitted).")
    parser.add_argument("--label", default=None, help="version label for the output folder (single version mode)")
    parser.add_argument("--all-versions", action="store_true", help="crawl every listed release")
    parser.add_argument("--versions", default=None, help="comma separated versions, e.g. 2023.000,2025.002")
    parser.add_argument("--include-oom", action="store_true", help="also crawl out-of-maintenance releases")
    parser.add_argument("--workers", type=int, default=3, help="concurrent requests (default 3)")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between requests per worker")
    parser.add_argument("--limit", type=int, default=0, help="crawl at most N topics per version")
    parser.add_argument("--identify", action="store_true", help="Print what a deliverable id is and exit.")
    parser.add_argument("--force", action="store_true", help="re-download existing files")
    parser.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    args = parser.parse_args()

    if args.identify:
        page = fetch_page(args.deliverable, resolve_seed(args.deliverable, args.seed), with_info=True)
        deliverable = page.get("deliverable") or {}
        entries = flatten(deliverable.get("fullToc") or [])
        print(f"title:   {deliverable.get('title')}")
        print(f"version: {deliverable.get('version')}")
        print(f"loio:    {deliverable.get('loio')}")
        print(f"topics:  {len(entries)}")
        return 0

    if args.all_versions or args.versions:
        releases = releases_of(args.deliverable, include_oom=args.include_oom)
        if args.versions:
            wanted = {v.strip() for v in args.versions.split(",") if v.strip()}
            releases = [r for r in releases if str(r.get("v")) in wanted]
        log(f"releases to crawl: {[r.get('v') for r in releases]}")
    else:
        # Single version: name the folder with the real release label, not "current".
        label, seed = args.label, args.seed
        if not label or not seed:
            try:
                for release in releases_of(args.deliverable, include_oom=True):
                    if str(release.get("id")) == str(args.deliverable):
                        label = label or str(release.get("v"))
                        seed = seed or release.get("p")
                        break
            except Exception:  # noqa: BLE001 - labelling is best effort
                pass
        seed = resolve_seed(args.deliverable, seed)
        releases = [
            {"id": args.deliverable, "v": label, "p": seed, "n": label or "latest"}
        ]

    results = []
    for release in releases:
        try:
            results.append(crawl_version(release, args))
        except KeyboardInterrupt:
            log("interrupted: already downloaded topics are kept")
            return 130
    log("summary:")
    for result in results:
        log(f"  {result['version']:<10} topics {result['topics']:>5} saved {result['saved']:>5} "
            f"skipped {result['skipped']:>5} failed {result['failed']:>4} "
            f"chars {result.get('chars', 0):,}")
    log("note: SAP's content stays local and is gitignored; do not redistribute it.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.exit(130)
