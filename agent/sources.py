"""Build the LLM context string and the cited-sources list from retrieved chunks."""

_META_KEYS = ("source", "source_type", "page", "chunk_index", "module_code", "module_name")


def build_context_and_sources(docs, metas):
    """Return (context, sources) for the retrieved chunks, in retrieval order.

    context uses 'Source N: <doc>' (N is 1-based) exactly as put in the prompt.
    sources is deduped by (source, page, module_code); each entry keeps the
    first matching N as ``source_number`` and all of them in ``source_numbers``.
    Missing/short metadata is tolerated.
    """
    context = "\n\n".join(f"Source {i + 1}: {d}" for i, d in enumerate(docs))
    sources, seen = [], {}
    for i, _ in enumerate(docs):
        meta = metas[i] if i < len(metas) else None
        if not meta or not meta.get("source"):
            continue
        key = (meta.get("source"), meta.get("page"), meta.get("module_code"))
        if key in seen:
            seen[key]["source_numbers"].append(i + 1)
            continue
        entry = {k: meta[k] for k in _META_KEYS if meta.get(k) is not None}
        entry["source_number"] = i + 1
        entry["source_numbers"] = [i + 1]
        seen[key] = entry
        sources.append(entry)
    return context, sources
