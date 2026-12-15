"""Chat-path retrieval: over-fetch from Chroma, reorder per RERANK_MODE.

The BM25 index is built lazily from the same (blog-excluding) Chroma
collection and rebuilt when the collection count changes. Any failure falls
back to the plain embedding top-k, so chat never breaks on retrieval.
"""

import logging
import threading
from typing import Callable, Dict, List, Optional

from agent.rerank import Bm25Index, CrossEncoderScorer, resolve_mode, retrieve

logger = logging.getLogger(__name__)

BLOCK_BLOGS = {"source_type": {"$nin": ["blog"]}}


class ChatRetriever:
    def __init__(self, bm25_factory: Callable = Bm25Index, scorer_factory: Callable = CrossEncoderScorer):
        self._bm25_factory = bm25_factory
        self._scorer_factory = scorer_factory
        self._lock = threading.Lock()
        self._count: Optional[int] = None
        self._bm25 = None
        self._corpus: Optional[Dict[str, str]] = None
        self._scorer = None

    def _index(self, collection):
        """Return (bm25, corpus), building or rebuilding when the count moved."""
        count = collection.count()
        with self._lock:
            if self._bm25 is None or count != self._count:
                got = collection.get(where=BLOCK_BLOGS, include=["documents"])
                corpus = dict(zip(got["ids"], got["documents"]))
                self._bm25 = self._bm25_factory(list(corpus), list(corpus.values()))
                self._corpus = corpus
                self._count = count
            return self._bm25, self._corpus

    def _get_scorer(self):
        with self._lock:
            if self._scorer is None:
                self._scorer = self._scorer_factory()
            return self._scorer

    @staticmethod
    def _baseline(collection, embedding, top_k: int) -> List[str]:
        res = collection.query(
            query_embeddings=[embedding],
            n_results=top_k,
            where=BLOCK_BLOGS,
            include=["documents"],
        )
        return list(res["documents"][0])

    def search(self, collection, query: str, embedding, mode: str = "hybrid",
               top_k: int = 10, fetch_n: int = 50) -> List[str]:
        """Top ``top_k`` document texts for ``query`` ordered per ``mode``."""
        mode = resolve_mode(mode)
        if mode == "baseline":
            return self._baseline(collection, embedding, top_k)
        try:
            bm25, corpus = self._index(collection)
            scorer = self._get_scorer() if "rerank" in mode else None
            res = collection.query(
                query_embeddings=[embedding],
                n_results=fetch_n,
                where=BLOCK_BLOGS,
                include=["documents"],
            )
            dense = [{"id": i, "text": d}
                     for i, d in zip(res["ids"][0], res["documents"][0])]
            ordered = retrieve(mode, query, dense, top_k=top_k, scorer=scorer,
                               bm25=bm25, corpus=corpus, fetch_n=fetch_n)
            return [c["text"] for c in ordered]
        except Exception as exc:  # noqa: BLE001 - never break chat on retrieval
            logger.warning("Retrieval mode %s failed, using baseline: %s", mode, exc)
            return self._baseline(collection, embedding, top_k)
