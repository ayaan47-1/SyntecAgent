"""Tests for retrieval eval metric primitives."""

from eval.retrieval_metrics import (
    rank_of_substring,
    recall_at_k,
    mrr,
    summarize_ranks,
    count_matches,
)


class TestRankOfSubstring:
    def test_returns_one_indexed_rank_of_first_match(self):
        docs = ["alpha beta", "gamma 04 05 13.A2 delta", "epsilon"]
        assert rank_of_substring(docs, "04 05 13.A2") == 2

    def test_match_is_case_insensitive(self):
        docs = ["Sheet: 02-BIM FIle Name", "other"]
        assert rank_of_substring(docs, "bim file name") == 1

    def test_returns_none_when_absent(self):
        docs = ["alpha", "beta"]
        assert rank_of_substring(docs, "missing") is None

    def test_returns_none_for_empty_needle(self):
        assert rank_of_substring(["alpha"], "") is None

    def test_returns_first_of_multiple_matches(self):
        docs = ["no", "yes match", "yes match"]
        assert rank_of_substring(docs, "yes match") == 2


class TestRecallAtK:
    def test_fraction_of_ranks_within_k(self):
        ranks = [1, 3, None, 11]
        assert recall_at_k(ranks, 10) == 0.5  # ranks 1 and 3 are <= 10

    def test_rank_exactly_k_counts(self):
        assert recall_at_k([10], 10) == 1.0

    def test_none_never_counts(self):
        assert recall_at_k([None, None], 10) == 0.0

    def test_empty_is_zero(self):
        assert recall_at_k([], 10) == 0.0


class TestMRR:
    def test_mean_reciprocal_rank(self):
        # 1/1 + 1/2 + 0 (miss) = 1.5, over 3 cases = 0.5
        assert mrr([1, 2, None]) == 0.5

    def test_empty_is_zero(self):
        assert mrr([]) == 0.0


class TestSummarizeRanks:
    def test_reports_recall_at_each_k_and_mrr(self):
        s = summarize_ranks([1, 3, 5, 10, None], ks=(1, 3, 5, 10))
        assert s["n"] == 5
        assert s["recall"] == {1: 0.2, 3: 0.4, 5: 0.6, 10: 0.8}
        assert s["mrr"] == (1 + 1 / 3 + 1 / 5 + 1 / 10) / 5

    def test_default_ks_are_1_3_5_10(self):
        s = summarize_ranks([2])
        assert sorted(s["recall"]) == [1, 3, 5, 10]

    def test_empty_ranks(self):
        s = summarize_ranks([])
        assert s["n"] == 0
        assert s["mrr"] == 0.0
        assert all(v == 0.0 for v in s["recall"].values())


class TestCountMatches:
    def test_counts_case_insensitive_matches(self):
        assert count_matches(["Foo bar", "FOO", "baz"], "foo") == 2

    def test_empty_needle_matches_nothing(self):
        assert count_matches(["a"], "") == 0

    def test_skips_empty_docs(self):
        assert count_matches([None, "", "x"], "x") == 1
