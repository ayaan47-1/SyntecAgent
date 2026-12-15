# Retrieval eval — 50-question gold set

Run: 2026-12-15, `python3 -m eval.run` (production_k=10, fetch_n=50) against a copy of the local
`./chroma_db` (796 chunks: 672 + 117 workbook chunks from the two XLSX files, 3 Module Database,
4 sample files). Embeddings: `text-embedding-3-small`. Cases: `eval/cases.json`.

Mix: 15 easy / 20 medium / 15 hard. No question was tuned after seeing a score; misses are kept.
Easy/medium/hard were assigned by how the question is worded (shared keywords, synonyms, shorthand,
one row among many similar rows), not by outcome.

## Summary

| group | n | R@1 | R@3 | R@5 | R@10 | MRR |
|---|---|---|---|---|---|---|
| overall | 50 | 0.58 | 0.78 | 0.82 | 0.90 | 0.697 |
| easy | 15 | 0.87 | 0.93 | 0.93 | 0.93 | 0.900 |
| medium | 20 | 0.50 | 0.75 | 0.80 | 0.80 | 0.642 |
| hard | 15 | 0.40 | 0.67 | 0.73 | 1.00 | 0.568 |

recall@50 (wide fetch) = 0.96. Verdict printed by the tool: RETRIEVAL_OK (recall@10 >= 0.90).
The earlier 12-case run (recall@10 = 1.00, MRR 0.896) was easier; the 12 old cases still score
recall@10 = 1.00 here.

## Worst-ranked questions

1. `abbrev-sprinklers` (easy): "What abbreviation do we use for sprinklers?" — MISS (not in top 50).
2. `pdf-buildusa-focus` (medium): "What are the key focus areas of the BuildUSA prototype initiative?" — MISS (the sample.pdf chunk is not in top 50).
3. `mf-sump-pump` (medium): "Which MasterFormat entry covers sump pumps?" — rank 13 (then abbrev-nurse-call 12, family-grid-troffer 11, roof-edge-strip 10).

## Verification of expected_contains

Each `expected_contains` was checked against every chunk in `./chroma_db` with
`python3 -m eval.verify_cases` (reads chunks locally, no API). Every one matches 1-4 chunks
(max 4); the count is stored per case as `chunk_matches` in `eval/cases.json`. Matches above 1
are duplicates of the same row in the original and `_normalized` workbook, or in two sheets that
repeat the same table, so they are the same fact, not different answers.

## Full output

```
Retrieval eval — 50 cases (production_k=10, fetch_n=50)

  case                   diff     rank  top-k query
  ---------------------- ------- -----  ----- ----------------------------------------
  project-name           easy        1  yes   How do I abbreviate the project title and pick a sector code
  bim-filename           easy        1  yes   What is the naming template for a BIM model file by discipli
  notes                  easy        1  yes   What are the conventions for naming notes in the Revit templ
  schedules              easy        1  yes   How should schedules be named?
  views                  easy        1  yes   What is the naming convention for views?
  families               easy        1  yes   How are Revit families named?
  detail-name            easy        1  yes   What is the smart and dumb detail item naming convention?
  sheets-discipline      medium      1  yes   How are drawing sheets numbered per discipline?
  uniformat              medium      1  yes   Where are the UniFormat element classification codes?
  variable-data          medium      4  yes   What is the abbreviation lookup for Revit categories?
  masterformat           medium      1  yes   What MasterFormat codes exist for masonry mortaring?
  mortar-type-m          medium      2  yes   What is the classification code for Type M mortar?
  project-title-length   easy        1  yes   What's the maximum length allowed for the abbreviated projec
  sheet-range-elevators  easy        1  yes   What sheet number range do elevator drawings use?
  dfma-reference         easy        1  yes   Where can I read more about DfMA?
  classification-mgmt    easy        1  yes   What does classification management actually mean?
  family-casework-4drawer easy        2  yes   What's the family name for a four-drawer base cabinet?
  abbrev-sprinklers      easy     MISS  no    What abbreviation do we use for sprinklers?
  note-code-general      easy        1  yes   What does GN stand for in a note code?
  cost-scale-bracket     easy        1  yes   What cost brackets can go in the project number?
  project-abbrev-example medium      1  yes   Is there a sample of how a hospital renovation title gets sh
  cost-scale-3m          medium      1  yes   Our job is about $3.2M, which cost scale do I pick?
  bim-originator-structural medium      1  yes   Which company name goes in the originator slot for structura
  general-notes-division medium      3  yes   How are project-wide general notes organized and which spec 
  text-vs-key-notes      medium      2  yes   What's the practical difference between a key note and a pla
  detail-smart-1hr-nlb   medium      1  yes   How do I name a smart detail for a 1 hour non-load-bearing w
  family-grid-troffer    medium     11  no    Family name for a 2x1 fluorescent troffer in a lay-in grid c
  sheet-range-it-telecom medium      1  yes   Which sheet numbers are reserved for IT and telecom plans in
  uniformat-code-analysis medium      2  yes   What's the UniFormat number for code analysis and its Master
  uniformat-revit-param  medium      1  yes   Which Revit parameter should store the UniFormat number?
  abbrev-nurse-call      medium     12  no    4-letter abbreviation for nurse call devices?
  mf-defibrillator-cabinet medium      2  yes   What's the classification code for a defibrillator cabinet?
  mf-sump-pump           medium     13  no    Which MasterFormat entry covers sump pumps?
  uniclass-origin        medium      1  yes   Who produces Uniclass and what country is it from?
  pdf-buildusa-focus     medium   MISS  no    What are the key focus areas of the BuildUSA prototype initi
  hospital-model-name    hard        1  yes   I'm setting up a new project for a hospital, what do I call 
  aed-box                hard        3  yes   where does the AED box in the corridor get classified
  owner-salvage          hard        2  yes   Owner wants the old fixtures back after demo, what code is t
  roof-edge-strip        hard       10  yes   code for that tapered wood strip at the roof edge
  sound-batts            hard        6  yes   What do I use for sound-deadening batts above the ceilings?
  frosted-glass          hard        1  yes   code for frosted tempered glazing?
  speed-hump             hard        2  yes   Classification for a speed hump in the parking lot
  existing-unchanged-flag hard        3  yes   How do I flag on a note that an existing item stays as it is
  minimize-one-off-notes hard        1  yes   Can I just type a one-off note on the drawing whenever I nee
  dumb-detail-2hr        hard        1  yes   wat do i name a 2hr nlb wall detail thats just linework
  ffe-sched              hard        6  yes   ffe sched naming?
  sheet-room-names       hard        1  yes   Which sheet is for the room name legend in the general set?
  changing-room-benches  hard        4  yes   Where do the benches in changing rooms get their code?
  historic-preservation  hard        6  yes   Which UniFormat line is for old-building preservation requir
  module-6drawer         hard        1  yes   Did anyone already add a 6-drawer base cabinet module throug

  group        n    R@1    R@3    R@5   R@10     MRR
  overall     50   0.58   0.78   0.82   0.90   0.697
  easy        15   0.87   0.93   0.93   0.93   0.900
  medium      20   0.50   0.75   0.80   0.80   0.642
  hard        15   0.40   0.67   0.73   1.00   0.568

  recall@50 (wide fetch) : 0.96

  VERDICT: RETRIEVAL_OK
  Retrieval is NOT the bottleneck. The right context already lands within the production cutoff, so a reranker won't move the needle — look at generation/prompting or lean on the SQL tools.
```
