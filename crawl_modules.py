#!/usr/bin/env python
"""Crawl (and optionally index) every SAP module registered in modules.json.

    python sap-help-atlas/crawl_modules.py --modules EWM --latest
    python sap-help-atlas/crawl_modules.py --modules SD,MM,TM --build-knowledge
    python sap-help-atlas/crawl_modules.py --all --all-versions

A module needs `deliverable` and `seed` in modules.json: capture one
`pagecontent` request in the browser for that module (see the README).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "modules.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modules", default=None, help="Comma separated subset, e.g. SD,MM. Default: all.")
    parser.add_argument("--all", action="store_true", help="Every module in the catalog.")
    parser.add_argument("--latest", action="store_true", help="Only the latest release of each module.")
    parser.add_argument("--all-versions", action="store_true", help="Every maintained release.")
    parser.add_argument("--include-oom", action="store_true", help="Also out-of-maintenance releases.")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--build-knowledge", action="store_true", help="Build the cumulative knowledge document per module.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    catalog = {key: value for key, value in catalog.items() if not key.startswith("_")}
    if args.modules:
        wanted = [item.strip().upper() for item in args.modules.split(",") if item.strip()]
    else:
        wanted = list(catalog)
    if not args.latest and not args.all_versions:
        parser.error("choose --latest or --all-versions")

    results: list[tuple[str, int]] = []
    for library in wanted:
        config = catalog.get(library)
        if config is None:
            print(f"[{library}] not in modules.json - skipped")
            continue
        if not config.get("deliverable"):
            print(f"[{library}] skipped: no deliverable id yet (see modules.json)")
            continue
        command = [
            sys.executable, str(ROOT / "crawl_sap_help.py"),
            "--product", config.get("product") or library,
            "--library", library,
            "--deliverable", str(config["deliverable"]),
            "--workers", str(args.workers),
        ]
        if config.get("seed"):
            command += ["--seed", config["seed"]]
        if args.all_versions:
            command.append("--all-versions")
            if args.include_oom:
                command.append("--include-oom")
        print(f"[{library}] {' '.join(command[1:])}")
        if args.dry_run:
            results.append((library, 0))
            continue
        code = subprocess.call(command)
        results.append((library, code))
        if args.build_knowledge and code == 0:
            knowledge = subprocess.call(
                [sys.executable, str(ROOT / "build_knowledge_base.py"), "--library", library]
            )
            results.append((f"{library} knowledge", knowledge))

    print("\nsummary:")
    for name, code in results:
        print(f"  {name:<24} exit {code}")
    return 0 if all(code == 0 for _, code in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
