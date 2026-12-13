#!/usr/bin/env python
"""Fetch SAP Help documentation for one product into a local corpus.

The corpus is SAP's copyrighted content. It is downloaded on your machine and
kept out of version control (see .gitignore): this repository ships the fetcher,
not the documents.

    python sap-help-atlas/fetch_sap_help.py --product SAP_EXTENDED_WAREHOUSE_MANAGEMENT

What it does:
1. asks the Help Portal product page for the product's document tree;
2. collects every downloadable PDF link in it;
3. downloads each PDF into ``corpus/<product>/`` and writes ``manifest.json``.

The HTML library of a product is served by an internal page-content API that
needs numeric deliverable ids and a build number; the product page exposes the
PDF guides, which is what this fetcher takes today.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://help.sap.com"
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
ROOT = Path(__file__).resolve().parent
DEFAULT_CORPUS = ROOT / "corpus"


def http_get(url: str, timeout: int = 180) -> tuple[int, bytes, dict]:
    request = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body, headers, status = response.read(), response.headers, response.status
    except urllib.error.HTTPError as exc:
        body, headers, status = exc.read(), exc.headers, exc.code
    if headers and headers.get("Content-Encoding") == "gzip":
        try:
            body = gzip.decompress(body)
        except OSError:
            pass
    return status, body, dict(headers)


def product_page(product: str, version: str | None, locale: str, state: str) -> dict:
    params = {"product": product, "locale": locale, "state": state}
    if version:
        params["version"] = version
    status, body, _ = http_get(f"{BASE}/http.svc/productpage?{urllib.parse.urlencode(params)}")
    if status != 200:
        raise RuntimeError(f"productpage returned {status} for {product}")
    payload = json.loads(body)
    return payload.get("data", {})


def collect_links(node, path: str = "") -> list[dict]:
    links: list[dict] = []
    if isinstance(node, dict):
        href = node.get("href")
        if isinstance(href, str) and href.startswith(("http://", "https://")):
            links.append(
                {
                    "title": re.sub(r"\s+", " ", str(node.get("title", ""))).strip(),
                    "href": href,
                    "format": node.get("format") or "",
                    "section": path,
                }
            )
        for key, value in node.items():
            links.extend(collect_links(value, f"{path}/{key}" if path else key))
    elif isinstance(node, list):
        for item in node:
            links.extend(collect_links(item, path))
    return links


def safe_name(url: str) -> str:
    name = urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name) or "document.pdf"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--product", default="SAP_EXTENDED_WAREHOUSE_MANAGEMENT")
    parser.add_argument("--version", default=None, help="e.g. 9.5.0.2 (default: the product's latest)")
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--state", default="PRODUCTION")
    parser.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    parser.add_argument("--dry-run", action="store_true", help="List the links without downloading.")
    args = parser.parse_args()

    data = product_page(args.product, args.version, args.locale, args.state)
    version = args.version or data.get("versionId") or data.get("versionName")
    print(f"product: {data.get('productName')}  version: {version}  title: {data.get('title')}")
    links = collect_links(data)
    pdfs = [link for link in links if link["href"].lower().endswith(".pdf") or link["format"] == "pdf"]
    print(f"links: {len(links)}  pdf: {len(pdfs)}")

    target = Path(args.corpus) / args.product
    target.mkdir(parents=True, exist_ok=True)
    manifest = []
    for index, link in enumerate(pdfs, start=1):
        name = f"{index:02d}-{safe_name(link['href'])}"
        destination = target / name
        print(f"  [{index}/{len(pdfs)}] {link['title'][:70]}")
        print(f"        {link['href']}")
        if args.dry_run:
            continue
        if destination.exists():
            print("        already downloaded")
        else:
            status, body, headers = http_get(link["href"])
            if status != 200:
                print(f"        failed: HTTP {status}")
                continue
            destination.write_bytes(body)
            print(f"        saved {name} ({len(body):,} bytes)")
        manifest.append(
            {
                "title": link["title"],
                "file": name,
                "source": link["href"],
                "section": link["section"],
                "bytes": destination.stat().st_size,
            }
        )

    if not args.dry_run:
        manifest_path = target.parent / f"{args.product}.manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        total = sum(item["bytes"] for item in manifest)
        print(f"corpus: {target}  files: {len(manifest)}  total: {total:,} bytes")
        print(f"manifest: {manifest_path}")
        print("note: SAP's content stays local and is gitignored; do not redistribute it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
