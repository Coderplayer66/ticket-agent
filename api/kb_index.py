"""
Knowledge base indexing and lightweight RAG retrieval.

This module builds a local chunk index from markdown/text/json files in the demo
KB directory. Retrieval is lexical and deterministic so it works offline, but it
still provides a real chunked RAG flow instead of simple filename matching.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


KB_DIR = Path(__file__).parent.parent / "docs" / "demo_data" / "kb"
DATASET_DIR = Path(__file__).parent.parent / "docs" / "demo_data" / "datasets"
CHUNK_SIZE = 420
CHUNK_OVERLAP = 80


@dataclass
class KBChunk:
    chunk_id: str
    file_name: str
    content: str
    tokens: set[str]


def _read_kb_files() -> Dict[str, str]:
    if not KB_DIR.exists():
        return {}
    contents: Dict[str, str] = {}
    for path in sorted(KB_DIR.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".md", ".txt", ".json"}:
            continue
        contents[path.relative_to(KB_DIR).as_posix()] = path.read_text(encoding="utf-8")
    return contents


def _read_bitext_entries() -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    if not DATASET_DIR.exists():
        return entries
    for path in sorted(DATASET_DIR.glob("*.jsonl")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            raw = line.strip()
            if not raw:
                continue
            item = json.loads(raw)
            item["_source_file"] = path.name
            item["_line"] = lineno
            entries.append(item)
    return entries


_STOPWORDS = {
    "问题", "一个", "我们", "你们", "这个", "那个", "可以", "情况", "未知",
    "the", "and", "for", "with", "this", "that", "from", "have", "unknown", "unknown_issue", "issue",
}


def _tokenize(text: str) -> set[str]:
    normalized = text.lower()
    latin = re.findall(r"[a-z0-9_]{2,}", normalized)
    cjk = re.findall(r"[\u4e00-\u9fff]{2,}", text)
    cjk_bigrams: List[str] = []
    for block in cjk:
        cjk_bigrams.extend(block[i : i + 2] for i in range(max(len(block) - 1, 1)))
    return {tok for tok in (latin + cjk + cjk_bigrams) if tok not in _STOPWORDS}


def _chunk_text(file_name: str, text: str) -> List[KBChunk]:
    cleaned = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not cleaned:
        return []

    chunks: List[KBChunk] = []
    start = 0
    index = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + CHUNK_SIZE)
        window = cleaned[start:end]
        if end < len(cleaned):
            split = max(window.rfind("\n\n"), window.rfind("。"), window.rfind(". "))
            if split > 120:
                window = window[: split + 1]
                end = start + len(window)
        text_chunk = window.strip()
        if text_chunk:
            chunks.append(
                KBChunk(
                    chunk_id=f"{file_name}#chunk-{index}",
                    file_name=file_name,
                    content=text_chunk,
                    tokens=_tokenize(text_chunk),
                )
            )
            index += 1
        if end >= len(cleaned):
            break
        start = max(start + 1, end - CHUNK_OVERLAP)
    return chunks


def build_kb_index() -> Dict[str, Any]:
    files = _read_kb_files()
    bitext_entries = _read_bitext_entries()
    docs: List[Dict[str, Any]] = []
    serialized_chunks: List[Dict[str, Any]] = []

    for file_name, content in files.items():
        chunks = _chunk_text(file_name, content)
        docs.append(
            {
                "id": file_name,
                "name": file_name,
                "type": file_name.rsplit(".", 1)[-1].lower(),
                "size_bytes": len(content.encode("utf-8")),
                "chunks": len(chunks),
                "status": "ready",
            }
        )
        serialized_chunks.extend(
            {
                "chunk_id": chunk.chunk_id,
                "file_name": chunk.file_name,
                "content": chunk.content,
                "tokens": sorted(chunk.tokens),
            }
            for chunk in chunks
        )

    if bitext_entries:
        source_name = "bitext_ecommerce_after_sales.jsonl"
        docs.append(
            {
                "id": source_name,
                "name": source_name,
                "type": "jsonl",
                "size_bytes": sum(len(json.dumps(item, ensure_ascii=False).encode("utf-8")) for item in bitext_entries),
                "chunks": len(bitext_entries),
                "status": "ready",
            }
        )
        for index, item in enumerate(bitext_entries):
            question = str(item.get("question", "")).strip()
            answer = str(item.get("answer", "")).strip()
            tags = ", ".join(item.get("tags", []) or [])
            content = f"Intent: {item.get('intent', 'unknown')}\nQuestion: {question}\nAnswer: {answer}\nTags: {tags}"
            serialized_chunks.append(
                {
                    "chunk_id": f"{source_name}#entry-{index}",
                    "file_name": source_name,
                    "content": content,
                    "tokens": sorted(_tokenize(f"{question} {answer} {tags} {item.get('intent', '')}")),
                }
            )

    return {
        "docs": docs,
        "chunks": serialized_chunks,
        "stats": {
            "total_documents": len(docs),
            "total_chunks": len(serialized_chunks),
            "last_updated": "local",
        },
    }


def load_kb_files() -> Dict[str, str]:
    return _read_kb_files()


def retrieve_chunks(query: str, limit: int = 4) -> List[Dict[str, Any]]:
    index = build_kb_index()
    query_tokens = _tokenize(query)
    if not query_tokens:
        return []

    ranked: List[Dict[str, Any]] = []
    for chunk in index["chunks"]:
        tokens = set(chunk.get("tokens", []))
        overlap = query_tokens & tokens
        if not overlap:
            continue
        score = round(len(overlap) / max(len(query_tokens), 1), 3)
        ranked.append(
            {
                "chunk_id": chunk["chunk_id"],
                "file_name": chunk["file_name"],
                "content": chunk["content"],
                "score": score,
                "matched_terms": sorted(overlap)[:8],
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["file_name"], item["chunk_id"]))
    return ranked[:limit]


def retrieve_file_summaries(query: str, limit: int = 4) -> List[str]:
    results = retrieve_chunks(query, limit=limit)
    seen = set()
    summaries: List[str] = []
    for item in results:
        label = f"kb_ref: {item['file_name']} (score={item['score']})"
        if label not in seen:
            seen.add(label)
            summaries.append(label)
    return summaries
