"""Retrieve the top-k chunks of a corpus, for an ablation (whole context vs retrieved pieces)."""

import argparse
import math
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "dangling"))

from dangling.ingest import load_documents  # noqa: E402


def tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 3]


parser = argparse.ArgumentParser()
parser.add_argument("--corpus", action="append", required=True)
parser.add_argument("--query-file", required=True)
parser.add_argument("--budget", type=int, default=32000)
parser.add_argument("--out", required=True)
args = parser.parse_args()

documents = load_documents(args.corpus)
chunks = [
    (document.rel_path, start, document.text[start:start + 6000])
    for document in documents
    for start in range(0, max(1, len(document.text)), 6000)
]
query = Counter(tokens(Path(args.query_file).read_text(encoding="utf-8")))
frequency = Counter()
for _, _, chunk in chunks:
    frequency.update(set(tokens(chunk)))
total = len(chunks)

ranked = []
for path, start, chunk in chunks:
    counts = Counter(tokens(chunk))
    score = sum(
        query[term] * (1 + math.log(counts[term])) * (math.log((total + 1) / (frequency[term] + 1)) + 1)
        for term in query
        if term in counts
    )
    ranked.append((score, path, start, chunk))
ranked.sort(reverse=True)

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
used = kept = 0
for score, path, start, chunk in ranked:
    if used >= args.budget * 4:
        break
    kept += 1
    used += len(chunk)
    (out / f"{kept:03d}.md").write_text(
        f"# Retrieved chunk {kept} from {path} (offset {start}, score {score:.0f})\n\n{chunk}\n",
        encoding="utf-8",
    )
print(f"kept {kept} chunks, {used:,} chars (~{used // 4:,} tokens) from {len(documents)} documents")
