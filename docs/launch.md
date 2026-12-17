# Launch kit - SAP Help Atlas

Fill in the repo URL and your handle.

## X post

### Short

> Every SAP release ships a new Help library, but a client on 2021 FPS01 still asks "how do I
> do this in MY version". SAP Help Atlas puts 13 EWM releases (~15.7M tokens) in front of
> @subquadratic Savant and answers per version, with citations, in one request.
> #BuiltWithSavant #contest

### Long

> A consultant's real question is never "how does EWM do this". It is "how does EWM do this
> *in the release my client is on*".
>
> SAP Help has 13 maintained EWM releases, ~1.2M tokens each. Retrieval answers from whichever
> chunks it finds, usually the newest. So I crawled all of them and built a cumulative knowledge
> base: 2021 complete, then every added, changed and removed topic per release.
>
> With @subquadratic Savant (4M context) the whole history goes in one request:
> - "how is putaway processed in 2023 FPS03?"
> - "what changed for a client upgrading 2023 FPS03 -> 2025 FPS02?"
> - "which functionality disappeared since 2021, and what replaced it?"
> - "what breaks if you split the same history into 32k retrieved chunks?"
>
> The last one is the point. Same model, same question, whole history vs retrieval: with
> everything in context the putaway history lists 8 releases, with retrieval 1.
>
> Answers come back version by version, with app names, transactions and topic citations.
> The regex baseline cannot answer any of those: a removal is an absence, and you cannot
> retrieve a diff you never computed.
>
> Repo: https://github.com/par4987/sap-help-atlas
> #BuiltWithSavant #contest

## Assets

- `docs/assets/sap-help-atlas-card.png` - launch card (13 releases, ~1.2M tokens per release).
- The answer documents under `answers/` are local only (SAP's content): screenshot one for the demo.

## 90-second demo script

| Time | On screen | Voice-over |
| --- | --- | --- |
| 0:00-0:10 | `--list-versions` output | "Thirteen EWM releases, every Help topic, crawled locally." |
| 0:10-0:25 | The knowledge base header + versions table | "2021 complete, then each release as a delta: added, changed, removed." |
| 0:25-0:45 | `ask_sap_help.py --version 2023.003 --topic putaway` | "One command: the whole 2023 FPS03 library in one Savant request." |
| 0:45-1:05 | The answer: steps, F4150, RF transactions, citations | "Procedure, apps, Customizing, every claim cited to a topic and a version." |
| 1:05-1:25 | `--from 2023.003 --to 2025.002 --topic putaway` | "Upgrade impact: it packs only what changed between the two releases and returns before/after." |
| 1:25-1:30 | Repo URL | "SAP Help Atlas. Built with Savant." |

## Screenshots to capture

1. `--list-versions` and the per-release token table.
2. The knowledge base versions table (added / changed / removed per release).
1. The 2023.003 putaway answer with its citations.
4. The upgrade checklist table.

## Entry form

**Project name:** SAP Help Atlas

**Short description (up to 500 characters):**

> SAP Help Atlas crawls the complete SAP Help library of every maintained release of a product,
> builds one cumulative cross-version knowledge base (oldest release complete, then each
> release's added, changed and removed topics as diffs), and answers consultant questions over
> it with SubQ Savant in a single 4M-token request. "How is putaway processed in 2023 FPS03?"
> or "what changed for a client upgrading to 2025 FPS02?" come back version by version, with
> app names, transactions and topic citations. No retrieval: a removed feature is an absence,
> and an absence cannot be retrieved.

**Repo:** https://github.com/par4987/sap-help-atlas

**X post:** <your post URL>
