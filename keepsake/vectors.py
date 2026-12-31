"""Local vector similarity for search — TF-IDF cosine, stdlib only.

This is NOT AI embeddings and involves no model or network: each
record's searchable text becomes a sparse TF-IDF vector, the query
becomes one too, and cosine similarity finds records that share
vocabulary with the query even when no exact term matches. It is
blended into the existing FTS5/fuzzy/date/category ranking.
Sealed bodies are never indexed (search_text only).
"""

from __future__ import annotations

import math
import re
from collections import Counter

_TOKEN_RE = re.compile(r"[a-z0-9']+")


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or "").lower()) if len(t) > 1]


class TfidfIndex:
    def __init__(self, records: list[dict]):
        self.keys: list[str] = []
        self.vectors: list[dict[str, float]] = []
        doc_freq: Counter = Counter()
        docs: list[Counter] = []
        for record in records:
            counts = Counter(tokenize(record.get("search_text") or ""))
            docs.append(counts)
            self.keys.append(record.get("dedupe_key") or "")
            for term in counts:
                doc_freq[term] += 1
        total = max(len(records), 1)
        self.idf = {
            term: math.log((total + 1) / (freq + 1)) + 1.0
            for term, freq in doc_freq.items()
        }
        for counts in docs:
            self.vectors.append(self._vectorize(counts))

    def _vectorize(self, counts: Counter) -> dict[str, float]:
        if not counts:
            return {}
        vec = {
            term: (1.0 + math.log(count)) * self.idf.get(term, 1.0)
            for term, count in counts.items()
        }
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {term: v / norm for term, v in vec.items()}

    def query(self, terms: list[str]) -> dict[str, tuple[float, list[str]]]:
        """{dedupe_key: (cosine, shared_terms)} for cosine > 0."""
        if not terms or not self.vectors:
            return {}
        qvec = self._vectorize(Counter(
            t for t in (term.lower() for term in terms) if t in self.idf))
        if not qvec:
            return {}
        out: dict[str, tuple[float, list[str]]] = {}
        for key, vec in zip(self.keys, self.vectors):
            if not vec:
                continue
            # Iterate the smaller side; query vectors are tiny.
            shared = [t for t in qvec if t in vec]
            if not shared:
                continue
            cosine = sum(qvec[t] * vec[t] for t in shared)
            if cosine > 0:
                out[key] = (cosine, shared)
        return out
