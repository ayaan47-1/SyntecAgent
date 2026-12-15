"""Structural guard for the 50-question gold set (eval/cases.json)."""

import json
import os
from collections import Counter

CASES = os.path.join(os.path.dirname(__file__), "..", "eval", "cases.json")
STYLES = {"direct", "paraphrase", "task-phrased", "vague", "multi-part", "typo/shorthand", "shorthand"}


def _cases():
    with open(CASES, encoding="utf-8") as f:
        return json.load(f)


def test_has_50_cases_with_unique_ids():
    cases = _cases()
    assert len(cases) == 50
    assert len({c["id"] for c in cases}) == 50


def test_difficulty_mix_is_15_20_15():
    mix = Counter(c["difficulty"] for c in _cases())
    assert mix == {"easy": 15, "medium": 20, "hard": 15}


def test_every_case_has_required_fields_and_known_style():
    for c in _cases():
        assert c["query"].strip() and c["expected_contains"].strip(), c["id"]
        assert c["style"] in STYLES, c["id"]


def test_every_expected_string_was_verified_against_chroma():
    # chunk_matches is written by eval/verify_cases.py; 0 would be unverifiable
    for c in _cases():
        assert c["chunk_matches"] >= 1, c["id"]
        assert c["chunk_matches"] <= 5, f"{c['id']} too generic"


# Carried over unchanged from the original 12-case set (baseline kept intact).
LEGACY_ALLOWED = {"masterformat"}


def test_queries_are_not_verbatim_expected_text():
    for c in _cases():
        if c["id"] in LEGACY_ALLOWED:
            continue
        assert c["expected_contains"].lower() not in c["query"].lower(), c["id"]
