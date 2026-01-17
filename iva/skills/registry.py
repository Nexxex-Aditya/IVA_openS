from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from iva.config import get_config
from iva.skills.base import Skill
from iva.skills.loader import scan_skills_directory

logger = logging.getLogger(__name__)

class SkillRegistry:
    
    def __init__(self):
        self._skills: dict[str, Skill] = {}
        self._loaded = False
    
    def load(self, force: bool = False):
        if self._loaded and not force:
            return
        
        config = get_config()
        
        self._skills.clear()
        
        builtin_path = Path(config.skills.builtin_path)
        if builtin_path.exists():
            for skill in scan_skills_directory(builtin_path):
                self.register(skill)
        
        user_path = Path(config.skills.user_path)
        if user_path.exists():
            for skill in scan_skills_directory(user_path):
                self.register(skill)
        
        self._loaded = True
        logger.info(f"Loaded {len(self._skills)} skills")
    
    def register(self, skill: Skill):
        if skill.name in self._skills:
            logger.warning(f"Overwriting existing skill: {skill.name}")
        self._skills[skill.name] = skill
        logger.debug(f"Registered skill: {skill.name}")
    
    def unregister(self, name: str):
        if name in self._skills:
            del self._skills[name]
            logger.debug(f"Unregistered skill: {name}")
    
    def get(self, name: str) -> Optional[Skill]:
        self.load()
        return self._skills.get(name)
    
    def list_all(self) -> list[Skill]:
        self.load()
        return list(self._skills.values())
    
    def list_names(self) -> list[str]:
        self.load()
        return list(self._skills.keys())
    
    def find_by_trigger(self, text: str, files: Optional[list[str]] = None) -> list[tuple[Skill, float]]:
        self.load()
        
        matches = []
        for skill in self._skills.values():
            score = skill.triggers.matches(text, files)
            if score > 0:
                matches.append((skill, score))
        
        matches.sort(key=lambda x: x[1], reverse=True)
        return matches
    
    def find_by_intent(self, intent: str) -> list[Skill]:
        self.load()
        
        return [
            skill for skill in self._skills.values()
            if intent in skill.triggers.intents
        ]
    
    def find_by_file_type(self, extension: str) -> list[Skill]:
        self.load()
        
        ext = extension if extension.startswith(".") else f".{extension}"
        return [
            skill for skill in self._skills.values()
            if ext in skill.triggers.file_types
        ]
    
    def get_as_tools(self, skill_names: Optional[list[str]] = None) -> list[dict]:
        self.load()
        
        skills = (
            [self._skills[name] for name in skill_names if name in self._skills]
            if skill_names
            else self._skills.values()
        )
        
        return [skill.to_tool_definition() for skill in skills]
    
    def reload(self):
        logger.info("Reloading skills...")
        self.load(force=True)

_registry: Optional[SkillRegistry] = None

def get_registry() -> SkillRegistry:
    global _registry
    if _registry is None:
        _registry = SkillRegistry()
    return _registry