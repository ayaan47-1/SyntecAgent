"""CLI: run the retrieval eval against the live ChromaDB collection.

Mirrors the production retrieval path in app2.py:/api/chat — same embedding
model, same collection, same blog-excluding filter — but over-fetches so we can
see where the gold context lands relative to the production cutoff.

Usage:
    python3 -m eval.run                      # uses eval/cases.json
    python3 -m eval.run --cases path.json
    python3 -m eval.run --production-k 10 --fetch-n 50

Requires OPENAI_API_KEY (embeddings) and a populated ./chroma_db.
"""

import argparse
import os
import sys
import time

import chromadb
from dotenv import load_dotenv
from openai import OpenAI

from agent.rerank import MODES, Bm25Index, CrossEncoderScorer, retrieve
from eval.rerank_report import build_markdown
from eval.retrieval_eval import load_cases, run_retrieval_eval

# Kept in sync with app2.py Config.
EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_PRODUCTION_K = 10  # app2.py Config.MAX_CONTEXT_CHUNKS
DEFAULT_FETCH_N = 50
BLOG_EXCLUDING_FILTER = {"source_type": {"$nin": ["blog"]}}
BLOCK_BLOGS = BLOG_EXCLUDING_FILTER

_VERDICT_GUIDANCE = {
    "RETRIEVAL_OK": (
        "Retrieval is NOT the bottleneck. The right context already lands within "
        "the production cutoff, so a reranker won't move the needle — look at "
        "generation/prompting or lean on the SQL tools."
    ),
    "RERANK_MAY_HELP": (
        "Gold context is retrieved but ranked below the production cutoff. "
        "Over-fetching then reranking (or simply raising MAX_CONTEXT_CHUNKS) could help."
    ),
    "RECALL_PROBLEM": (
        "Gold context is missing even from a wide fetch. A reranker only reorders "
        "what was fetched, so it can't fix this — improve embeddings/chunking, "
        "raise fetch size, or rely on the SQL tools."
    ),
}


def _build_deps(chroma_path: str):
    """Wire the real OpenAI embedder and ChromaDB query function."""
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY is required for embeddings.")
    client = OpenAI(api_key=api_key, max_retries=3, timeout=30.0)
    collection = chromadb.PersistentClient(path=chroma_path).get_collection("docs")

    def embed_fn(text):
        return (
            client.embeddings.create(model=EMBEDDING_MODEL, input=text)
            .data[0]
            .embedding
        )

    def query_fn(embedding, n):
        res = collection.query(
            query_embeddings=[embedding],
            n_results=n,
            where=BLOG_EXCLUDING_FILTER,
            include=["documents"],
        )
        return res.get("documents", [[]])[0]

    return embed_fn, query_fn, collection


def _make_search_fn(mode, collection, scorer, bm25, corpus, production_k):
    """search_fn(query, embedding, n) -> docs, ordered per ``mode``."""

    def search(query, embedding, n):
        res = collection.query(
            query_embeddings=[embedding],
            n_results=n,
            where=BLOCK_BLOGS,
            include=["documents"],
        )
        dense = [
            {"id": i, "text": d}
            for i, d in zip(res["ids"][0], res["documents"][0])
        ]
        ordered = retrieve(
            mode, query, dense, top_k=n, scorer=scorer,
            bm25=bm25, corpus=corpus, fetch_n=n,
        )
        return [c["text"] for c in ordered]

    return search


def _print_summary_table(report: dict) -> None:
    ks = sorted(report["overall"]["recall"])
    head = "".join(f"{'R@' + str(k):>7}" for k in ks)
    print(f"  {'group':<10} {'n':>3}{head}{'MRR':>8}")
    rows = [("overall", report["overall"])] + list(report["by_difficulty"].items())
    for name, s in rows:
        cells = "".join(f"{s['recall'][k]:>7.2f}" for k in ks)
        print(f"  {name:<10} {s['n']:>3}{cells}{s['mrr']:>8.3f}")
    print()


def _print_report(report: dict) -> None:
    k = report["production_k"]
    n = report["fetch_n"]
    print(
        f"\nRetrieval eval — {len(report['cases'])} cases "
        f"(production_k={k}, fetch_n={n})\n"
    )
    print(f"  {'case':<22} {'diff':<7} {'rank':>5}  {'top-k':<5} query")
    print(f"  {'-' * 22} {'-' * 7} {'-' * 5}  {'-' * 5} {'-' * 40}")
    for c in report["cases"]:
        rank = c["rank"]
        rank_s = str(rank) if rank is not None else "MISS"
        in_k = "yes" if (rank is not None and rank <= k) else "no"
        print(
            f"  {c['id']:<22} {c.get('difficulty') or '-':<7} {rank_s:>5}  "
            f"{in_k:<5} {c['query'][:60]}"
        )
    print()
    _print_summary_table(report)
    print(f"  recall@{n} (wide fetch) : {report['recall_at_fetch_n']:.2f}")
    print()
    print(f"  VERDICT: {report['verdict']}")
    print(f"  {_VERDICT_GUIDANCE[report['verdict']]}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="RAG retrieval bottleneck eval")
    default_cases = os.path.join(os.path.dirname(__file__), "cases.json")
    parser.add_argument("--cases", default=default_cases)
    parser.add_argument("--chroma-path", default="./chroma_db")
    parser.add_argument("--production-k", type=int, default=DEFAULT_PRODUCTION_K)
    parser.add_argument("--fetch-n", type=int, default=DEFAULT_FETCH_N)
    parser.add_argument(
        "--mode", default="baseline", choices=list(MODES) + ["all"],
        help="retrieval mode; 'all' runs every mode and writes --report",
    )
    parser.add_argument("--report", default=None, help="markdown output (mode=all)")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    embed_fn, query_fn, collection = _build_deps(args.chroma_path)

    # Embed each query once; every mode reuses it (latency excludes this call).
    cache = {}

    def cached_embed(text):
        if text not in cache:
            cache[text] = embed_fn(text)
        return cache[text]

    need_models = args.mode != "baseline"
    scorer = CrossEncoderScorer() if need_models else None
    corpus = bm25 = None
    if need_models:
        got = collection.get(where=BLOCK_BLOGS, include=["documents"])
        corpus = dict(zip(got["ids"], got["documents"]))
        bm25 = Bm25Index(list(corpus), list(corpus.values()))
        for case in cases[:1]:  # warm the model so load time is not in latency
            scorer(case.query, ["warm up"])
        print(f"reranker model: {scorer.model_name}", file=sys.stderr)

    modes = list(MODES) if args.mode == "all" else [args.mode]
    reports = {}
    for mode in modes:
        search_fn = _make_search_fn(
            mode, collection, scorer, bm25, corpus, args.production_k
        )
        reports[mode] = run_retrieval_eval(
            cases, cached_embed, query_fn,
            production_k=args.production_k, fetch_n=args.fetch_n,
            search_fn=search_fn,
        )
        print(f"\n=== mode: {mode} ===")
        _print_report(reports[mode])

    if args.mode == "all" and args.report:
        meta = (
            f"Run {time.strftime('%Y-%m-%d')}, `python3 -m eval.run --mode all`, "
            f"production_k={args.production_k}, fetch_n={args.fetch_n}, "
            f"{len(cases)} cases, reranker model `{scorer.model_name}`, "
            "embeddings `text-embedding-3-small`, copy of ./chroma_db."
        )
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(build_markdown(reports, meta))
        print(f"wrote {args.report}")


if __name__ == "__main__":
    main()
