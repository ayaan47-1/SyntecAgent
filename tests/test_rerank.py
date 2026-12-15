"""Unit tests for agent/rerank.py — fusion, BM25, reranking, mode dispatch.

No model downloads: cross-encoder scoring is replaced with a stub scorer.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.rerank import (
    MODES,
    Bm25Index,
    CrossEncoderScorer,
    rerank_candidates,
    resolve_mode,
    retrieve,
    rrf_fuse,
    tokenize,
)


def _cands(*pairs):
    return [{"id": i, "text": t} for i, t in pairs]


# ---------- tokenize ----------

def test_tokenize_lowercases_and_splits_on_punctuation():
    assert tokenize("Sump-Pump: 22 13 29.A1") == ["sump", "pump", "22", "13", "29", "a1"]


def test_tokenize_empty():
    assert tokenize("") == []


# ---------- rrf_fuse ----------

def test_rrf_item_in_both_lists_beats_item_in_one():
    fused = rrf_fuse([["a", "b", "c"], ["c", "d"]], k=60)
    assert fused[0] == "c"  # rank 3 + rank 1 beats a (rank 1 only)... see score math
    assert set(fused) == {"a", "b", "c", "d"}


def test_rrf_score_math():
    # a: 1/(60+1) ; b: 1/(60+2)+1/(60+1) -> b wins
    fused = rrf_fuse([["a", "b"], ["b"]], k=60)
    assert fused == ["b", "a"]


def test_rrf_deterministic_tie_break_by_first_seen():
    fused = rrf_fuse([["a"], ["b"]], k=60)
    assert fused == ["a", "b"]


def test_rrf_empty_inputs():
    assert rrf_fuse([]) == []
    assert rrf_fuse([[], []]) == []


# ---------- Bm25Index ----------

@pytest.fixture
def index():
    return Bm25Index(
        ids=["d1", "d2", "d3"],
        texts=[
            "SPR sprinklers abbreviation lookup",
            "Plumbing sump pump MasterFormat 22 13 29",
            "Totally unrelated lighting troffer family",
        ],
    )


def test_bm25_finds_keyword_row(index):
    hits = index.search("sump pump", 3)
    assert hits[0] == "d2"


def test_bm25_limits_to_n(index):
    assert len(index.search("sprinklers", 1)) == 1


def test_bm25_no_match_returns_no_hits_with_zero_score(index):
    assert index.search("zzzzqqq", 3) == []


def test_bm25_empty_query(index):
    assert index.search("", 3) == []


def test_bm25_empty_corpus():
    assert Bm25Index([], []).search("anything", 3) == []


def test_bm25_length_mismatch_raises():
    with pytest.raises(ValueError):
        Bm25Index(["a"], [])


# ---------- rerank_candidates ----------

def test_rerank_orders_by_scorer_descending():
    cands = _cands(("a", "x"), ("b", "yy"), ("c", "zzz"))
    out = rerank_candidates("q", cands, scorer=lambda q, texts: [len(t) for t in texts])
    assert [c["id"] for c in out] == ["c", "b", "a"]


def test_rerank_stable_on_ties():
    cands = _cands(("a", "x"), ("b", "y"), ("c", "z"))
    out = rerank_candidates("q", cands, scorer=lambda q, texts: [0.0] * len(texts))
    assert [c["id"] for c in out] == ["a", "b", "c"]


def test_rerank_does_not_mutate_input():
    cands = _cands(("a", "x"), ("b", "yy"))
    snapshot = list(cands)
    rerank_candidates("q", cands, scorer=lambda q, t: [len(x) for x in t])
    assert cands == snapshot


def test_rerank_empty():
    assert rerank_candidates("q", [], scorer=lambda q, t: []) == []


def test_rerank_scorer_length_mismatch_raises():
    with pytest.raises(ValueError):
        rerank_candidates("q", _cands(("a", "x")), scorer=lambda q, t: [1, 2])


# ---------- resolve_mode ----------

def test_modes_constant():
    assert MODES == ("baseline", "rerank", "hybrid", "hybrid+rerank")


@pytest.mark.parametrize("m", MODES)
def test_resolve_mode_valid(m):
    assert resolve_mode(m) == m


def test_resolve_mode_normalizes_case_and_space():
    assert resolve_mode("  Hybrid+Rerank ") == "hybrid+rerank"


def test_resolve_mode_invalid_falls_back_to_baseline():
    assert resolve_mode("bogus") == "baseline"
    assert resolve_mode(None) == "baseline"


# ---------- retrieve (mode dispatch) ----------

def _dense():
    return _cands(("d1", "alpha"), ("d2", "beta sump"), ("d3", "gamma"))


def _bm25():
    return Bm25Index(
        ids=["d1", "d2", "d3", "d4"],
        texts=["alpha", "beta sump", "gamma", "sump pump entry"],
    )


def test_retrieve_baseline_is_dense_order_truncated():
    out = retrieve("baseline", "sump pump", _dense(), top_k=2)
    assert [c["id"] for c in out] == ["d1", "d2"]


def test_retrieve_rerank_uses_scorer():
    out = retrieve(
        "rerank", "q", _dense(), top_k=3,
        scorer=lambda q, texts: [1.0 if "sump" in t else 0.0 for t in texts],
    )
    assert out[0]["id"] == "d2"


def test_retrieve_rerank_without_scorer_falls_back_to_dense_order():
    out = retrieve("rerank", "q", _dense(), top_k=3, scorer=None)
    assert [c["id"] for c in out] == ["d1", "d2", "d3"]


def test_retrieve_rerank_scorer_exception_falls_back():
    def boom(q, t):
        raise RuntimeError("model gone")

    out = retrieve("rerank", "q", _dense(), top_k=3, scorer=boom)
    assert [c["id"] for c in out] == ["d1", "d2", "d3"]


def test_retrieve_hybrid_pulls_in_bm25_only_hit():
    corpus = {"d1": "alpha", "d2": "beta sump", "d3": "gamma", "d4": "sump pump entry"}
    out = retrieve(
        "hybrid", "sump pump", _dense(), top_k=4,
        bm25=_bm25(), corpus=corpus,
    )
    ids = [c["id"] for c in out]
    assert "d4" in ids  # absent from dense candidates, found by keyword
    assert ids.index("d4") < ids.index("d3")
    assert all("text" in c for c in out)


def test_retrieve_hybrid_without_bm25_falls_back_to_dense():
    out = retrieve("hybrid", "q", _dense(), top_k=3, bm25=None, corpus=None)
    assert [c["id"] for c in out] == ["d1", "d2", "d3"]


def test_retrieve_hybrid_rerank_combines():
    corpus = {"d1": "alpha", "d2": "beta sump", "d3": "gamma", "d4": "sump pump entry"}
    out = retrieve(
        "hybrid+rerank", "sump pump", _dense(), top_k=4,
        bm25=_bm25(), corpus=corpus,
        scorer=lambda q, texts: [10.0 if t == "gamma" else 0.0 for t in texts],
    )
    assert out[0]["id"] == "d3"


def test_retrieve_top_k_limits():
    out = retrieve("baseline", "q", _dense(), top_k=1)
    assert len(out) == 1


def test_retrieve_unknown_mode_is_baseline():
    out = retrieve("nonsense", "q", _dense(), top_k=3)
    assert [c["id"] for c in out] == ["d1", "d2", "d3"]


# ---------- CrossEncoderScorer ----------

def test_scorer_falls_back_to_second_model_when_first_fails():
    loaded = []

    def loader(name):
        loaded.append(name)
        if name == "primary":
            raise OSError("download blocked")

        class M:
            def predict(self, pairs):
                return [float(len(b)) for _, b in pairs]

        return M()

    s = CrossEncoderScorer(model_names=("primary", "backup"), loader=loader)
    assert s("q", ["a", "bbb"]) == [1.0, 3.0]
    assert loaded == ["primary", "backup"]
    assert s.model_name == "backup"


def test_scorer_raises_when_all_models_fail():
    def loader(name):
        raise OSError("blocked")

    s = CrossEncoderScorer(model_names=("a", "b"), loader=loader)
    with pytest.raises(RuntimeError):
        s("q", ["x"])


def test_scorer_loads_lazily_once():
    calls = []

    def loader(name):
        calls.append(name)

        class M:
            def predict(self, pairs):
                return [0.0] * len(pairs)

        return M()

    s = CrossEncoderScorer(model_names=("m",), loader=loader)
    assert calls == []
    s("q", ["x"])
    s("q", ["y"])
    assert calls == ["m"]


def test_scorer_empty_texts():
    s = CrossEncoderScorer(model_names=("m",), loader=lambda n: None)
    assert s("q", []) == []
