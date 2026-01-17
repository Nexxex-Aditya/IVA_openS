from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

from iva.ddu.parser import DocumentParser
from iva.ddu.structure import DocumentStructure
from iva.ddu.doc_types import DocumentType, get_type_actions
from iva.memory.semantic import SemanticMemory

logger = logging.getLogger(__name__)

@dataclass
class RetrievalResult:
    chunk: dict[str, Any]
    score: float
    document_id: str
    section_path: str = ""
    chunk_type: str = ""
    
@dataclass
class DocumentContext:
    summary: str
    relevant_chunks: list[str]
    document_type: DocumentType
    suggested_actions: list[str]
    metadata: dict[str, Any]
    
    def to_prompt(self) -> str:
        parts = [f"Document Type: {self.document_type.value}"]
        
        if self.summary:
            parts.append(f"\nSummary:\n{self.summary}")
        
        if self.relevant_chunks:
            parts.append("\nRelevant Content:")
            for i, chunk in enumerate(self.relevant_chunks[:5], 1):
                parts.append(f"\n[{i}] {chunk[:500]}")
        
        return "\n".join(parts)

class DDURetriever:
    
    def __init__(self):
        self.parser = DocumentParser()
        self.semantic_memory = SemanticMemory()
        self._documents: dict[str, DocumentStructure] = {}
    
    async def index_document(
        self,
        doc_id: str,
        content: Optional[str] = None,
        file_path: Optional[str] = None
    ) -> DocumentStructure:
        structure = self.parser.parse(content=content, file_path=file_path)
        
        self._documents[doc_id] = structure
        
        chunks = structure.get_chunks()
        
        for i, chunk in enumerate(chunks):
            chunk_id = f"{doc_id}_chunk_{i}"
            await self.semantic_memory.add_document(
                doc_id=chunk_id,
                content=chunk["text"],
                metadata={
                    "document_id": doc_id,
                    "chunk_index": i,
                    "section": chunk.get("section", ""),
                    "type": chunk.get("type", ""),
                    "importance": chunk.get("importance", "medium")
                },
                table_name="ddu_documents"
            )
        
        logger.info(f"Indexed document {doc_id}: {len(chunks)} chunks")
        return structure
    
    async def retrieve(
        self,
        query: str,
        doc_ids: Optional[list[str]] = None,
        top_k: int = 5,
        include_metadata: bool = True
    ) -> list[RetrievalResult]:
        results = await self.semantic_memory.search(
            query=query,
            top_k=top_k * 2,
            table_name="ddu_documents"
        )
        
        if doc_ids:
            results = [
                r for r in results
                if r.get("metadata", {}).get("document_id") in doc_ids
            ]
        
        retrieval_results = []
        for r in results[:top_k]:
            metadata = {}
            if isinstance(r.get("metadata"), str):
                try:
                    import ast
                    metadata = ast.literal_eval(r["metadata"])
                except Exception:
                    pass
            else:
                metadata = r.get("metadata", {})
            
            retrieval_results.append(RetrievalResult(
                chunk={"text": r["content"]},
                score=r.get("score", 0),
                document_id=metadata.get("document_id", ""),
                section_path=metadata.get("section", ""),
                chunk_type=metadata.get("type", "")
            ))
        
        return retrieval_results
    
    async def build_context(
        self,
        query: str,
        doc_ids: Optional[list[str]] = None,
        max_chunks: int = 5
    ) -> DocumentContext:
        results = await self.retrieve(query, doc_ids=doc_ids, top_k=max_chunks)
        
        doc_type = DocumentType.UNKNOWN
        if results and results[0].document_id in self._documents:
            doc = self._documents[results[0].document_id]
            doc_type_str = doc.metadata.get("detected_type", "unknown")
            try:
                doc_type = DocumentType(doc_type_str)
            except ValueError:
                pass
        
        summary = ""
        if doc_ids and len(doc_ids) == 1 and doc_ids[0] in self._documents:
            doc = self._documents[doc_ids[0]]
            summary = f"Title: {doc.title}\n"
            summary += f"Sections: {len(doc.sections)}, Tables: {len(doc.tables)}\n"
            summary += f"Words: {doc.total_words}, Lines: {doc.total_lines}"
        
        return DocumentContext(
            summary=summary,
            relevant_chunks=[r.chunk["text"] for r in results],
            document_type=doc_type,
            suggested_actions=get_type_actions(doc_type),
            metadata={
                "query": query,
                "chunk_count": len(results),
                "doc_ids": doc_ids or []
            }
        )
    
    def get_document(self, doc_id: str) -> Optional[DocumentStructure]:
        return self._documents.get(doc_id)
    
    def get_document_outline(self, doc_id: str) -> list[dict[str, Any]]:
        doc = self._documents.get(doc_id)
        if doc:
            return doc.get_outline()
        return []
    
    def get_document_tables(self, doc_id: str) -> list[dict[str, Any]]:
        doc = self._documents.get(doc_id)
        if doc:
            return [t.to_dict() for t in doc.tables]
        return []
    
    async def compare_documents(
        self,
        doc_id_1: str,
        doc_id_2: str
    ) -> dict[str, Any]:
        doc1 = self._documents.get(doc_id_1)
        doc2 = self._documents.get(doc_id_2)
        
        if not doc1 or not doc2:
            return {"error": "Document(s) not found"}
        
        comparison = {
            "doc1": {
                "title": doc1.title,
                "sections": len(doc1.sections),
                "tables": len(doc1.tables),
                "words": doc1.total_words
            },
            "doc2": {
                "title": doc2.title,
                "sections": len(doc2.sections),
                "tables": len(doc2.tables),
                "words": doc2.total_words
            },
            "differences": {}
        }
        
        titles1 = set(s.title.lower() for s in doc1.sections)
        titles2 = set(s.title.lower() for s in doc2.sections)
        
        comparison["differences"]["sections_only_in_1"] = list(titles1 - titles2)
        comparison["differences"]["sections_only_in_2"] = list(titles2 - titles1)
        comparison["differences"]["common_sections"] = list(titles1 & titles2)
        
        return comparison
    
    async def find_conflicts(
        self,
        doc_ids: list[str]
    ) -> list[dict[str, Any]]:
        conflicts = []
        
        section_contents: dict[str, list[tuple[str, str]]] = {}
        
        for doc_id in doc_ids:
            doc = self._documents.get(doc_id)
            if not doc:
                continue
            
            for section in doc.sections:
                key = section.title.lower().strip()
                if key not in section_contents:
                    section_contents[key] = []
                section_contents[key].append((doc_id, section.content))
        
        for section_name, contents in section_contents.items():
            if len(contents) > 1:
                unique_contents = set(c[1][:200] for c in contents)
                if len(unique_contents) > 1:
                    conflicts.append({
                        "section": section_name,
                        "documents": [c[0] for c in contents],
                        "note": "Different content in same section"
                    })
        
        return conflicts