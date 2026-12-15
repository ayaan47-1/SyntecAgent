"""Tests for the multi-mode rerank report builder."""

from eval.rerank_report import rank_changes, build_markdown, mean_latency_ms


def _report(ranks, lat=10.0):
    return {
        "cases": [
            {"id": i, "query": f"q {i}", "rank": r, "difficulty": d, "latency_ms": lat}
            for i, (r, d) in ranks.items()
        ],
        "overall": {"n": 2, "recall": {1: 0.5, 3: 0.5, 5: 1.0, 10: 1.0}, "mrr": 0.6},
        "by_difficulty": {
            "easy": {"n": 1, "recall": {1: 1.0, 3: 1.0, 5: 1.0, 10: 1.0}, "mrr": 1.0}
        },
    }


def test_rank_changes_lists_only_moved_cases():
    base = _report({"a": (1, "easy"), "b": (12, "hard"), "c": (None, "hard")})
    other = _report({"a": (1, "easy"), "b": (2, "hard"), "c": (None, "hard")})
    changes = rank_changes(base, other)
    assert [(c["id"], c["from"], c["to"]) for c in changes] == [("b", 12, 2)]


def test_rank_changes_handles_miss_transitions():
    base = _report({"a": (None, "easy"), "b": (3, "easy")})
    other = _report({"a": (4, "easy"), "b": (None, "easy")})
    got = {c["id"]: (c["from"], c["to"]) for c in rank_changes(base, other)}
    assert got == {"a": (None, 4), "b": (3, None)}


def test_mean_latency():
    assert mean_latency_ms(_report({"a": (1, "x"), "b": (1, "x")}, lat=4.0)) == 4.0


def test_build_markdown_has_all_modes_and_sections():
    reports = {
        "baseline": _report({"a": (5, "easy")}),
        "rerank": _report({"a": (1, "easy")}),
    }
    md = build_markdown(reports, meta="meta line")
    assert "baseline" in md and "rerank" in md
    assert "R@1" in md and "MRR" in md
    assert "Latency" in md
    assert "`a`" in md  # per-question change for the moved case
