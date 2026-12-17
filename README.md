# SAP Help Atlas

**The complete SAP Help library of every release, in one context.**

SAP Help is a few thousand topics per release, a new release every few months, and no way to ask
"how did this procedure look in the release my client is on?". This project crawls the complete
Help library of a product, keeps every version, builds one cumulative cross-version knowledge
document, and answers questions over it with **SubQ Savant** (4M-token context) in a single
request - no retrieval, no chunking, no summarising away the part that mattered.

Built for [The Contextmaxxing Competition](https://subq.ai/contextmax).

> The corpus is SAP's copyrighted content. It is fetched on your machine and never committed:
> `corpus/`, `knowledge/`, `answers/` and `scratch/` are gitignored. This repository ships the
> tooling, not the documents.

## Why long context is load-bearing

| Question | With retrieval | With the whole library in context |
| --- | --- | --- |
| "How is putaway processed in 2023 FPS03?" | Top-k chunks of a 1200-topic release, with the steps split across pages | The complete release, every cross-reference resolvable |
| "What changed between 2023 FPS03 and 2025 FPS02?" | Impossible: you cannot retrieve a *diff* you never computed | Every delta, topic by topic |
| "Which functionality disappeared in 2021-2025?" | Removals are absences: retrieval always returns something | The full removal list is enumerable |
| "What does the client's release document that the current one does not?" | Two retrieval contexts, no way to compare them | Both releases at once |

Each EWM release is about 1.2M tokens, so three releases still fit in one Savant request.

## What was measured

13 maintained releases of the EWM library (2021.000 to 2025.002) were crawled:

| | |
| --- | --- |
| Releases | 13 (2021.000 ... 2025.002; SAP has no 2024 release of this set) |
| Topics per release | 1087 to 1227 |
| Tokens per release | ~1.11M to ~1.29M (estimated, chars/4) |
| All releases | ~15.75M tokens |
| Cumulative knowledge document | 7.82M chars - estimated ~1.95M tokens, the API counted 2.59M - fits in one request |

Across the whole corpus - EWM plus 22 other documentation sets (SD, SD-SLS, SD-BIL, SD-BF, LE,
LE-SHP, LO, LO-SGT, MM, TM, QM, PP, MDG, ACC, XAPP, AFC, IND, FI in four sets, FSCM) - the current
versions sum to about 5.5M tokens: any 3-4 modules still fit in one request, all of them do not.

The chars/4 estimate is only an estimate: measured runs came 4% to 30% above it, depending on
the document (diffs and tables tokenise worse than prose). Budget with the higher number.

## Quickstart

Requires Python 3.10+ and a `SUBQ_API_KEY` (environment or `.env`; see
`../dangling/.env.example`). No third-party packages.

```bash
# 1. crawl one product (all maintained releases; resumable)
python sap-help-atlas/crawl_sap_help.py --all-versions --workers 3

# 2. build the cumulative knowledge base (2021 base + per-release deltas)
python sap-help-atlas/build_knowledge_base.py

# 3. ask
python sap-help-atlas/ask_sap_help.py --version 2023.003 --topic putaway
python sap-help-atlas/ask_sap_help.py --from 2023.003 --to 2025.002 --topic putaway
python sap-help-atlas/ask_sap_help.py --cumulative --topic goods receipt
```

`--dry-run` packs the context and prints its size without calling the API. `--list-versions`
shows what has been crawled.

## Tools

| File | What it does |
| --- | --- |
| `crawl_sap_help.py` | Crawls the complete HTML library of every release into `corpus/<product>/<LIBRARY>-<version>/` with a `_toc.json` and `_missing.json` per release. Resumable, concurrent, polite. |
| `modules.json` | Catalog of documentation sets: one entry per library with its numeric deliverable id and seed page. |
| `crawl_modules.py` | Driver: crawls (and optionally indexes) every module in the catalog. |
| `build_knowledge_base.py` | Builds `knowledge/<LIBRARY>-cumulative-<first>-to-<last>.md`: the oldest release complete, then per release the added topics in full, changed topics as diffs, removed topics by title. Base + deltas reconstructs any version exactly. |
| `ask_sap_help.py` | The CLI: selects versions, builds the question, packs the corpus, calls Savant, saves the answer with its usage. |
| `fetch_sap_help.py` | Downloads the curated PDF guides of a product page (master guide, operations guide, security guide...). |

## Multiple modules

Each documentation set gets its own library folder, its own corpus and its own knowledge document:

```bash
# register a module: product, numeric deliverable id, seed page (from one captured request)
# then crawl + index it
python sap-help-atlas/crawl_modules.py --modules MM,QM --latest --build-knowledge

# a discovery run over every module in the catalog
python sap-help-atlas/crawl_modules.py --all --latest --dry-run

# ask about one module
python sap-help-atlas/ask_sap_help.py --library QM --topic inspection lot

# ask across modules (up to ~3M tokens per request)
python sap-help-atlas/ask_sap_help.py --corpus corpus/MM/MM-6.18.latest \
    --corpus corpus/EWM/EWM-2025.002 --topic "goods receipt to putaway integration"
```

`--identify` tells you what a captured deliverable id is:

```bash
python sap-help-atlas/crawl_sap_help.py --deliverable 23795380 --seed 28dbf75305610114e10000000a174cb4.html --identify
# title: Quality Management (QM) | version: 6.18.latest | topics: 794
```

A documentation set is identified by a numeric deliverable id that no public endpoint exposes: it only appears in the browser's `pagecontent` request. One captured URL per set is enough - the crawler resolves every release of it from there.

## How the Help Portal API works

Discovered from the Help Portal web app (`help.sap.com` is a Vue SPA; the endpoints live in its
JS bundle):

| Endpoint | Use |
| --- | --- |
| `GET /http.svc/productpage?product=<id>&version=<v>` | Product landing page: document tree, curated PDF guides |
| `GET /http.svc/deliverableInfo?deliverable_id=<n>` | Every release of a documentation set, each with its own numeric id |
| `GET /http.svc/pagecontent?deliverableInfo=1&deliverable_id=<n>&file_path=<topic>.html` | Deliverable metadata **and the complete table of contents** |
| `GET /http.svc/pagecontent?deliverableInfo=0&deliverable_id=<n>&file_path=<topic>.html` | One topic's HTML body (24x smaller than with `deliverableInfo=1`) |
| `GET /http.svc/elasticsearch?...` | Search: topic URL, LOIO, version |

`buildNo` is accepted but not required: the numeric deliverable id selects the release. That is
what makes crawling every version automatic.

## The knowledge base

`knowledge/EWM-cumulative-2021.000-to-2025.002.md`:

```
# SAP EWM - cumulative knowledge base (2021.000 to 2025.002)
## Versions              <- per-release counts: topics, added, changed, removed, unchanged
# Part 1 - 2021.000 (complete)
# Part 2 - 2021.001 (changes from 2021.000)
# Part 3 - 2021.002 (changes from 2021.001)
...
# Part 13 - 2025.002 (changes from 2025.001)
```

Topics are matched across releases by breadcrumb; the diff ignores whitespace and per-release
metadata, so only real content changes show up. `--changed full` writes the complete new text
instead of a diff.

## What it was used for

All of these are single requests over the corpus:

- a functional map of EWM from the complete 2025.002 library;
- which functionality disappeared between 2021 and 2025 and what replaced it - 129 removals, of
  which only the *Data Management* subtree (archiving, destruction, change documents, personal
  data) is a genuine coverage loss;
- the putaway history: every substantive change per release, plus the current state;
- version-specific usage: putaway in 2021 FPS01, in 2023 FPS03, and the upgrade checklist from
  2023 FPS03 to 2025 FPS02;
- `--version 2023.003 --topic putaway`: procedure, apps (`Process Warehouse Tasks - Putaway`
  F4150, `Confirm Warehouse Tasks`, RF), Customizing and prerequisites, each claim cited.

## Does the long context do the real work? (ablation)

Same question, same model (`subq-savant-1.4`, effort high), same prompt, same source corpus -
only the amount of context differs. Question: *"in which versions did the putaway process
change, and how?"*.

| | Whole history in one request | Retrieval only (TF-IDF, 32k budget) |
| --- | ---: | ---: |
| Input tokens | 2,594,601 | 36,868 |
| Cost | ~US$0.033 | ~US$0.006 |
| Releases with documented putaway changes reported | **8** | **1** (truncated) |

With everything in context the answer walks eight releases with a before/after per change. With
retrieval it reports one diff block and states its own limit: "no diff evidence for
2021.002-2025.002". A better retriever (embeddings, reranking) would recover more, but the
question is exhaustive ("every change") and retrieval returns a fixed budget of chunks no matter
how much changed. Counts read from the two answers; `retrieve.py` builds the retrieved subset and
`ask_sap_help.py` answers both ways.

## Design notes

- **Version selection is a first-class argument.** `--from/--to` automatically packs only the
  changed topics (`dedupe_versions`), so an upgrade question costs 1.6M tokens instead of 2.4M.
- **Deduping is announced, not silent.** The packed context starts with a note telling the model
  that unchanged topics were omitted, so it cannot conclude that a topic was "added".
- **Every topic keeps its breadcrumb, source URL and file path**, so answers cite something you
  can open.
- **Resumable by design.** Files already on disk are skipped; an interrupted crawl or run keeps
  everything it had.
- **No hidden data.** The corpus is fetched from public endpoints into a local, gitignored folder.
- **Model override for comparisons:** `ask_sap_help.py` reads `SUBQ_BASE_URL`, `SUBQ_MODEL` and `SUBQ_API_KEY`, so any OpenAI-compatible model can answer the same packed context. Compare at equal context, or vary one model's context - never both at once.

## Limits

- The crawl favours the English library (`en-US`).
- One topic per release 404s: SAP's own TOC contains a dead entry.
- Releases before 2021 are out of maintenance and use a legacy frameset format; they are skipped
  unless `--include-oom` is passed.
- Token sizes are estimates (the API ships no tokenizer) and can be off by a third on
  diff-heavy documents; each answer header records the real usage after the call.
- This is a documentation aid, not a substitute for testing in a client system.
- SAP Help content is SAP's; check SAP's terms before using it beyond personal reference.

## License

MIT for the code. The documentation content belongs to SAP SE.
