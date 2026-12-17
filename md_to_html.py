#!/usr/bin/env python
"""Render Markdown answers as styled HTML for reading and screenshotting.

    python sap-help-atlas/md_to_html.py answers/*.md
"""

import argparse
import html
import re
from pathlib import Path

CSS = (
    "body{background:#0d1117;color:#e6edf3;font:16px/1.6 system-ui,sans-serif;margin:0}"
    "main{max-width:1000px;margin:auto;padding:48px 28px 120px}"
    "h2{border-bottom:1px solid #30363d;padding-bottom:6px;margin-top:36px}"
    "code{background:#161b22;border:1px solid #30363d;border-radius:5px;padding:1px 5px;font-size:13px}"
    "pre{background:#0b0f14;border:1px solid #30363d;border-radius:10px;padding:14px;overflow:auto}"
    "pre code{border:none;background:none;padding:0}"
    "blockquote{border-left:3px solid #30363d;color:#8b949e;margin:14px 0;padding:6px 16px}"
    "table{border-collapse:collapse;width:100%;font-size:13.5px;margin:16px 0}"
    "th,td{border:1px solid #30363d;padding:8px 10px;text-align:left;vertical-align:top}"
    "th{background:#161b22}tr:nth-child(even) td{background:#11161d}"
    ".wrap{overflow-x:auto}"
)


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def convert(markdown):
    lines, out, i = markdown.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape(chr(10).join(code)) + "</code></pre>")
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                    rows.append(cells)
                i += 1
            head, body = rows[0], rows[1:]
            table = ["<div class=wrap><table><tr>" + "".join("<th>" + inline(c) + "</th>" for c in head) + "</tr>"]
            for row in body:
                table.append("<tr>" + "".join("<td>" + inline(c) + "</td>" for c in row) + "</tr>")
            table.append("</table></div>")
            out.append("".join(table))
            continue
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            tag = "ol" if re.match(r"^\s*\d+\.", line) else "ul"
            out.append(f"<{tag}>")
            while i < len(lines):
                item = re.match(r"^\s*([-*]|\d+\.)\s+(.*)$", lines[i])
                if not item:
                    break
                content = [item.group(2)]
                i += 1
                while (
                    i < len(lines)
                    and lines[i].strip()
                    and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i])
                    and not lines[i].startswith(("|", "#", ">", "```"))
                ):
                    content.append(lines[i].strip())
                    i += 1
                out.append("<li>" + inline(" ".join(content)) + "</li>")
            out.append(f"</{tag}>")
            continue
        if line.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].startswith(">"):
                quote.append(lines[i].lstrip("> "))
                i += 1
            out.append("<blockquote>" + inline(" ".join(quote)) + "</blockquote>")
            continue
        if not line.strip() or line.strip() == "---":
            i += 1
            continue
        paragraph = []
        while (
            i < len(lines)
            and lines[i].strip()
            and not lines[i].startswith(("|", "#", ">", "```"))
            and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i])
            and lines[i].strip() != "---"
        ):
            paragraph.append(lines[i].strip())
            i += 1
        out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
    return chr(10).join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()
    for name in args.files:
        source = Path(name)
        markdown = source.read_text(encoding="utf-8")
        target = (
            Path(args.out_dir) / f"{source.stem}.html"
            if args.out_dir
            else source.with_suffix(".html")
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "<!doctype html><meta charset=utf-8><style>"
            + CSS
            + "</style><main>"
            + convert(markdown)
            + "</main>",
            encoding="utf-8",
        )
        print(f"wrote {target} ({target.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
