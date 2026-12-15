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


class TestDifficultyReporting:
    def _embed(self, text):
        return [0.0]

    def _run(self):
        cases = [
            EvalCase("a", "qa", "AAA", difficulty="easy", style="direct"),
            EvalCase("b", "qb", "BBB", difficulty="easy", style="direct"),
            EvalCase("c", "qc", "CCC", difficulty="hard", style="vague"),
        ]
        docs = {
            "qa": ["AAA"],  # rank 1
            "qb": ["x", "y", "BBB"],  # rank 3
            "qc": ["x"],  # miss
        }
        order = []

        def fake_query(embedding, n):
            order.append(1)
            return docs[["qa", "qb", "qc"][len(order) - 1]]

        return run_retrieval_eval(
            cases, self._embed, fake_query, production_k=10, fetch_n=50
        )

    def test_overall_summary_has_all_k(self):
        report = self._run()
        assert report["overall"]["recall"] == {1: 1 / 3, 3: 2 / 3, 5: 2 / 3, 10: 2 / 3}
        assert report["overall"]["n"] == 3

    def test_by_difficulty_summary(self):
        by = self._run()["by_difficulty"]
        assert by["easy"]["n"] == 2
        assert by["easy"]["recall"][1] == 0.5
        assert by["easy"]["recall"][3] == 1.0
        assert by["hard"]["recall"][10] == 0.0
        assert by["hard"]["mrr"] == 0.0

    def test_cases_carry_difficulty_and_style(self):
        c = self._run()["cases"][2]
        assert c["difficulty"] == "hard" and c["style"] == "vague"

    def test_load_cases_reads_optional_fields(self, tmp_path):
        p = tmp_path / "c.json"
        p.write_text(
            json.dumps(
                [
                    {"id": "x", "query": "q", "expected_contains": "e",
                     "difficulty": "medium", "style": "paraphrase", "note": "n"},
                    {"id": "y", "query": "q", "expected_contains": "e"},
                ]
            )
        )
        a, b = load_cases(str(p))
        assert (a.difficulty, a.style) == ("medium", "paraphrase")
        assert (b.difficulty, b.style) == ("", "")


class TestSearchFnAndLatency:
    def test_search_fn_receives_query_and_overrides_query_fn(self):
        seen = []

        def search(query, embedding, n):
            seen.append((query, n))
            return ["nope", "has NEEDLE here"]

        def forbidden(embedding, n):
            raise AssertionError("query_fn must not be used")

        report = run_retrieval_eval(
            [EvalCase("c1", "my query", "needle")],
            lambda t: [0.0],
            forbidden,
            production_k=10,
            fetch_n=7,
            search_fn=search,
        )
        assert seen == [("my query", 7)]
        assert report["cases"][0]["rank"] == 2

    def test_cases_record_latency_ms(self):
        report = run_retrieval_eval(
            [EvalCase("c1", "q", "x")],
            lambda t: [0.0],
            lambda e, n: ["x"],
            production_k=10,
            fetch_n=10,
        )
        assert report["cases"][0]["latency_ms"] >= 0.0
