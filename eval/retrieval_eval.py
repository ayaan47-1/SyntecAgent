"""Retrieval eval runner: does the vector search surface the right context?

The runner is I/O-free — it receives ``embed_fn`` and ``query_fn`` callables so
it can be unit-tested with fakes. ``eval/run.py`` wires the real OpenAI embedder
and ChromaDB collection.

Verdict answers the practical question "is retrieval the bottleneck, and would a
reranker help?":

- RETRIEVAL_OK   : gold context already lands within the production cutoff.
                   Reranking won't help — look at generation/prompting/tools.
- RERANK_MAY_HELP: gold context is retrieved by a wider fetch but ranked below
                   the production cutoff. Over-fetch + rerank could lift it.
- RECALL_PROBLEM : gold context is missing even from a wide fetch. A reranker
                   can only reorder what was fetched, so it can't fix this —
                   improve embeddings/chunking (or lean on the SQL tools).
"""

import json
import time
from typing import Callable, List, NamedTuple, Optional

from eval.retrieval_metrics import rank_of_substring, recall_at_k, mrr, summarize_ranks

RETRIEVAL_OK = "RETRIEVAL_OK"
RERANK_MAY_HELP = "RERANK_MAY_HELP"
RECALL_PROBLEM = "RECALL_PROBLEM"

# Verdict thresholds (fractions of cases).
_PROD_RECALL_OK = 0.90  # production-cutoff recall at/above this => retrieval fine
_RERANK_LIFT = 0.15  # wider fetch recovering this much more => reordering helps


class EvalCase(NamedTuple):
    id: str
    query: str
    expected_contains: str
    difficulty: str = ""
    style: str = ""


def load_cases(path: str) -> List[EvalCase]:
    """Load eval cases from a JSON list of {id, query, expected_contains}."""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return [
        EvalCase(
            id=item["id"],
            query=item["query"],
            expected_contains=item["expected_contains"],
            difficulty=item.get("difficulty", ""),
            style=item.get("style", ""),
        )
        for item in raw
    ]


def verdict(recall_prod: float, recall_fetch: float) -> str:
    """Classify retrieval health from production-k and wide-fetch recall."""
    if recall_prod >= _PROD_RECALL_OK:
        return RETRIEVAL_OK
    if recall_fetch - recall_prod >= _RERANK_LIFT:
        return RERANK_MAY_HELP
    return RECALL_PROBLEM


def run_retrieval_eval(
    cases: List[EvalCase],
    embed_fn: Callable[[str], List[float]],
    query_fn: Callable[[List[float], int], List[str]],
    production_k: int,
    fetch_n: int,
    search_fn: Optional[Callable[[str, List[float], int], List[str]]] = None,
) -> dict:
    """Run every case, over-fetching ``fetch_n`` docs, and aggregate metrics.

    ``query_fn(embedding, n)`` returns the retrieved document texts (best-first).
    ``search_fn(query, embedding, n)``, if given, replaces ``query_fn`` so a mode
    (rerank / hybrid) can see the query text. Per-case ``latency_ms`` times the
    search step only (the shared embedding call is excluded).
    """
    per_case = []
    ranks: List[Optional[int]] = []
    for case in cases:
        embedding = embed_fn(case.query)
        started = time.perf_counter()
        if search_fn is not None:
            docs = search_fn(case.query, embedding, fetch_n)
        else:
            docs = query_fn(embedding, fetch_n)
        latency_ms = (time.perf_counter() - started) * 1000.0
        rank = rank_of_substring(docs, case.expected_contains)
        ranks.append(rank)
        per_case.append(
            {
                "id": case.id,
                "query": case.query,
                "expected_contains": case.expected_contains,
                "rank": rank,
                "difficulty": case.difficulty,
                "style": case.style,
                "latency_ms": latency_ms,
            }
        )

    recall_prod = recall_at_k(ranks, production_k)
    recall_fetch = recall_at_k(ranks, fetch_n)
    by_difficulty = {}
    for diff in dict.fromkeys(c.difficulty for c in cases if c.difficulty):
        by_difficulty[diff] = summarize_ranks(
            [r for r, c in zip(ranks, cases) if c.difficulty == diff]
        )
    return {
        "cases": per_case,
        "overall": summarize_ranks(ranks),
        "by_difficulty": by_difficulty,
        "recall_at_production_k": recall_prod,
        "recall_at_fetch_n": recall_fetch,
        "mrr": mrr(ranks),
        "production_k": production_k,
        "fetch_n": fetch_n,
        "verdict": verdict(recall_prod, recall_fetch),
    }
