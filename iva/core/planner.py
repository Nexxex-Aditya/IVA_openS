from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from iva.llm.base import BaseLLM, Message, Tool
from iva.skills.base import Skill
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

class StepType(str, Enum):
    SKILL_CALL = "skill_call"
    LLM_REASON = "llm_reason"
    USER_INPUT = "user_input"
    COMPLETE = "complete"

@dataclass
class ExecutionStep:
    step_type: StepType
    description: str
    skill_name: Optional[str] = None
    skill_inputs: dict[str, Any] = field(default_factory=dict)
    requires: list[int] = field(default_factory=list)
    order: int = 0

@dataclass
class ExecutionPlan:
    request: str
    steps: list[ExecutionStep]
    selected_skills: list[str]
    reasoning: str = ""
    
    def is_simple(self) -> bool:
        return len(self.steps) == 1
    
    def get_next_step(self, completed: set[int]) -> Optional[ExecutionStep]:
        for i, step in enumerate(self.steps):
            if i in completed:
                continue
            if all(dep in completed for dep in step.requires):
                return step
        return None

class Planner:
    
    PLANNING_PROMPT = """You are a task planner. Your job is to analyze user requests and create execution plans.

Available skills:
{skills_description}

Given a user request, you must:
1. Identify which skill(s) can help accomplish the task
2. Extract the required parameters for each skill
3. If multiple skills are needed, determine the order

Respond in JSON format:
{{
    "reasoning": "Brief explanation of your plan",
    "steps": [
        {{
            "type": "skill_call",
            "skill": "skill_name",
            "inputs": {{"param1": "value1"}},
            "description": "What this step does"
        }}
    ]
}}

If you cannot accomplish the task with available skills, respond:
{{
    "reasoning": "Why you cannot help",
    "steps": [
        {{
            "type": "llm_reason",
            "description": "Direct response to user"
        }}
    ]
}}

If you need more information from the user:
{{
    "reasoning": "What you need to know",
    "steps": [
        {{
            "type": "user_input",
            "description": "Question for the user"
        }}
    ]
}}"""

    def __init__(self, llm: BaseLLM, max_steps: int = 10):
        self.llm = llm
        self.max_steps = max_steps
        self.registry = get_registry()
    
    def _get_skills_description(self, skills: list[Skill]) -> str:
        desc_parts = []
        for skill in skills:
            inputs_desc = ", ".join(
                f"{inp.name}: {inp.type}" + (" (required)" if inp.required else " (optional)")
                for inp in skill.inputs
            )
            desc_parts.append(f"""
**{skill.name}**: {skill.description}
  Inputs: {inputs_desc}
  Triggers: {', '.join(skill.triggers.keywords[:5])}""")
        
        return "\n".join(desc_parts)
    
    async def plan(
        self,
        request: str,
        context: Optional[dict[str, Any]] = None,
        files: Optional[list[str]] = None
    ) -> ExecutionPlan:
        matching_skills = self.registry.find_by_trigger(request, files)
        
        if not matching_skills:
            logger.debug("No matching skills found, using LLM reasoning")
            return ExecutionPlan(
                request=request,
                steps=[ExecutionStep(
                    step_type=StepType.LLM_REASON,
                    description="Respond directly to user",
                    order=0
                )],
                selected_skills=[],
                reasoning="No matching skills found for this request"
            )
        
        all_skills = self.registry.list_all()
        
        top_skill, top_score = matching_skills[0]
        if top_score > 0.6 and len(matching_skills) == 1:
            return await self._plan_simple(request, top_skill, files)
        
        return await self._plan_with_llm(request, all_skills, context, files)
    
    async def _plan_simple(
        self,
        request: str,
        skill: Skill,
        files: Optional[list[str]] = None
    ) -> ExecutionPlan:
        inputs = await self._extract_inputs(request, skill, files)
        
        return ExecutionPlan(
            request=request,
            steps=[ExecutionStep(
                step_type=StepType.SKILL_CALL,
                description=f"Execute {skill.name}",
                skill_name=skill.name,
                skill_inputs=inputs,
                order=0
            )],
            selected_skills=[skill.name],
            reasoning=f"Matched skill '{skill.name}' with high confidence"
        )
    
    async def _extract_inputs(
        self,
        request: str,
        skill: Skill,
        files: Optional[list[str]] = None
    ) -> dict[str, Any]:
        inputs_schema = []
        for inp in skill.inputs:
            inp_desc = f"- {inp.name} ({inp.type}): {inp.description}"
            if inp.options:
                inp_desc += f" Options: {inp.options}"
            if not inp.required:
                inp_desc += f" (optional, default: {inp.default})"
            inputs_schema.append(inp_desc)
        
        prompt = f"""Extract inputs for the "{skill.name}" skill from this user request.

Skill: {skill.description}

Required inputs:
{chr(10).join(inputs_schema)}

User request: "{request}"
{"Available files: " + str(files) if files else ""}

Respond with a JSON object containing the extracted input values.
Only include inputs you can clearly identify from the request.
Example: {{"operation": "read", "path": "file.txt"}}"""

        messages = [
            Message(role="system", content="You extract structured data from text. Respond only with valid JSON."),
            Message(role="user", content=prompt)
        ]
        
        try:
            response = await self.llm.generate(messages, temperature=0.1, max_tokens=500)
            
            content = response.content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            content = content.strip()
            
            inputs = json.loads(content)
            
            if files:
                for inp in skill.inputs:
                    if inp.type == "file" and inp.name not in inputs:
                        inputs[inp.name] = files[0]
            
            return inputs
        
        except Exception as e:
            logger.warning(f"Failed to extract inputs: {e}")
            return skill.get_input_defaults()
    
    async def _plan_with_llm(
        self,
        request: str,
        skills: list[Skill],
        context: Optional[dict[str, Any]] = None,
        files: Optional[list[str]] = None
    ) -> ExecutionPlan:
        skills_desc = self._get_skills_description(skills)
        system = self.PLANNING_PROMPT.format(skills_description=skills_desc)
        
        user_msg = f"User request: {request}"
        if files:
            user_msg += f"\n\nAvailable files: {files}"
        if context:
            user_msg += f"\n\nContext: {json.dumps(context)}"
        
        messages = [
            Message(role="system", content=system),
            Message(role="user", content=user_msg)
        ]
        
        try:
            response = await self.llm.generate(messages, temperature=0.3, max_tokens=1000)
            
            content = response.content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            content = content.strip()
            
            plan_data = json.loads(content)
            
            steps = []
            selected_skills = []
            
            for i, step_data in enumerate(plan_data.get("steps", [])):
                step_type = StepType(step_data.get("type", "llm_reason"))
                skill_name = step_data.get("skill")
                
                steps.append(ExecutionStep(
                    step_type=step_type,
                    description=step_data.get("description", ""),
                    skill_name=skill_name,
                    skill_inputs=step_data.get("inputs", {}),
                    order=i
                ))
                
                if skill_name:
                    selected_skills.append(skill_name)
            
            if not steps:
                steps = [ExecutionStep(
                    step_type=StepType.LLM_REASON,
                    description="Respond to user",
                    order=0
                )]
            
            return ExecutionPlan(
                request=request,
                steps=steps[:self.max_steps],
                selected_skills=selected_skills,
                reasoning=plan_data.get("reasoning", "")
            )
        
        except Exception as e:
            logger.error(f"Planning failed: {e}")
            return ExecutionPlan(
                request=request,
                steps=[ExecutionStep(
                    step_type=StepType.LLM_REASON,
                    description="Respond directly",
                    order=0
                )],
                selected_skills=[],
                reasoning=f"Planning failed: {e}"
            )