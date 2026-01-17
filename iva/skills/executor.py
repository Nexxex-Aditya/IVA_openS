from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

from iva.config import get_config
from iva.skills.base import Skill, SkillResult
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=4)

class SkillExecutor:
    
    def __init__(self, timeout: Optional[int] = None):
        config = get_config()
        self.default_timeout = timeout or config.skills.execution_timeout
        self.registry = get_registry()
    
    async def execute(
        self,
        skill_name: str,
        inputs: dict[str, Any],
        timeout: Optional[int] = None
    ) -> SkillResult:
        start_time = time.time()
        timeout = timeout or self.default_timeout
        
        skill = self.registry.get(skill_name)
        if not skill:
            return SkillResult(
                success=False,
                error=f"Skill not found: {skill_name}",
                skill_name=skill_name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
        
        return await self.execute_skill(skill, inputs, timeout)
    
    async def execute_skill(
        self,
        skill: Skill,
        inputs: dict[str, Any],
        timeout: Optional[int] = None
    ) -> SkillResult:
        start_time = time.time()
        timeout = timeout or skill.execution.timeout_seconds or self.default_timeout
        
        valid, errors = skill.validate_inputs(inputs)
        if not valid:
            return SkillResult(
                success=False,
                error=f"Input validation failed: {'; '.join(errors)}",
                skill_name=skill.name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
        
        final_inputs = skill.get_input_defaults()
        final_inputs.update(inputs)
        
        if skill.execution.type == "python":
            return await self._execute_python(skill, final_inputs, timeout, start_time)
        else:
            return SkillResult(
                success=False,
                error=f"Unsupported execution type: {skill.execution.type}",
                skill_name=skill.name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
    
    async def _execute_python(
        self,
        skill: Skill,
        inputs: dict[str, Any],
        timeout: int,
        start_time: float
    ) -> SkillResult:
        if not skill.handler_fn:
            return SkillResult(
                success=False,
                error=f"No handler loaded for skill: {skill.name}",
                skill_name=skill.name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
        
        try:
            if asyncio.iscoroutinefunction(skill.handler_fn):
                result = await asyncio.wait_for(
                    skill.handler_fn(**inputs),
                    timeout=timeout
                )
            else:
                loop = asyncio.get_event_loop()
                result = await asyncio.wait_for(
                    loop.run_in_executor(_executor, lambda: skill.handler_fn(**inputs)),
                    timeout=timeout
                )
            
            if isinstance(result, dict):
                outputs = result
            else:
                outputs = {"result": result}
            
            return SkillResult(
                success=True,
                outputs=outputs,
                skill_name=skill.name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
        
        except asyncio.TimeoutError:
            return SkillResult(
                success=False,
                error=f"Skill execution timed out after {timeout}s",
                skill_name=skill.name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
        except Exception as e:
            logger.exception(f"Skill execution failed: {skill.name}")
            return SkillResult(
                success=False,
                error=str(e),
                skill_name=skill.name,
                execution_time_ms=(time.time() - start_time) * 1000
            )
    
    async def execute_tool_call(
        self,
        tool_name: str,
        arguments: dict[str, Any]
    ) -> SkillResult:
        logger.info(f"Executing tool call: {tool_name}")
        return await self.execute(tool_name, arguments)