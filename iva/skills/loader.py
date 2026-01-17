from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

from iva.skills.base import (
    Skill,
    SkillExecution,
    SkillInput,
    SkillLLMGuidance,
    SkillOutput,
    SkillTriggers,
)

logger = logging.getLogger(__name__)

def load_skill_from_yaml(yaml_path: Path) -> Optional[Skill]:
    try:
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        
        if not data:
            logger.warning(f"Empty skill YAML: {yaml_path}")
            return None
        
        if "skill" in data:
            skill_data = data["skill"]
        elif "name" in data:
            skill_data = data
        else:
            logger.warning(f"Invalid skill YAML (no 'skill' key or 'name' field): {yaml_path}")
            return None
        
        triggers_data = skill_data.get("triggers", {})
        triggers = SkillTriggers(
            keywords=triggers_data.get("keywords", []),
            file_types=triggers_data.get("file_types", []),
            intents=triggers_data.get("intents", []),
            patterns=triggers_data.get("patterns", []),
        )
        
        inputs = []
        for inp_data in skill_data.get("inputs", []):
            inputs.append(SkillInput(
                name=inp_data.get("name", ""),
                type=inp_data.get("type", "str"),
                description=inp_data.get("description", ""),
                required=inp_data.get("required", True),
                default=inp_data.get("default"),
                options=inp_data.get("options", []),
                accepts=inp_data.get("accepts", []),
            ))
        
        outputs = []
        for out_data in skill_data.get("outputs", []):
            outputs.append(SkillOutput(
                name=out_data.get("name", ""),
                type=out_data.get("type", "any"),
                description=out_data.get("description", ""),
                schema=out_data.get("schema"),
            ))
        
        exec_data = skill_data.get("execution", {})
        timeout_value = exec_data.get("timeout_seconds") or exec_data.get("timeout", 60)
        execution = SkillExecution(
            type=exec_data.get("type", "python"),
            handler=exec_data.get("handler", ""),
            timeout_seconds=timeout_value,
            requires=exec_data.get("requires", []),
        )
        
        llm_guidance = None
        guidance_data = skill_data.get("llm_guidance")
        if guidance_data:
            if isinstance(guidance_data, str):
                llm_guidance = SkillLLMGuidance(
                    system_prompt=guidance_data,
                    examples=[],
                )
            elif isinstance(guidance_data, dict):
                llm_guidance = SkillLLMGuidance(
                    system_prompt=guidance_data.get("system_prompt", ""),
                    examples=guidance_data.get("examples", []),
                )
        
        skill = Skill(
            name=skill_data.get("name", yaml_path.stem),
            version=skill_data.get("version", "1.0.0"),
            description=skill_data.get("description", ""),
            triggers=triggers,
            inputs=inputs,
            outputs=outputs,
            execution=execution,
            llm_guidance=llm_guidance,
            author=skill_data.get("author", ""),
            tags=skill_data.get("tags", []),
            source_path=str(yaml_path),
        )
        
        return skill
    
    except Exception as e:
        logger.error(f"Failed to load skill from {yaml_path}: {e}")
        return None

def load_handler(skill: Skill, skill_dir: Path) -> Optional[Callable]:
    if skill.execution.type != "python":
        return None
    
    handler_path = skill.execution.handler
    if not handler_path:
        return None
    
    try:
        parts = handler_path.rsplit(".", 1)
        if len(parts) != 2:
            logger.error(f"Invalid handler path: {handler_path}")
            return None
        
        module_name, func_name = parts
        
        module_file = skill_dir / f"{module_name}.py"
        if not module_file.exists():
            logger.error(f"Handler module not found: {module_file}")
            return None
        
        spec = importlib.util.spec_from_file_location(
            f"iva.skills.dynamic.{skill.name}.{module_name}",
            module_file
        )
        if spec is None or spec.loader is None:
            logger.error(f"Failed to create module spec for: {module_file}")
            return None
        
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        if not hasattr(module, func_name):
            logger.error(f"Function {func_name} not found in {module_file}")
            return None
        
        handler_fn = getattr(module, func_name)
        
        if not callable(handler_fn):
            logger.error(f"{func_name} is not callable")
            return None
        
        logger.debug(f"Loaded handler: {handler_path}")
        return handler_fn
    
    except Exception as e:
        logger.error(f"Failed to load handler {handler_path}: {e}")
        return None

def load_skill_directory(skill_dir: Path) -> Optional[Skill]:
    yaml_file = skill_dir / "skill.yaml"
    if not yaml_file.exists():
        yaml_file = skill_dir / "skill.yml"
        if not yaml_file.exists():
            logger.debug(f"No skill.yaml in {skill_dir}")
            return None
    
    skill = load_skill_from_yaml(yaml_file)
    if not skill:
        return None
    
    handler_fn = load_handler(skill, skill_dir)
    if handler_fn:
        skill.handler_fn = handler_fn
    elif skill.execution.type == "python":
        logger.warning(f"Skill {skill.name} has no handler loaded")
    
    logger.info(f"Loaded skill: {skill.name} v{skill.version}")
    return skill

def scan_skills_directory(base_dir: Path) -> list[Skill]:
    skills = []
    
    if not base_dir.exists():
        logger.warning(f"Skills directory does not exist: {base_dir}")
        return skills
    
    for item in base_dir.iterdir():
        if item.is_dir():
            skill = load_skill_directory(item)
            if skill:
                skills.append(skill)
    
    logger.info(f"Scanned {base_dir}: found {len(skills)} skills")
    return skills