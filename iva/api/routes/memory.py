from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from iva.memory.episodic import EpisodicMemory
from iva.memory.semantic import SemanticMemory

router = APIRouter()

@router.get("/stats")
async def get_memory_stats() -> dict[str, Any]:
    episodic = EpisodicMemory()
    semantic = SemanticMemory()
    
    skill_stats = await episodic.get_skill_stats()
    semantic_stats = await semantic.get_stats()
    
    return {
        "episodic": {
            "skill_stats": skill_stats
        },
        "semantic": semantic_stats
    }

@router.get("/history")
async def get_task_history(
    session_id: Optional[str] = None,
    limit: int = 20
) -> list[dict[str, Any]]:
    episodic = EpisodicMemory()
    tasks = await episodic.get_recent_tasks(session_id=session_id, limit=limit)
    
    return tasks

class SearchQuery(BaseModel):
    query: str
    limit: int = 10

@router.post("/search")
async def search_memory(request: SearchQuery) -> dict[str, Any]:
    episodic = EpisodicMemory()
    semantic = SemanticMemory()
    
    task_results = await episodic.search_tasks(request.query, limit=request.limit)
    
    semantic_results = await semantic.search(request.query, top_k=request.limit)
    
    return {
        "tasks": task_results,
        "documents": semantic_results
    }

@router.get("/patterns/{pattern_type}")
async def get_patterns(pattern_type: str, limit: int = 10) -> list[dict[str, Any]]:
    episodic = EpisodicMemory()
    patterns = await episodic.get_patterns(pattern_type, limit=limit)
    
    return patterns

class DocumentInput(BaseModel):
    id: str
    content: str
    metadata: Optional[dict[str, Any]] = None

@router.post("/documents")
async def add_document(doc: DocumentInput) -> dict[str, str]:
    semantic = SemanticMemory()
    await semantic.add_document(
        doc_id=doc.id,
        content=doc.content,
        metadata=doc.metadata
    )
    
    return {"status": "added", "id": doc.id}

@router.post("/documents/search")
async def search_documents(request: SearchQuery) -> list[dict[str, Any]]:
    semantic = SemanticMemory()
    results = await semantic.search(request.query, top_k=request.limit)
    
    return results

@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str) -> dict[str, str]:
    semantic = SemanticMemory()
    await semantic.delete_document(doc_id)
    
    return {"status": "deleted", "id": doc_id}