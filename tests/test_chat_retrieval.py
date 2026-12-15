"""Chat-path retrieval wiring: over-fetch, hybrid fusion, lazy BM25, fallback."""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.chat_retrieval import ChatRetriever

BLOCK = {"source_type": {"$nin": ["blog"]}}


class StubBm25:
    """Stands in for rank_bm25; always ranks 'k9' first."""

    built = 0

    def __init__(self, ids, texts):
        type(self).built += 1
        self.ids = list(ids)

    def search(self, query, n):
        return ["k9"] + [i for i in self.ids if i != "k9"][: n - 1]


@pytest.fixture(autouse=True)
def _reset_stub():
    StubBm25.built = 0


def make_collection(n=30, count=None):
    ids = [f"k{i}" for i in range(n)]
    col = MagicMock()
    col.count.return_value = n if count is None else count
    col.query.side_effect = lambda **kw: {
        "ids": [ids[: kw["n_results"]]],
        "documents": [[f"doc-{i}" for i in ids[: kw["n_results"]]]],
        "metadatas": [[{"source": f"src-{i}"} for i in ids[: kw["n_results"]]]],
    }
    col.get.return_value = {"ids": ids, "documents": [f"doc-{i}" for i in ids],
                            "metadatas": [{"source": f"src-{i}"} for i in ids]}
    return col


def test_hybrid_overfetches_filters_blogs_and_keeps_top_10():
    col = make_collection()
    r = ChatRetriever(bm25_factory=StubBm25)
    docs, metas = r.search(col, "q", [0.1], mode="hybrid", top_k=10, fetch_n=50)
    kw = col.query.call_args.kwargs
    assert kw["n_results"] == 50 and kw["where"] == BLOCK
    assert len(docs) == 10
    assert "doc-k9" in docs  # BM25 pulled a deep dense hit into the top 10
    assert metas == [{"source": d.replace("doc-", "src-")} for d in docs]
    assert col.get.call_args.kwargs["where"] == BLOCK


def test_baseline_mode_fetches_top_k_and_skips_bm25():
    col = make_collection()
    r = ChatRetriever(bm25_factory=StubBm25)
    docs, metas = r.search(col, "q", [0.1], mode="baseline", top_k=10, fetch_n=50)
    assert col.query.call_args.kwargs["n_results"] == 10
    assert docs == [f"doc-k{i}" for i in range(10)]
    assert metas == [{"source": f"src-k{i}"} for i in range(10)]
    assert StubBm25.built == 0


def test_bm25_built_once_then_rebuilt_when_count_changes():
    col = make_collection()
    r = ChatRetriever(bm25_factory=StubBm25)
    r.search(col, "a", [0.1], mode="hybrid", top_k=10)
    r.search(col, "b", [0.1], mode="hybrid", top_k=10)
    assert StubBm25.built == 1
    col.count.return_value = 31
    r.search(col, "c", [0.1], mode="hybrid", top_k=10)
    assert StubBm25.built == 2


def test_bm25_build_failure_falls_back_to_baseline():
    col = make_collection()

    def boom(ids, texts):
        raise RuntimeError("rank_bm25 missing")

    r = ChatRetriever(bm25_factory=boom)
    docs, metas = r.search(col, "q", [0.1], mode="hybrid", top_k=10)
    assert docs == [f"doc-k{i}" for i in range(10)]
    assert metas == [{"source": f"src-k{i}"} for i in range(10)]
    assert col.query.call_args.kwargs["n_results"] == 10


def test_retrieve_failure_falls_back_to_baseline():
    col = make_collection()
    r = ChatRetriever(bm25_factory=StubBm25)
    with patch("agent.chat_retrieval.retrieve", side_effect=RuntimeError("x")):
        docs, metas = r.search(col, "q", [0.1], mode="hybrid", top_k=10)
    assert docs == [f"doc-k{i}" for i in range(10)]
    assert len(metas) == 10


def test_unknown_mode_is_baseline():
    col = make_collection()
    r = ChatRetriever(bm25_factory=StubBm25)
    docs, metas = r.search(col, "q", [0.1], mode="nonsense", top_k=10)
    assert col.query.call_args.kwargs["n_results"] == 10
    assert StubBm25.built == 0


def test_bm25_only_candidate_carries_its_chroma_metadata():
    """k29 is outside the dense top-10 slice of a 10-wide fetch, only BM25 finds it."""
    col = make_collection(n=30)
    col.query.side_effect = lambda **kw: {
        "ids": [[f"k{i}" for i in range(5)]],
        "documents": [[f"doc-k{i}" for i in range(5)]],
        "metadatas": [[{"source": f"src-k{i}"} for i in range(5)]],
    }

    class Bm25Deep(StubBm25):
        def search(self, query, n):
            return ["k29", "k28"]

    r = ChatRetriever(bm25_factory=Bm25Deep)
    docs, metas = r.search(col, "q", [0.1], mode="hybrid", top_k=10)
    assert "doc-k29" in docs
    i = docs.index("doc-k29")
    assert metas[i] == {"source": "src-k29"}
    assert all(m["source"] == d.replace("doc-", "src-") for d, m in zip(docs, metas))


