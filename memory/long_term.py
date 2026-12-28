"""可持久化的演示知识库：中英文字符片段检索，不依赖在线 Embedding。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


class LongTermMemory:
    """用字符二元组重合率检索小型知识库；后续可替换为语义向量检索。"""

    def __init__(self, index_path: str = "./vector_store/knowledge", embedding_dim: int = 1536):
        self.index_path = Path(index_path)
        self._documents: list[dict] = []
        metadata_path = self.index_path.with_suffix(".meta.json")
        if metadata_path.exists():
            self._documents = json.loads(metadata_path.read_text(encoding="utf-8"))

    @staticmethod
    def _terms(text: str) -> set[str]:
        runs = re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text.lower())
        terms = set()
        for run in runs:
            if re.fullmatch(r"[a-z0-9]+", run) or len(run) == 1:
                terms.add(run)
            else:
                terms.update(run[i:i + 2] for i in range(len(run) - 1))
        return terms

    def add_document(self, content: str, source: str = "", metadata: dict | None = None) -> str:
        doc_id = hashlib.sha256((source + "\n" + content).encode()).hexdigest()[:12]
        if not any(doc["id"] == doc_id for doc in self._documents):
            self._documents.append({"id": doc_id, "content": content, "source": source, "metadata": metadata or {}})
        return doc_id

    def add_documents_batch(self, documents: list[dict]) -> list[str]:
        return [self.add_document(doc["content"], doc.get("source", ""), doc.get("metadata")) for doc in documents]

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        if top_k <= 0:
            return []
        query_terms = self._terms(query)
        results = []
        for doc in self._documents:
            overlap = query_terms & self._terms(doc["content"])
            if overlap:
                results.append({**doc, "score": len(overlap) / max(len(query_terms), 1)})
        return sorted(results, key=lambda doc: doc["score"], reverse=True)[:top_k]

    def save(self):
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.with_suffix(".meta.json").write_text(
            json.dumps(self._documents, ensure_ascii=False, indent=2), encoding="utf-8",
        )

    def load_knowledge_base(self, kb_dir: str) -> int:
        count = 0
        for file_path in Path(kb_dir).rglob("*.txt"):
            for chunk in self._chunk_text(file_path.read_text(encoding="utf-8")):
                self.add_document(chunk, file_path.name)
                count += 1
        return count

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 512, overlap: int = 128) -> list[str]:
        if chunk_size <= 0 or not 0 <= overlap < chunk_size:
            raise ValueError("分块大小必须为正数，且重叠长度应小于分块大小")
        return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size - overlap)]
