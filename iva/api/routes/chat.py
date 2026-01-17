from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from iva.api.main import get_brain
from iva.core.brain import BrainResponse

router = APIRouter()

class ChatRequest(BaseModel):
    message: str = Field(..., description="User message")
    files: Optional[list[str]] = Field(None, description="Optional file paths")
    context: Optional[dict[str, Any]] = Field(None, description="Additional context")
    session_id: Optional[str] = Field(None, description="Session ID for continuity")

class ChatResponse(BaseModel):
    content: str
    success: bool
    needs_input: bool = False
    input_prompt: Optional[str] = None
    skills_used: list[str] = []
    session_id: str
    metadata: dict[str, Any] = {}

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    brain = get_brain()
    
    response: BrainResponse = await brain.process(
        user_input=request.message,
        files=request.files,
        context=request.context
    )
    
    return ChatResponse(
        content=response.content,
        success=response.success,
        needs_input=response.needs_input,
        input_prompt=response.input_prompt,
        skills_used=response.metadata.get("skills_used", []) if response.metadata else [],
        session_id=brain.session_id,
        metadata=response.metadata or {}
    )

class SimpleMessage(BaseModel):
    message: str

@router.post("/chat/simple")
async def simple_chat(request: SimpleMessage) -> dict[str, str]:
    brain = get_brain()
    response = await brain.chat(request.message)
    return {"response": response}

@router.get("/sessions/current")
async def get_current_session() -> dict[str, Any]:
    brain = get_brain()
    return brain.get_memory_summary()

@router.post("/sessions/clear")
async def clear_session() -> dict[str, str]:
    brain = get_brain()
    brain.clear_memory()
    return {"status": "cleared", "session_id": brain.session_id}

@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()
    brain = get_brain()
    
    try:
        while True:
            data = await websocket.receive_json()
            message = data.get("message", "")
            files = data.get("files")
            context = data.get("context")
            
            if not message:
                await websocket.send_json({"error": "No message provided"})
                continue
            
            response = await brain.process(
                user_input=message,
                files=files,
                context=context
            )
            
            await websocket.send_json(response.to_dict())
    
    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"error": str(e)})
        await websocket.close()