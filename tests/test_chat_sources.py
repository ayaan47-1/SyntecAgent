"""Tests for cited sources returned by /api/chat (fake collection + fake LLM, no network)."""

import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app2 import app, limiter
from agent.sources import build_context_and_sources

DOCS = ["alpha text", "beta text", "gamma text", "delta text"]
METAS = [
    {"source": "A.xlsx", "source_type": "xlsx", "page": 3, "chunk_index": 10},
    {"source": "A.xlsx", "source_type": "xlsx", "page": 3, "chunk_index": 11},  # same sheet -> dup
    {"source": "B.xlsx", "source_type": "xlsx", "page": 1, "chunk_index": 2},
    {"source": "agent", "source_type": "module", "module_code": "04 05 13.A9",
     "module_name": "Brick"},
]


class TestBuildContextAndSources:
    def test_context_numbering_matches_prompt_format(self):
        ctx, _ = build_context_and_sources(DOCS, METAS)
        assert ctx.startswith("Source 1: alpha text\n\nSource 2: beta text")
        assert "Source 4: delta text" in ctx

    def test_dedupes_keeps_order_and_first_source_number(self):
        _, srcs = build_context_and_sources(DOCS, METAS)
        assert [s["source"] for s in srcs] == ["A.xlsx", "B.xlsx", "agent"]
        assert srcs[0]["source_number"] == 1
        assert srcs[0]["source_numbers"] == [1, 2]
        assert srcs[1]["source_number"] == 3
        assert srcs[0]["page"] == 3 and srcs[0]["source_type"] == "xlsx"

    def test_module_entry_carries_code_and_name(self):
        _, srcs = build_context_and_sources(DOCS, METAS)
        assert srcs[2]["module_code"] == "04 05 13.A9"
        assert srcs[2]["module_name"] == "Brick"

    def test_missing_or_short_metadata_is_safe(self):
        ctx, srcs = build_context_and_sources(["x", "y"], [None])
        assert "Source 2: y" in ctx
        assert srcs == []

    def test_empty(self):
        assert build_context_and_sources([], []) == ("", [])


def _msg(content=None, tool_calls=None):
    m = MagicMock()
    m.content = content
    m.tool_calls = tool_calls
    m.model_dump.return_value = {"role": "assistant", "content": content}
    return m


def _completion(msg):
    r = MagicMock()
    r.choices = [MagicMock(message=msg)]
    return r


@pytest.fixture
def client():
    app.config["TESTING"] = True
    limiter.enabled = False
    with app.test_client() as c:
        yield c
    limiter.enabled = True


@pytest.fixture
def fake_env():
    coll = MagicMock()
    coll.count.return_value = 4
    coll.query.return_value = {
        "documents": [DOCS], "metadatas": [METAS], "distances": [[0.1, 0.2, 0.3, 0.4]],
    }
    llm = MagicMock()
    with patch("app2.collection", coll), \
         patch("app2.get_embedding_cached", return_value=[0.1] * 4), \
         patch("app2.deepseek_client", None), \
         patch("app2.openai_client", llm):
        yield llm


class TestChatEndpointSources:
    def test_plain_answer_returns_real_sources(self, client, fake_env):
        fake_env.chat.completions.create.return_value = _completion(_msg("hello"))
        data = client.post("/api/chat", json={"question": "brick codes?"}).get_json()
        assert data["answer"] == "hello"
        assert [s["source"] for s in data["sources"]] == ["A.xlsx", "B.xlsx", "agent"]
        assert data["sources"][0]["source_number"] == 1

    def test_sources_empty_when_no_context(self, client, fake_env):
        fake_env.chat.completions.create.return_value = _completion(_msg("hi"))
        with patch("app2.collection") as c:
            c.count.return_value = 0
            data = client.post("/api/chat", json={"question": "q"}).get_json()
        assert data["sources"] == []

    def test_tool_path_returns_sources(self, client, fake_env):
        tc = MagicMock()
        tc.id = "t1"
        tc.function.name = "list_category"
        tc.function.arguments = json.dumps({"category_prefix": "04 05 13"})
        fake_env.chat.completions.create.side_effect = [
            _completion(_msg(None, [tc])),        # first call -> tool call
            _completion(_msg("done", None)),      # follow-up after tool
            _completion(_msg("1. a\n2. b\n3. c")),  # follow-up questions
        ]
        data = client.post("/api/chat", json={"question": "list 04 05 13"}).get_json()
        assert data["answer"] == "done"
        assert [s["source"] for s in data["sources"]] == ["A.xlsx", "B.xlsx", "agent"]
