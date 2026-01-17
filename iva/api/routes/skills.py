from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from iva.skills.registry import get_registry

router = APIRouter()

class SkillInfo(BaseModel):
    name: str
    version: str
    description: str
    triggers: dict[str, Any]
    inputs: list[dict[str, Any]]
    outputs: list[dict[str, Any]]
    tags: list[str]

class SkillCreateRequest(BaseModel):
    name: str = Field(..., description="Unique skill name")
    version: str = Field(default="1.0.0", description="Skill version")
    description: str = Field(..., description="What the skill does")
    triggers: dict[str, Any] = Field(default_factory=lambda: {"keywords": [], "intents": []})
    inputs: list[dict[str, Any]] = Field(default_factory=list)
    outputs: list[dict[str, Any]] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    execution_type: str = Field(default="python")
    handler_code: Optional[str] = Field(None, description="Python handler code")

class SkillUpdateRequest(BaseModel):
    version: Optional[str] = None
    description: Optional[str] = None
    triggers: Optional[dict[str, Any]] = None
    inputs: Optional[list[dict[str, Any]]] = None
    outputs: Optional[list[dict[str, Any]]] = None
    tags: Optional[list[str]] = None
    handler_code: Optional[str] = None

def _get_skills_dir() -> Path:
    from iva.config import get_config
    config = get_config()
    skills_dir = Path(config.skills.user_path)
    skills_dir.mkdir(parents=True, exist_ok=True)
    return skills_dir

@router.get("")
async def list_skills() -> list[dict[str, Any]]:
    registry = get_registry()
    skills = registry.list_all()
    
    return [
        {
            "name": skill.name,
            "version": skill.version,
            "description": skill.description,
            "tags": skill.tags,
            "trigger_keywords": skill.triggers.keywords[:5] if skill.triggers else [],
            "editable": hasattr(skill, '_source_path')
        }
        for skill in skills
    ]

@router.get("/{skill_name}")
async def get_skill(skill_name: str) -> dict[str, Any]:
    registry = get_registry()
    skill = registry.get(skill_name)
    
    if not skill:
        raise HTTPException(status_code=404, detail=f"Skill not found: {skill_name}")
    
    return {
        "name": skill.name,
        "version": skill.version,
        "description": skill.description,
        "triggers": {
            "keywords": skill.triggers.keywords if skill.triggers else [],
            "file_types": skill.triggers.file_types if skill.triggers else [],
            "intents": skill.triggers.intents if skill.triggers else []
        },
        "inputs": [
            {
                "name": inp.name,
                "type": str(inp.type),
                "description": inp.description,
                "required": inp.required,
                "default": inp.default,
                "options": inp.options
            }
            for inp in skill.inputs
        ],
        "outputs": [
            {
                "name": out.name,
                "type": out.type,
                "description": out.description
            }
            for out in skill.outputs
        ],
        "execution": {
            "type": skill.execution.type if skill.execution else "python",
            "timeout": skill.execution.timeout_seconds if skill.execution else 30,
            "requires": skill.execution.requires if skill.execution else []
        },
        "tags": skill.tags,
        "author": skill.author,
        "has_handler": skill.handler_fn is not None
    }

@router.post("")
async def create_skill(request: SkillCreateRequest) -> dict[str, Any]:
    registry = get_registry()
    
    if registry.get(request.name):
        raise HTTPException(status_code=400, detail=f"Skill already exists: {request.name}")
    
    skills_dir = _get_skills_dir()
    skill_dir = skills_dir / request.name
    skill_dir.mkdir(parents=True, exist_ok=True)
    
    skill_yaml = {
        "name": request.name,
        "version": request.version,
        "description": request.description,
        "author": "user",
        "triggers": request.triggers,
        "inputs": request.inputs,
        "outputs": request.outputs,
        "execution": {
            "type": request.execution_type,
            "timeout_seconds": 30,
            "requires": []
        },
        "tags": request.tags
    }
    
    yaml_path = skill_dir / "skill.yaml"
    with open(yaml_path, 'w') as f:
        yaml.dump(skill_yaml, f, default_flow_style=False)
    
    if request.handler_code:
        handler_path = skill_dir / "handler.py"
        with open(handler_path, 'w') as f:
            f.write(request.handler_code)
    else:
        handler_path = skill_dir / "handler.py"
        template = f'''"""
Handler for {request.name} skill.
    Execute the skill.
    
    Args:
        **inputs: Input parameters defined in skill.yaml
        
    Returns:
        dict: Output values
    Update an existing skill.
    Delete a user-created skill.
    Reload all skills from disk.
    
    Useful for development when skills are modified.
    Get the LLM tool definition for a skill.
    
    This is the format used when calling the LLM with tools.
    Test a skill with given inputs.
    
    Useful for development and debugging skills.
    Get the source code and YAML of a user skill.