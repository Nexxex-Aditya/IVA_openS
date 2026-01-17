from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional, Union

class SkillInputType(str, Enum):
    STRING = "str"
    INTEGER = "int"
    FLOAT = "float"
    BOOLEAN = "bool"
    FILE = "file"
    LIST = "list"
    DICT = "dict"
    ENUM = "enum"
    ANY = "any"

@dataclass
class SkillInput:
    name: str
    type: SkillInputType | str
    description: str = ""
    required: bool = True
    default: Any = None
    options: list[Any] = field(default_factory=list)
    accepts: list[str] = field(default_factory=list)
    
    def validate(self, value: Any) -> tuple[bool, str]:
        if value is None:
            if self.required and self.default is None:
                return False, f"Required input '{self.name}' is missing"
            return True, ""
        
        type_str = self.type if isinstance(self.type, str) else self.type.value
        
        if type_str == "str" and not isinstance(value, str):
            return False, f"Input '{self.name}' must be a string"
        if type_str == "int" and not isinstance(value, int):
            return False, f"Input '{self.name}' must be an integer"
        if type_str == "float" and not isinstance(value, (int, float)):
            return False, f"Input '{self.name}' must be a number"
        if type_str == "bool" and not isinstance(value, bool):
            return False, f"Input '{self.name}' must be a boolean"
        if type_str == "list" and not isinstance(value, list):
            return False, f"Input '{self.name}' must be a list"
        if type_str == "dict" and not isinstance(value, dict):
            return False, f"Input '{self.name}' must be a dictionary"
        
        if type_str == "enum" and self.options:
            if value not in self.options:
                return False, f"Input '{self.name}' must be one of: {self.options}"
        
        return True, ""

@dataclass
class SkillOutput:
    name: str
    type: str
    description: str = ""
    schema: Optional[dict[str, Any]] = None

@dataclass
class SkillTriggers:
    keywords: list[str] = field(default_factory=list)
    file_types: list[str] = field(default_factory=list)
    intents: list[str] = field(default_factory=list)
    patterns: list[str] = field(default_factory=list)
    
    def matches(self, text: str, files: Optional[list[str]] = None) -> float:
        score = 0.0
        text_lower = text.lower()
        
        if self.keywords:
            keyword_matches = sum(1 for kw in self.keywords if kw.lower() in text_lower)
            score += (keyword_matches / len(self.keywords)) * 0.5
        
        if files and self.file_types:
            for file in files:
                ext = "." + file.split(".")[-1].lower() if "." in file else ""
                if ext in self.file_types:
                    score += 0.3
                    break
        
        return min(1.0, score)

@dataclass
class SkillLLMGuidance:
    system_prompt: str = ""
    examples: list[dict[str, str]] = field(default_factory=list)
    
    def get_prompt_section(self) -> str:
        parts = []
        if self.system_prompt:
            parts.append(self.system_prompt)
        if self.examples:
            parts.append("\nExamples:")
            for ex in self.examples:
                parts.append(f"  User: {ex.get('user', '')}")
                parts.append(f"  Call: {ex.get('call', '')}")
        return "\n".join(parts)

@dataclass
class SkillExecution:
    type: str = "python"
    handler: str = ""
    timeout_seconds: int = 60
    requires: list[str] = field(default_factory=list)

@dataclass
class Skill:
    name: str
    version: str
    description: str
    
    triggers: SkillTriggers
    inputs: list[SkillInput]
    outputs: list[SkillOutput]
    execution: SkillExecution
    
    llm_guidance: Optional[SkillLLMGuidance] = None
    
    handler_fn: Optional[Callable] = field(default=None, repr=False)
    source_path: Optional[str] = None
    
    author: str = ""
    tags: list[str] = field(default_factory=list)
    
    def validate_inputs(self, inputs: dict[str, Any]) -> tuple[bool, list[str]]:
        errors = []
        
        for input_def in self.inputs:
            value = inputs.get(input_def.name, input_def.default)
            valid, error = input_def.validate(value)
            if not valid:
                errors.append(error)
        
        return len(errors) == 0, errors
    
    def get_input_defaults(self) -> dict[str, Any]:
        return {
            inp.name: inp.default
            for inp in self.inputs
            if inp.default is not None
        }
    
    def to_tool_definition(self) -> dict[str, Any]:
        properties = {}
        required = []
        
        for inp in self.inputs:
            type_map = {
                "str": "string",
                "int": "integer",
                "float": "number",
                "bool": "boolean",
                "list": "array",
                "dict": "object",
                "file": "string",
                "enum": "string",
                "any": "string",
            }
            
            type_str = inp.type if isinstance(inp.type, str) else inp.type.value
            json_type = type_map.get(type_str, "string")
            
            prop = {
                "type": json_type,
                "description": inp.description or inp.name,
            }
            
            if inp.options:
                prop["enum"] = inp.options
            
            properties[inp.name] = prop
            
            if inp.required:
                required.append(inp.name)
        
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required
                }
            }
        }

@dataclass
class SkillResult:
    success: bool
    outputs: dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    skill_name: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "outputs": self.outputs,
            "error": self.error,
            "execution_time_ms": self.execution_time_ms,
            "skill_name": self.skill_name,
            "timestamp": self.timestamp.isoformat(),
        }