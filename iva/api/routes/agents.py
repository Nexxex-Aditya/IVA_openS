from __future__ import annotations

from typing import Any, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()

class AgentRequest(BaseModel):
    message: str = Field(..., description="Task description")
    agent: Optional[str] = Field(None, description="Specific agent to use (auto-selects if not specified)")
    context: Optional[dict] = Field(None, description="Additional context")
    files: Optional[List[str]] = Field(None, description="Files to work with")

class AgentResponse(BaseModel):
    success: bool
    content: str
    agent_used: str
    actions_taken: List[str]
    error: Optional[str] = None

class CollaborateRequest(BaseModel):
    message: str
    agents: List[str] = Field(..., description="Agents to use")
    context: Optional[dict] = None

@router.get("/list")
async def list_agents() -> List[dict]:
    from iva.agents.orchestrator import get_orchestrator
    
    orchestrator = get_orchestrator()
    return orchestrator.list_agents()

@router.post("/process", response_model=AgentResponse)
async def process_with_agent(request: AgentRequest) -> AgentResponse:
    from iva.agents.orchestrator import get_orchestrator
    from iva.agents.base import Task
    
    orchestrator = get_orchestrator()
    
    if request.agent:
        agent = orchestrator.get_agent(request.agent)
        if not agent:
            raise HTTPException(status_code=404, detail=f"Agent '{request.agent}' not found")
        
        task = Task(
            description=request.message,
            context=request.context,
            files=request.files
        )
        result = await agent.process(task)
    else:
        result = await orchestrator.process(
            request=request.message,
            context=request.context,
            files=request.files
        )
    
    return AgentResponse(
        success=result.success,
        content=result.content,
        agent_used=request.agent or "auto-selected",
        actions_taken=result.actions_taken,
        error=result.error
    )

@router.post("/collaborate", response_model=AgentResponse)
async def collaborate(request: CollaborateRequest) -> AgentResponse:
    from iva.agents.orchestrator import get_orchestrator
    
    orchestrator = get_orchestrator()
    
    result = await orchestrator.collaborate(
        request=request.message,
        agent_names=request.agents,
        context=request.context
    )
    
    return AgentResponse(
        success=result.success,
        content=result.content,
        agent_used=", ".join(request.agents),
        actions_taken=result.actions_taken,
        error=result.error
    )

@router.get("/{agent_name}")
async def get_agent_info(agent_name: str) -> dict:
    from iva.agents.orchestrator import get_orchestrator
    
    orchestrator = get_orchestrator()
    agent = orchestrator.get_agent(agent_name)
    
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")
    
    return agent.get_info()