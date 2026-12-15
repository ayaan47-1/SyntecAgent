# Reranker / hybrid retrieval eval

Run 2026-12-15, `python3 -m eval.run --mode all`, production_k=10, fetch_n=50, 50 cases, reranker model `BAAI/bge-reranker-base`, embeddings `text-embedding-3-small`, copy of ./chroma_db.

## Overall by mode

| mode | n | R@1 | R@3 | R@5 | R@10 | MRR |
|---|---|---|---|---|---|---|
| baseline | 50 | 0.56 | 0.76 | 0.80 | 0.88 | 0.678 |
| rerank | 50 | 0.56 | 0.80 | 0.84 | 0.90 | 0.685 |
| hybrid | 50 | 0.54 | 0.76 | 0.92 | 0.98 | 0.676 |
| hybrid+rerank | 50 | 0.58 | 0.84 | 0.92 | 0.94 | 0.718 |

## Per difficulty

### easy

| group | n | R@1 | R@3 | R@5 | R@10 | MRR |
|---|---|---|---|---|---|---|
| baseline | 15 | 0.80 | 0.87 | 0.87 | 0.87 | 0.835 |
| rerank | 15 | 0.53 | 0.80 | 0.80 | 0.93 | 0.674 |
| hybrid | 15 | 0.53 | 0.80 | 0.93 | 1.00 | 0.691 |
| hybrid+rerank | 15 | 0.67 | 0.87 | 1.00 | 1.00 | 0.786 |

### medium

| group | n | R@1 | R@3 | R@5 | R@10 | MRR |
|---|---|---|---|---|---|---|
| baseline | 20 | 0.50 | 0.75 | 0.80 | 0.80 | 0.642 |
| rerank | 20 | 0.70 | 0.85 | 0.90 | 0.90 | 0.782 |
| hybrid | 20 | 0.60 | 0.75 | 0.95 | 1.00 | 0.712 |
| hybrid+rerank | 20 | 0.65 | 0.90 | 0.95 | 0.95 | 0.774 |

### hard

| group | n | R@1 | R@3 | R@5 | R@10 | MRR |
|---|---|---|---|---|---|---|
| baseline | 15 | 0.40 | 0.67 | 0.73 | 1.00 | 0.568 |
| rerank | 15 | 0.40 | 0.73 | 0.80 | 0.87 | 0.565 |
| hybrid | 15 | 0.47 | 0.73 | 0.87 | 0.93 | 0.612 |
| hybrid+rerank | 15 | 0.40 | 0.73 | 0.80 | 0.87 | 0.576 |

## Latency per query (retrieval step, excl. shared embedding call)

| mode | mean ms |
|---|---|
| baseline | 18.2 |
| rerank | 1194.9 |
| hybrid | 9.7 |
| hybrid+rerank | 1217.1 |

## Rank changes: rerank vs baseline

| case | diff | baseline | rerank | query |
|---|---|---|---|---|
| `schedules` | easy | 1 | 9 | How should schedules be named? |
| `views` | easy | 1 | 3 | What is the naming convention for views? |
| `variable-data` | medium | 4 | 16 | What is the abbreviation lookup for Revit categories? |
| `mortar-type-m` | medium | 2 | 1 | What is the classification code for Type M mortar? |
| `sheet-range-elevators` | easy | 1 | 2 | What sheet number range do elevator drawings use? |
| `family-casework-4drawer` | easy | 2 | 1 | What's the family name for a four-drawer base cabinet? |
| `abbrev-sprinklers` | easy | 33 | 2 | What abbreviation do we use for sprinklers? |
| `note-code-general` | easy | 1 | 6 | What does GN stand for in a note code? |
| `cost-scale-bracket` | easy | 1 | 2 | What cost brackets can go in the project number? |
| `general-notes-division` | medium | 3 | 1 | How are project-wide general notes organized and which spec division d |
| `detail-smart-1hr-nlb` | medium | 1 | 3 | How do I name a smart detail for a 1 hour non-load-bearing wall? |
| `family-grid-troffer` | medium | 11 | 2 | Family name for a 2x1 fluorescent troffer in a lay-in grid ceiling? |
| `uniformat-code-analysis` | medium | 2 | 1 | What's the UniFormat number for code analysis and its MasterFormat equ |
| `abbrev-nurse-call` | medium | 12 | 4 | 4-letter abbreviation for nurse call devices? |
| `mf-defibrillator-cabinet` | medium | 2 | 1 | What's the classification code for a defibrillator cabinet? |
| `mf-sump-pump` | medium | 13 | 1 | Which MasterFormat entry covers sump pumps? |
| `hospital-model-name` | hard | 1 | 15 | I'm setting up a new project for a hospital, what do I call the model  |
| `owner-salvage` | hard | 2 | 4 | Owner wants the old fixtures back after demo, what code is that? |
| `roof-edge-strip` | hard | 10 | 20 | code for that tapered wood strip at the roof edge |
| `sound-batts` | hard | 6 | 2 | What do I use for sound-deadening batts above the ceilings? |
| `speed-hump` | hard | 2 | 1 | Classification for a speed hump in the parking lot |
| `existing-unchanged-flag` | hard | 3 | 9 | How do I flag on a note that an existing item stays as it is? |
| `ffe-sched` | hard | 6 | 2 | ffe sched naming? |
| `changing-room-benches` | hard | 4 | 3 | Where do the benches in changing rooms get their code? |
| `historic-preservation` | hard | 6 | 3 | Which UniFormat line is for old-building preservation requirements? |

## Rank changes: hybrid vs baseline

