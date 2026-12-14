"""Pure metric primitives for retrieval evaluation.

A "rank" is the 1-indexed position of the gold item among retrieved results,
or ``None`` if it was not retrieved.
"""

from typing import List, Optional


def rank_of_substring(documents: List[str], needle: str) -> Optional[int]:
    """Return the 1-indexed rank of the first document containing ``needle``.

    Matching is case-insensitive. Returns ``None`` if ``needle`` is empty or
    no document contains it.
    """
    if not needle:
        return None
    target = needle.lower()
    for i, doc in enumerate(documents):
        if doc and target in doc.lower():
            return i + 1
    return None


def recall_at_k(ranks: List[Optional[int]], k: int) -> float:
    """Fraction of cases whose gold item was retrieved at rank <= k."""
    if not ranks:
        return 0.0
    hits = sum(1 for r in ranks if r is not None and r <= k)
    return hits / len(ranks)


def mrr(ranks: List[Optional[int]]) -> float:
    """Mean reciprocal rank; misses (``None``) contribute 0."""
    if not ranks:
        return 0.0
    return sum((1.0 / r) if r is not None else 0.0 for r in ranks) / len(ranks)
