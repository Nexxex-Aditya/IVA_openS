from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from iva.config import get_config

logger = logging.getLogger(__name__)

_lancedb = None
_sentence_transformers = None

def _get_lancedb():
    global _lancedb
    if _lancedb is None:
        import lancedb
        _lancedb = lancedb
    return _lancedb

def _get_embedder():
    global _sentence_transformers
    if _sentence_transformers is None:
        from sentence_transformers import SentenceTransformer
        config = get_config()
        _sentence_transformers = SentenceTransformer(config.memory.embedding_model)
    return _sentence_transformers

class SemanticMemory:
    
    def __init__(self, db_path: Optional[str] = None):
        config = get_config()
        self.db_path = db_path or config.memory.vector_path
        self.top_k = config.memory.retrieval_top_k
        
        Path(self.db_path).mkdir(parents=True, exist_ok=True)
        
        self._db = None
        self._embedder = None
    
    def _get_db(self):
        if self._db is None:
            lancedb = _get_lancedb()
            self._db = lancedb.connect(self.db_path)
        return self._db
    
    def _get_embedding(self, text: str) -> list[float]:
        if self._embedder is None:
            self._embedder = _get_embedder()
        return self._embedder.encode(text).tolist()
    
    def _ensure_table(self, table_name: str, sample_data: dict[str, Any]):
        db = self._get_db()
        
        if table_name not in db.table_names():
            db.create_table(table_name, [sample_data])
        
        return db.open_table(table_name)
    
    async def add_document(
        self,
        doc_id: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
        table_name: str = "documents"
    ):
        try:
            embedding = self._get_embedding(content)
            
            data = {
                "id": doc_id,
                "content": content[:10000],
                "vector": embedding,
                "metadata": str(metadata or {})
            }
            
            table = self._ensure_table(table_name, data)
            table.add([data])
            
            logger.debug(f"Added document {doc_id} to semantic memory")
        except Exception as e:
            logger.error(f"Failed to add document: {e}")
            raise
    
    async def add_documents(
        self,
        documents: list[dict[str, Any]],
        table_name: str = "documents"
    ):
        if not documents:
            return
        
        try:
            data = []
            for doc in documents:
                embedding = self._get_embedding(doc["content"])
                data.append({
                    "id": doc["id"],
                    "content": doc["content"][:10000],
                    "vector": embedding,
                    "metadata": str(doc.get("metadata", {}))
                })
            
            table = self._ensure_table(table_name, data[0])
            table.add(data)
            
            logger.info(f"Added {len(data)} documents to semantic memory")
        except Exception as e:
            logger.error(f"Failed to add documents: {e}")
            raise
    
    async def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        table_name: str = "documents"
    ) -> list[dict[str, Any]]:
        try:
            db = self._get_db()
            
            if table_name not in db.table_names():
                return []
            
            table = db.open_table(table_name)
            query_embedding = self._get_embedding(query)
            
            results = (
                table.search(query_embedding)
                .limit(top_k or self.top_k)
                .to_list()
            )
            
            return [
                {
                    "id": r["id"],
                    "content": r["content"],
                    "score": 1 - r.get("_distance", 0),
                    "metadata": r.get("metadata", "{}")
                }
                for r in results
            ]
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    async def delete_document(
        self,
        doc_id: str,
        table_name: str = "documents"
    ):
        try:
            db = self._get_db()
            
            if table_name not in db.table_names():
                return
            
            table = db.open_table(table_name)
            table.delete(f'id = "{doc_id}"')
            
            logger.debug(f"Deleted document {doc_id}")
        except Exception as e:
            logger.error(f"Failed to delete document: {e}")
    
    async def get_stats(self) -> dict[str, Any]:
        try:
            db = self._get_db()
            
            stats = {
                "tables": {},
                "total_documents": 0
            }
            
            for table_name in db.table_names():
                table = db.open_table(table_name)
                count = len(table.to_pandas())
                stats["tables"][table_name] = count
                stats["total_documents"] += count
            
            return stats
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {"error": str(e)}