| case | diff | baseline | hybrid | query |
|---|---|---|---|---|
| `schedules` | easy | 1 | 5 | How should schedules be named? |
| `views` | easy | 1 | 3 | What is the naming convention for views? |
| `detail-name` | easy | 1 | 2 | What is the smart and dumb detail item naming convention? |
| `variable-data` | medium | 4 | 6 | What is the abbreviation lookup for Revit categories? |
| `mortar-type-m` | medium | 2 | 1 | What is the classification code for Type M mortar? |
| `project-title-length` | easy | 1 | 2 | What's the maximum length allowed for the abbreviated project title? |
| `sheet-range-elevators` | easy | 1 | 8 | What sheet number range do elevator drawings use? |
| `dfma-reference` | easy | MISS | 2 | Where can I read more about DfMA? |
| `family-casework-4drawer` | easy | 2 | 1 | What's the family name for a four-drawer base cabinet? |
| `abbrev-sprinklers` | easy | 33 | 5 | What abbreviation do we use for sprinklers? |
| `general-notes-division` | medium | 3 | 2 | How are project-wide general notes organized and which spec division d |
| `text-vs-key-notes` | medium | 2 | 5 | What's the practical difference between a key note and a plain text no |
| `family-grid-troffer` | medium | 11 | 4 | Family name for a 2x1 fluorescent troffer in a lay-in grid ceiling? |
| `uniformat-code-analysis` | medium | 2 | 3 | What's the UniFormat number for code analysis and its MasterFormat equ |
| `abbrev-nurse-call` | medium | 12 | 4 | 4-letter abbreviation for nurse call devices? |
| `mf-defibrillator-cabinet` | medium | 2 | 3 | What's the classification code for a defibrillator cabinet? |
| `mf-sump-pump` | medium | 13 | 1 | Which MasterFormat entry covers sump pumps? |
| `pdf-buildusa-focus` | medium | MISS | 5 | What are the key focus areas of the BuildUSA prototype initiative? |
| `aed-box` | hard | 3 | 11 | where does the AED box in the corridor get classified |
| `roof-edge-strip` | hard | 10 | 7 | code for that tapered wood strip at the roof edge |
| `sound-batts` | hard | 6 | 3 | What do I use for sound-deadening batts above the ceilings? |
| `speed-hump` | hard | 2 | 5 | Classification for a speed hump in the parking lot |
| `ffe-sched` | hard | 6 | 3 | ffe sched naming? |
| `changing-room-benches` | hard | 4 | 1 | Where do the benches in changing rooms get their code? |
| `historic-preservation` | hard | 6 | 4 | Which UniFormat line is for old-building preservation requirements? |

## Rank changes: hybrid+rerank vs baseline

| case | diff | baseline | hybrid+rerank | query |
|---|---|---|---|---|
| `schedules` | easy | 1 | 4 | How should schedules be named? |
| `views` | easy | 1 | 3 | What is the naming convention for views? |
| `variable-data` | medium | 4 | 14 | What is the abbreviation lookup for Revit categories? |
| `masterformat` | medium | 1 | 2 | What MasterFormat codes exist for masonry mortaring? |
| `mortar-type-m` | medium | 2 | 1 | What is the classification code for Type M mortar? |
| `sheet-range-elevators` | easy | 1 | 2 | What sheet number range do elevator drawings use? |
| `dfma-reference` | easy | MISS | 1 | Where can I read more about DfMA? |
| `family-casework-4drawer` | easy | 2 | 1 | What's the family name for a four-drawer base cabinet? |
| `abbrev-sprinklers` | easy | 33 | 2 | What abbreviation do we use for sprinklers? |
| `note-code-general` | easy | 1 | 5 | What does GN stand for in a note code? |
| `general-notes-division` | medium | 3 | 1 | How are project-wide general notes organized and which spec division d |
| `detail-smart-1hr-nlb` | medium | 1 | 3 | How do I name a smart detail for a 1 hour non-load-bearing wall? |
| `family-grid-troffer` | medium | 11 | 2 | Family name for a 2x1 fluorescent troffer in a lay-in grid ceiling? |
| `uniformat-code-analysis` | medium | 2 | 1 | What's the UniFormat number for code analysis and its MasterFormat equ |
| `abbrev-nurse-call` | medium | 12 | 4 | 4-letter abbreviation for nurse call devices? |
| `mf-defibrillator-cabinet` | medium | 2 | 1 | What's the classification code for a defibrillator cabinet? |
| `mf-sump-pump` | medium | 13 | 3 | Which MasterFormat entry covers sump pumps? |
| `pdf-buildusa-focus` | medium | MISS | 1 | What are the key focus areas of the BuildUSA prototype initiative? |
| `hospital-model-name` | hard | 1 | 12 | I'm setting up a new project for a hospital, what do I call the model  |
| `owner-salvage` | hard | 2 | 4 | Owner wants the old fixtures back after demo, what code is that? |
| `roof-edge-strip` | hard | 10 | 22 | code for that tapered wood strip at the roof edge |
| `sound-batts` | hard | 6 | 2 | What do I use for sound-deadening batts above the ceilings? |
| `speed-hump` | hard | 2 | 1 | Classification for a speed hump in the parking lot |
| `existing-unchanged-flag` | hard | 3 | 10 | How do I flag on a note that an existing item stays as it is? |
| `ffe-sched` | hard | 6 | 2 | ffe sched naming? |
| `changing-room-benches` | hard | 4 | 2 | Where do the benches in changing rooms get their code? |
| `historic-preservation` | hard | 6 | 3 | Which UniFormat line is for old-building preservation requirements? |
