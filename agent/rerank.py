"""Reranking and hybrid (BM25 + embedding) retrieval helpers.

Pure functions plus two small lazy wrappers (BM25 index, cross-encoder scorer).
Candidates are dicts ``{"id": str, "text": str}`` ordered best-first.

Modes (see ``MODES``):
    baseline       embedding order, truncated
    rerank         cross-encoder re-orders the embedding candidates
    hybrid         BM25 + embedding lists fused with reciprocal rank fusion
    hybrid+rerank  fuse, then cross-encoder re-orders the fused list

Everything fails soft: a missing index/model degrades to the embedding order,
never to an exception in the chat path.
"""

import logging
import re
from typing import Callable, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)

Candidate = Dict[str, str]
Scorer = Callable[[str, List[str]], List[float]]

MODES = ("baseline", "rerank", "hybrid", "hybrid+rerank")
DEFAULT_MODEL_NAMES = (
    "BAAI/bge-reranker-base",
    "cross-encoder/ms-marco-MiniLM-L-6-v2",
)
RRF_K = 60

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> List[str]:
    """Lowercase alphanumeric tokens."""
    return _TOKEN_RE.findall((text or "").lower())


def resolve_mode(value: Optional[str]) -> str:
    """Normalize a mode string; anything unknown means ``baseline``."""
    mode = (value or "").strip().lower()
    return mode if mode in MODES else "baseline"


def rrf_fuse(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> List[str]:
    """Reciprocal rank fusion of several best-first id lists.

    score(id) = sum over lists of 1 / (k + rank). Ties keep first-seen order.
    """
    scores: Dict[str, float] = {}
    first_seen: Dict[str, int] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
            first_seen.setdefault(item, len(first_seen))
    return sorted(scores, key=lambda i: (-scores[i], first_seen[i]))


class Bm25Index:
    """BM25 keyword index over (id, text) chunks."""

    def __init__(self, ids: Sequence[str], texts: Sequence[str]):
        if len(ids) != len(texts):
            raise ValueError("ids and texts must be the same length")
        self._ids = list(ids)
        self._bm25 = None
        if self._ids:
            from rank_bm25 import BM25Okapi

            self._bm25 = BM25Okapi([tokenize(t) or [""] for t in texts])

    def search(self, query: str, n: int) -> List[str]:
        """Ids of the top ``n`` chunks with a positive BM25 score."""
        tokens = tokenize(query)
        if not tokens or self._bm25 is None:
            return []
        scores = self._bm25.get_scores(tokens)
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
        return [self._ids[i] for i in order[:n] if scores[i] > 0]


def rerank_candidates(
    query: str, candidates: Sequence[Candidate], scorer: Scorer
) -> List[Candidate]:
    """Return candidates re-ordered by ``scorer`` (stable, input untouched)."""
    if not candidates:
        return []
    scores = scorer(query, [c["text"] for c in candidates])
    if len(scores) != len(candidates):
        raise ValueError("scorer returned a different number of scores")
    order = sorted(range(len(candidates)), key=lambda i: (-scores[i], i))
    return [candidates[i] for i in order]


class CrossEncoderScorer:
    """Lazy local cross-encoder; tries each model name until one loads."""

    def __init__(
        self,
        model_names: Sequence[str] = DEFAULT_MODEL_NAMES,
        loader: Optional[Callable[[str], object]] = None,
    ):
        self._names = tuple(model_names)
        self._loader = loader or self._default_loader
        self._model = None
        self.model_name: Optional[str] = None

    @staticmethod
    def _default_loader(name: str):
        from sentence_transformers import CrossEncoder

        return CrossEncoder(name)

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        for name in self._names:
            try:
                self._model = self._loader(name)
                self.model_name = name
                return
            except Exception as exc:  # noqa: BLE001 - try next model
                logger.warning("Reranker model %s failed to load: %s", name, exc)
        raise RuntimeError(f"No reranker model could be loaded: {self._names}")

    def __call__(self, query: str, texts: List[str]) -> List[float]:
        if not texts:
            return []
        self._ensure_loaded()
        scores = self._model.predict([(query, t) for t in texts])
        return [float(s) for s in scores]


def retrieve(
    mode: str,
    query: str,
    dense: Sequence[Candidate],
    top_k: int,
    scorer: Optional[Scorer] = None,
    bm25: Optional[Bm25Index] = None,
    corpus: Optional[Dict[str, str]] = None,
    fetch_n: int = 50,
    metas: Optional[Dict[str, dict]] = None,
) -> List[Candidate]:
    """Order ``dense`` (embedding top-N) per ``mode`` and return the top ``top_k``."""
    mode = resolve_mode(mode)
    ordered: List[Candidate] = list(dense)

    if mode in ("hybrid", "hybrid+rerank"):
        ordered = _fuse(query, ordered, bm25, corpus, fetch_n, metas)

    if mode in ("rerank", "hybrid+rerank") and scorer is not None:
        try:
            ordered = rerank_candidates(query, ordered[:fetch_n], scorer)
        except Exception as exc:  # noqa: BLE001 - never break chat on rerank
            logger.warning("Rerank failed, keeping prior order: %s", exc)

    return ordered[:top_k]


def _fuse(
    query: str,
    dense: List[Candidate],
    bm25: Optional[Bm25Index],
    corpus: Optional[Dict[str, str]],
    fetch_n: int,
    metas: Optional[Dict[str, dict]] = None,
) -> List[Candidate]:
    if bm25 is None or corpus is None:
        return dense
    try:
        sparse_ids = bm25.search(query, fetch_n)
    except Exception as exc:  # noqa: BLE001
        logger.warning("BM25 search failed, using embedding order: %s", exc)
        return dense
    texts = {c["id"]: c["text"] for c in dense}
    dense_meta = {c["id"]: c["meta"] for c in dense if "meta" in c}
    metas = metas or {}
    fused_ids = rrf_fuse([[c["id"] for c in dense], sparse_ids])
    out: List[Candidate] = []
    for cid in fused_ids[:fetch_n]:
        text = texts.get(cid, corpus.get(cid))
        if text is not None:
            cand = {"id": cid, "text": text}
            meta = dense_meta.get(cid, metas.get(cid))
            if meta is not None:
                cand["meta"] = meta
            out.append(cand)
    return out
