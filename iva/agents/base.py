from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from iva.llm.base import BaseLLM, Message
from iva.llm.registry import get_llm

logger = logging.getLogger(__name__)

class AgentType(Enum):
    RESEARCH = "research"
    CODING = "coding"
    COMPUTER = "computer"
    WRITING = "writing"
    ANALYSIS = "analysis"
    GENERAL = "general"

@dataclass
class AgentResult:
    success: bool
    content: str
    data: Optional[Dict[str, Any]] = None
    actions_taken: List[str] = field(default_factory=list)
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "content": self.content,
            "data": self.data,
            "actions_taken": self.actions_taken,
            "error": self.error
        }

@dataclass
class Task:
    description: str
    context: Optional[Dict[str, Any]] = None
    files: Optional[List[str]] = None
    requires_confirmation: bool = False
    max_steps: int = 10

class Agent(ABC):
    
    name: str = "base_agent"
    description: str = "Base agent"
    agent_type: AgentType = AgentType.GENERAL
    skills: List[str] = []
    
    system_prompt: str = """You are a helpful AI agent. 
Complete the given task step by step.
Be thorough but efficient."""
    
    def __init__(self, llm: Optional[BaseLLM] = None):
        self.llm = llm or get_llm()
        self._history: List[Message] = []
    
    @abstractmethod
    async def process(self, task: Task) -> AgentResult:
        pass
    
    async def think(self, prompt: str, context: Optional[str] = None) -> str:
        messages = [
            Message(role="system", content=self.system_prompt)
        ]
        
        if context:
            messages.append(Message(role="system", content=f"Context:\n{context}"))
        
        messages.extend(self._history)
        messages.append(Message(role="user", content=prompt))
        
        response = await self.llm.generate(messages)
        
        content = response.content if hasattr(response, 'content') else str(response)
        
        self._history.append(Message(role="user", content=prompt))
        self._history.append(Message(role="assistant", content=content))
        
        return content
    
    def clear_history(self):
        self._history.clear()
    
    def get_info(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "type": self.agent_type.value,
            "description": self.description,
            "skills": self.skills
        }