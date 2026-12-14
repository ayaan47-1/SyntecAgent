"""Tests for the retrieval eval runner (orchestration + verdict)."""

import json

from eval.retrieval_eval import (
    EvalCase,
    load_cases,
    run_retrieval_eval,
    verdict,
    RETRIEVAL_OK,
    RERANK_MAY_HELP,
    RECALL_PROBLEM,
)


class TestLoadCases:
    def test_loads_cases_from_json(self, tmp_path):
        p = tmp_path / "cases.json"
        p.write_text(
            json.dumps(
                [
                    {
                        "id": "c1",
                        "query": "bim file name",
                        "expected_contains": "02-BIM",
                    },
                ]
            )
        )
        cases = load_cases(str(p))
        assert cases == [
            EvalCase(id="c1", query="bim file name", expected_contains="02-BIM")
        ]


class TestRunRetrievalEval:
    def _fake_embed(self, text):
        return [0.0]  # embedding content is irrelevant to the fake query_fn

    def test_computes_rank_per_case_and_recall(self):
        cases = [
            EvalCase("hit_top", "q1", "MORTAR"),
            EvalCase("hit_low", "q2", "UNIFORMAT"),
            EvalCase("miss", "q3", "NOTHING"),
        ]

        # query_fn ignores the embedding and returns canned docs per call order
        docs_by_query = {
            "q1": ["a mortar row", "b", "c"],  # rank 1
            "q2": ["x", "y", "z", "w", "uniformat!"],  # rank 5
            "q3": ["p", "q", "r"],  # miss
        }
        calls = []

        def fake_query(embedding, n):
            calls.append(n)
            # map by insertion order of cases
            return docs_by_query[["q1", "q2", "q3"][len(calls) - 1]]

        report = run_retrieval_eval(
            cases, self._fake_embed, fake_query, production_k=3, fetch_n=10
        )

        ranks = {c["id"]: c["rank"] for c in report["cases"]}
        assert ranks == {"hit_top": 1, "hit_low": 5, "miss": None}
        assert report["recall_at_production_k"] == 1 / 3  # only rank 1 <= 3
        assert report["recall_at_fetch_n"] == 2 / 3  # ranks 1 and 5 <= 10
        assert calls == [10, 10, 10]  # over-fetches fetch_n each time

    def test_verdict_included_in_report(self):
        cases = [EvalCase("c", "q", "FOUND")]

        def fake_query(embedding, n):
            return ["found here"]

        report = run_retrieval_eval(
            cases, self._fake_embed, fake_query, production_k=3, fetch_n=10
        )
        assert report["verdict"] == RETRIEVAL_OK


class TestVerdict:
    def test_retrieval_ok_when_production_recall_high(self):
        assert verdict(recall_prod=0.95, recall_fetch=0.97) == RETRIEVAL_OK

    def test_rerank_may_help_when_fetch_recovers_misses(self):
        # production cutoff misses a lot that a wider fetch recovers -> reordering helps
        assert verdict(recall_prod=0.60, recall_fetch=0.90) == RERANK_MAY_HELP

    def test_recall_problem_when_fetch_also_low(self):
        # gold docs not retrieved even with a wide fetch -> reranker can't help
        assert verdict(recall_prod=0.30, recall_fetch=0.40) == RECALL_PROBLEM
