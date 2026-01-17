from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from iva.config import get_config
from iva.core.executor import ExecutionResult, TaskExecutor
from iva.core.planner import ExecutionPlan, Planner, StepType
from iva.llm.base import BaseLLM, Message
from iva.llm.registry import get_llm
from iva.memory.working import WorkingMemory
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

@dataclass
class BrainResponse:
    content: str
    success: bool
    plan: Optional[ExecutionPlan] = None
    execution_result: Optional[ExecutionResult] = None
    needs_input: bool = False
    input_prompt: Optional[str] = None
    metadata: dict[str, Any] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "success": self.success,
            "needs_input": self.needs_input,
            "input_prompt": self.input_prompt,
            "metadata": self.metadata or {},
        }

class Brain:
    
    def __init__(
        self,
        llm: Optional[BaseLLM] = None,
        session_id: Optional[str] = None
    ):
        config = get_config()
        
        self.llm = llm or get_llm()
        self.session_id = session_id or f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        self.planner = Planner(self.llm, max_steps=config.brain.max_planning_steps)
        self.executor = TaskExecutor(self.llm, max_retries=config.brain.max_retries)
        self.memory = WorkingMemory(max_turns=config.memory.max_conversation_turns)
        
        get_registry().load()
        
        logger.info(f"Brain initialized for session: {self.session_id}")
    
    async def process(
        self,
        user_input: str,
        files: Optional[list[str]] = None,
        context: Optional[dict[str, Any]] = None
    ) -> BrainResponse:
        logger.info(f"Processing: {user_input[:100]}...")
        
        self.memory.add_user_message(user_input)
        
        memory_context = self.memory.get_context()
        if context:
            memory_context.update(context)
        
        try:
            plan = await self.planner.plan(
                request=user_input,
                context=memory_context,
                files=files
            )
            
            logger.debug(f"Plan created with {len(plan.steps)} steps: {plan.reasoning}")
            
            for step in plan.steps:
                if step.step_type == StepType.USER_INPUT:
                    return BrainResponse(
                        content=step.description,
                        success=True,
                        plan=plan,
                        needs_input=True,
                        input_prompt=step.description
                    )
            
            result = await self.executor.execute(plan, context=memory_context)
            
            response_content = await self._generate_response(
                user_input, plan, result
            )
            
            self.memory.add_assistant_message(
                response_content,
                metadata={
                    "plan": plan.reasoning,
                    "skills_used": plan.selected_skills,
                    "success": result.success
                }
            )
            
            return BrainResponse(
                content=response_content,
                success=result.success,
                plan=plan,
                execution_result=result,
                metadata={
                    "skills_used": plan.selected_skills,
                    "steps_executed": len(result.step_results)
                }
            )
        
        except Exception as e:
            logger.exception("Brain processing failed")
            error_msg = f"I encountered an error: {str(e)}"
            self.memory.add_assistant_message(error_msg, metadata={"error": str(e)})
            
            return BrainResponse(
                content=error_msg,
                success=False,
                metadata={"error": str(e)}
            )
    
    async def _generate_response(
        self,
        user_input: str,
        plan: ExecutionPlan,
        result: ExecutionResult
    ) -> str:
        if result.final_output:
            if isinstance(result.final_output, str):
                return result.final_output
            
            return self._format_structured_output(result.final_output)
        
        if not result.success:
            failed_steps = [
                r for r in result.step_results if not r.success
            ]
            if failed_steps:
                error = failed_steps[0].error
                return f"I wasn't able to complete that task. {error}"
            return "I encountered an issue completing that task."
        
        if plan.selected_skills:
            return f"I used {', '.join(plan.selected_skills)} to help with your request."
        
        return "Done!"
    
    def _format_structured_output(self, output: Any) -> str:
        if isinstance(output, dict):
            if "result" in output:
                return self._format_structured_output(output["result"])
            
            if "summary" in output:
                summary = output["summary"]
                if "result" in output and isinstance(output["result"], dict):
                    details = []
                    for k, v in output["result"].items():
                        if k not in ["rows", "items"] and not isinstance(v, (list, dict)):
                            details.append(f"- {k}: {v}")
                    if details:
                        return f"{summary}\n\n" + "\n".join(details[:10])
                return summary
            
            parts = []
            for k, v in output.items():
                if not isinstance(v, (list, dict)) or len(str(v)) < 100:
                    parts.append(f"**{k}**: {v}")
                else:
                    parts.append(f"**{k}**: (complex data)")
            return "\n".join(parts[:15])
        
        return str(output)
    
    async def chat(self, message: str) -> str:
        response = await self.process(message)
        return response.content
    
    def get_memory_summary(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "turns": len(self.memory.messages) // 2,
            "context_keys": list(self.memory.context.keys())
        }
    
    def clear_memory(self):
        self.memory.clear()
        logger.info(f"Memory cleared for session: {self.session_id}")