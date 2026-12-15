"""Chat-path retrieval: over-fetch from Chroma, reorder per RERANK_MODE.

The BM25 index is built lazily from the same (blog-excluding) Chroma
collection and rebuilt when the collection count changes. Any failure falls
back to the plain embedding top-k, so chat never breaks on retrieval.
"""

import logging
import threading
from typing import Callable, Dict, List, Optional, Tuple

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
        self._metas: Optional[Dict[str, dict]] = None
        self._scorer = None

    def _index(self, collection):
        """Return (bm25, corpus, metas), building or rebuilding when the count moved."""
        count = collection.count()
        with self._lock:
            if self._bm25 is None or count != self._count:
                got = collection.get(where=BLOCK_BLOGS, include=["documents", "metadatas"])
                corpus = dict(zip(got["ids"], got["documents"]))
                self._bm25 = self._bm25_factory(list(corpus), list(corpus.values()))
                self._corpus = corpus
                self._metas = dict(zip(got["ids"], got.get("metadatas") or []))
                self._count = count
            return self._bm25, self._corpus, self._metas

    def _get_scorer(self):
        with self._lock:
            if self._scorer is None:
                self._scorer = self._scorer_factory()
            return self._scorer

    @staticmethod
    def _baseline(collection, embedding, top_k: int) -> Tuple[List[str], List[dict]]:
        res = collection.query(
            query_embeddings=[embedding],
            n_results=top_k,
            where=BLOCK_BLOGS,
            include=["documents", "metadatas"],
        )
        docs = list(res["documents"][0])
        metas = list((res.get("metadatas") or [[]])[0])
        metas += [{}] * (len(docs) - len(metas))
        return docs, metas

    def search(self, collection, query: str, embedding, mode: str = "hybrid",
               top_k: int = 10, fetch_n: int = 50) -> Tuple[List[str], List[dict]]:
        """Aligned (docs, metas), top ``top_k``, for ``query`` ordered per ``mode``."""
        mode = resolve_mode(mode)
        if mode == "baseline":
            return self._baseline(collection, embedding, top_k)
        try:
            bm25, corpus, metas = self._index(collection)
            scorer = self._get_scorer() if "rerank" in mode else None
            res = collection.query(
                query_embeddings=[embedding],
                n_results=fetch_n,
                where=BLOCK_BLOGS,
                include=["documents", "metadatas"],
            )
            res_metas = (res.get("metadatas") or [[]])[0]
            dense = [{"id": i, "text": d, "meta": (res_metas[n] if n < len(res_metas) else None) or {}}
                     for n, (i, d) in enumerate(zip(res["ids"][0], res["documents"][0]))]
            ordered = retrieve(mode, query, dense, top_k=top_k, scorer=scorer,
                               bm25=bm25, corpus=corpus, fetch_n=fetch_n, metas=metas)
            return ([c["text"] for c in ordered],
                    [c.get("meta") or {} for c in ordered])
        except Exception as exc:  # noqa: BLE001 - never break chat on retrieval
            logger.warning("Retrieval mode %s failed, using baseline: %s", mode, exc)
            return self._baseline(collection, embedding, top_k)
