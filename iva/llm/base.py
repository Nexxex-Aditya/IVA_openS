from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Optional

@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    id: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "arguments": self.arguments,
            "id": self.id
        }

@dataclass
class LLMResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str = ""
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=dict)
    raw_response: Optional[Any] = None
    
    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "tool_calls": [tc.to_dict() for tc in self.tool_calls],
            "model": self.model,
            "finish_reason": self.finish_reason,
            "usage": self.usage
        }

@dataclass
class Message:
    role: str
    content: str
    name: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_calls: list[ToolCall] = field(default_factory=list)

@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters
            }
        }

class BaseLLM(ABC):
    
    def __init__(self, model: str, **kwargs):
        self.model = model
        self.config = kwargs
    
    @abstractmethod
    async def generate(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        stop: Optional[list[str]] = None,
        **kwargs
    ) -> LLMResponse:
        ...
    
    @abstractmethod
    async def generate_with_tools(
        self,
        messages: list[Message],
        tools: list[Tool],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        **kwargs
    ) -> LLMResponse:
        ...
    
    @abstractmethod
    async def stream(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        **kwargs
    ) -> AsyncIterator[str]:
        ...
    
    @abstractmethod
    async def is_available(self) -> bool:
        ...
    
    @abstractmethod
    async def list_models(self) -> list[str]:
        ...
    
    def format_system_prompt(self, system: str, tools: Optional[list[Tool]] = None) -> str:
        if not tools:
            return system
        
        tool_desc = "\n\nYou have access to the following tools:\n"
        for tool in tools:
            tool_desc += f"\n**{tool.name}**: {tool.description}\n"
            tool_desc += f"Parameters: {tool.parameters}\n"
        
        return system + tool_desc