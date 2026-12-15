"""Pure helpers that turn per-mode eval reports into eval/results-rerank.md."""

from typing import Dict, List, Optional

KS = (1, 3, 5, 10)


def mean_latency_ms(report: dict) -> float:
    vals = [c["latency_ms"] for c in report["cases"] if "latency_ms" in c]
    return sum(vals) / len(vals) if vals else 0.0


def rank_changes(base: dict, other: dict) -> List[dict]:
    """Cases whose rank differs between two reports (baseline vs mode)."""
    base_by_id = {c["id"]: c for c in base["cases"]}
    out = []
    for c in other["cases"]:
        b = base_by_id.get(c["id"])
        if b is not None and b["rank"] != c["rank"]:
            out.append(
                {
                    "id": c["id"],
                    "query": c["query"],
                    "difficulty": c.get("difficulty", ""),
                    "from": b["rank"],
                    "to": c["rank"],
                }
            )
    return out


def _fmt(rank: Optional[int]) -> str:
    return "MISS" if rank is None else str(rank)


def _row(label: str, s: dict) -> str:
    cells = " | ".join(f"{s['recall'][k]:.2f}" for k in KS)
    return f"| {label} | {s['n']} | {cells} | {s['mrr']:.3f} |"


def build_markdown(reports: Dict[str, dict], meta: str = "") -> str:
    modes = list(reports)
    head = "| group | n | " + " | ".join(f"R@{k}" for k in KS) + " | MRR |"
    sep = "|---|---|" + "---|" * (len(KS) + 1)
    lines = ["# Reranker / hybrid retrieval eval", "", meta, ""]
    lines += ["## Overall by mode", "", "| mode | n | " + " | ".join(f"R@{k}" for k in KS) + " | MRR |", sep]
    for m in modes:
        lines.append(_row(m, reports[m]["overall"]))
    diffs = list(reports[modes[0]]["by_difficulty"])
    lines += ["", "## Per difficulty", ""]
    for d in diffs:
        lines += [f"### {d}", "", head, sep]
        for m in modes:
            lines.append(_row(m, reports[m]["by_difficulty"][d]))
        lines.append("")
    lines += ["## Latency per query (retrieval step, excl. shared embedding call)", ""]
    lines += ["| mode | mean ms |", "|---|---|"]
    for m in modes:
        lines.append(f"| {m} | {mean_latency_ms(reports[m]):.1f} |")
    base = reports[modes[0]]
    for m in modes[1:]:
        changes = rank_changes(base, reports[m])
        lines += ["", f"## Rank changes: {m} vs {modes[0]}", ""]
        if not changes:
            lines.append("No case moved.")
            continue
        lines += ["| case | diff | baseline | " + m + " | query |", "|---|---|---|---|---|"]
        for c in changes:
            lines.append(
                f"| `{c['id']}` | {c['difficulty']} | {_fmt(c['from'])} | {_fmt(c['to'])} | {c['query'][:70]} |"
            )
    return "\n".join(lines) + "\n"
