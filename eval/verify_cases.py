"""Verify each gold case's ``expected_contains`` against the real ChromaDB.

Reads every chunk locally (no embeddings, no API) and records how many chunks
match each case in a ``chunk_matches`` field of the cases file. A case matching
0 chunks is unverifiable; one matching many is too generic.

Usage:
    python3 -m eval.verify_cases [--chroma-path ./chroma_db] [--write]
"""

import argparse
import json
import os

import chromadb

from eval.retrieval_metrics import count_matches


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify gold cases against chunks")
    default_cases = os.path.join(os.path.dirname(__file__), "cases.json")
    parser.add_argument("--cases", default=default_cases)
    parser.add_argument("--chroma-path", default="./chroma_db")
    parser.add_argument("--write", action="store_true", help="store chunk_matches")
    args = parser.parse_args()

    docs = chromadb.PersistentClient(path=args.chroma_path).get_collection(
        "docs"
    ).get(include=["documents"])["documents"]
    with open(args.cases, encoding="utf-8") as f:
        cases = json.load(f)
    bad = 0
    for c in cases:
        c["chunk_matches"] = count_matches(docs, c["expected_contains"])
        flag = "" if 1 <= c["chunk_matches"] <= 5 else "  <-- CHECK"
        bad += bool(flag)
        print(f"{c['id']:<26} {c['chunk_matches']:>3}{flag}")
    print(f"{len(cases)} cases over {len(docs)} chunks; {bad} need attention")
    if args.write:
        with open(args.cases, "w", encoding="utf-8") as f:
            json.dump(cases, f, indent=2, ensure_ascii=False)
            f.write("\n")


if __name__ == "__main__":
    main()
