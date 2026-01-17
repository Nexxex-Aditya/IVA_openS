from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

@dataclass
class MemoryMessage:
    role: str
    content: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    metadata: dict[str, Any] = field(default_factory=dict)

class WorkingMemory:
    
    def __init__(self, max_turns: int = 20):
        self.max_turns = max_turns
        self.messages: list[MemoryMessage] = []
        self.context: dict[str, Any] = {}
        self.task_results: dict[str, Any] = {}
        self.created_at = datetime.utcnow()
    
    def add_user_message(self, content: str, metadata: Optional[dict] = None):
        self.messages.append(MemoryMessage(
            role="user",
            content=content,
            metadata=metadata or {}
        ))
        self._trim_messages()
    
    def add_assistant_message(self, content: str, metadata: Optional[dict] = None):
        self.messages.append(MemoryMessage(
            role="assistant",
            content=content,
            metadata=metadata or {}
        ))
        self._trim_messages()
    
    def add_system_message(self, content: str):
        self.messages.append(MemoryMessage(
            role="system",
            content=content
        ))
    
    def _trim_messages(self):
        while len(self.messages) > self.max_turns * 2:
            for i, msg in enumerate(self.messages):
                if msg.role != "system":
                    self.messages.pop(i)
                    break
    
    def get_conversation_history(self, last_n: Optional[int] = None) -> list[dict[str, str]]:
        messages = self.messages if last_n is None else self.messages[-last_n:]
        return [
            {"role": msg.role, "content": msg.content}
            for msg in messages
        ]
    
    def get_last_user_message(self) -> Optional[str]:
        for msg in reversed(self.messages):
            if msg.role == "user":
                return msg.content
        return None
    
    def get_last_assistant_message(self) -> Optional[str]:
        for msg in reversed(self.messages):
            if msg.role == "assistant":
                return msg.content
        return None
    
    def set_context(self, key: str, value: Any):
        self.context[key] = value
    
    def get_context(self, key: Optional[str] = None) -> Any:
        if key:
            return self.context.get(key)
        return self.context.copy()
    
    def store_task_result(self, task_id: str, result: Any):
        self.task_results[task_id] = {
            "result": result,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def get_task_result(self, task_id: str) -> Optional[Any]:
        entry = self.task_results.get(task_id)
        return entry["result"] if entry else None
    
    def clear(self):
        self.messages.clear()
        self.context.clear()
        self.task_results.clear()
    
    def get_summary(self) -> dict[str, Any]:
        return {
            "message_count": len(self.messages),
            "context_keys": list(self.context.keys()),
            "task_result_count": len(self.task_results),
            "created_at": self.created_at.isoformat()
        }