def test_reranked_order_keeps_doc_meta_paired():
    col = make_collection(n=30)
    scorer = lambda q, texts: [float(-len(t)) - (100 if t == "doc-k3" else 0) + (1000 if t == "doc-k7" else 0) for t in texts]
    r = ChatRetriever(bm25_factory=StubBm25, scorer_factory=lambda: scorer)
    docs, metas = r.search(col, "q", [0.1], mode="hybrid+rerank", top_k=10)
    assert docs[0] == "doc-k7"
    assert all(m["source"] == d.replace("doc-", "src-") for d, m in zip(docs, metas))


# ---- app2 /api/chat wiring ----

def test_config_default_rerank_mode_is_hybrid():
    import app2
    assert app2.Config.RERANK_MODE == "hybrid"
    assert app2.Config.RERANK_FETCH_N == 50


def test_chat_endpoint_uses_retriever_context():
    import app2
    app2.app.config["TESTING"] = True
    app2.limiter.enabled = False
    fake_col = MagicMock()
    fake_col.count.return_value = 5
    retriever = MagicMock()
    retriever.search.return_value = (["alpha", "beta"], [{"source": "a.xlsx"}, {"source": "b.xlsx"}])
    msg = MagicMock(content="ok", tool_calls=None)
    client = MagicMock()
    client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=msg)]
    )
    with patch.object(app2, "collection", fake_col), \
         patch.object(app2, "chat_retriever", retriever), \
         patch.object(app2, "get_embedding_cached", return_value=[0.1]), \
         patch.object(app2, "deepseek_client", None), \
         patch.object(app2, "openai_client", client), \
         patch.object(app2, "handle_tool_call", return_value=None):
        resp = app2.app.test_client().post("/api/chat", json={"question": "hello"})
    assert resp.status_code == 200
    kw = retriever.search.call_args.kwargs
    assert kw["mode"] == app2.Config.RERANK_MODE
    assert kw["top_k"] == app2.Config.MAX_CONTEXT_CHUNKS
    sent = client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert "Source 1: alpha" in sent and "Source 2: beta" in sent
    app2.limiter.enabled = True


def _post_chat(retriever_result):
    import app2
    app2.app.config["TESTING"] = True
    app2.limiter.enabled = False
    fake_col = MagicMock()
    fake_col.count.return_value = 5
    retriever = MagicMock()
    retriever.search.return_value = retriever_result
    msg = MagicMock(content="ok", tool_calls=None)
    client = MagicMock()
    client.chat.completions.create.return_value = MagicMock(choices=[MagicMock(message=msg)])
    try:
        with patch.object(app2, "collection", fake_col), \
             patch.object(app2, "chat_retriever", retriever), \
             patch.object(app2, "get_embedding_cached", return_value=[0.1]), \
             patch.object(app2, "deepseek_client", None), \
             patch.object(app2, "openai_client", client), \
             patch.object(app2, "handle_tool_call", return_value=None):
            return app2.app.test_client().post("/api/chat", json={"question": "hello"})
    finally:
        app2.limiter.enabled = True


def test_chat_returns_sources_in_hybrid_mode():
    resp = _post_chat((["alpha", "beta"], [{"source": "a.xlsx", "page": 1}, {"source": "b.xlsx"}]))
    srcs = resp.get_json()["sources"]
    assert [s["source"] for s in srcs] == ["a.xlsx", "b.xlsx"]


def test_chat_returns_sources_in_baseline_fallback_end_to_end():
    """Real ChatRetriever, hybrid index build fails -> baseline; sources still non-empty."""
    import app2
    col = make_collection()

    def boom(ids, texts):
        raise RuntimeError("no bm25")

    real = ChatRetriever(bm25_factory=boom)
    msg = MagicMock(content="ok", tool_calls=None)
    client = MagicMock()
    client.chat.completions.create.return_value = MagicMock(choices=[MagicMock(message=msg)])
    app2.app.config["TESTING"] = True
    app2.limiter.enabled = False
    try:
        with patch.object(app2, "collection", col), \
             patch.object(app2, "chat_retriever", real), \
             patch.object(app2.Config, "RERANK_MODE", "hybrid"), \
             patch.object(app2, "get_embedding_cached", return_value=[0.1]), \
             patch.object(app2, "deepseek_client", None), \
             patch.object(app2, "openai_client", client), \
             patch.object(app2, "handle_tool_call", return_value=None):
            resp = app2.app.test_client().post("/api/chat", json={"question": "hello"})
    finally:
        app2.limiter.enabled = True
    srcs = resp.get_json()["sources"]
    assert len(srcs) == 10 and srcs[0]["source"] == "src-k0"
