from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from iva.core.planner import ExecutionPlan, ExecutionStep, StepType
from iva.llm.base import BaseLLM, Message
from iva.skills.base import SkillResult
from iva.skills.executor import SkillExecutor

logger = logging.getLogger(__name__)

@dataclass
class StepResult:
    step: ExecutionStep
    success: bool
    output: Any = None
    error: Optional[str] = None

@dataclass
class ExecutionResult:
    plan: ExecutionPlan
    success: bool
    step_results: list[StepResult] = field(default_factory=list)
    final_output: Any = None
    error: Optional[str] = None
    
    def get_outputs(self) -> dict[str, Any]:
        outputs = {}
        for i, result in enumerate(self.step_results):
            if result.success and result.output:
                outputs[f"step_{i}"] = result.output
        return outputs

class TaskExecutor:
    
    def __init__(self, llm: BaseLLM, max_retries: int = 3):
        self.llm = llm
        self.skill_executor = SkillExecutor()
        self.max_retries = max_retries
    
    async def execute(
        self,
        plan: ExecutionPlan,
        context: Optional[dict[str, Any]] = None
    ) -> ExecutionResult:
        logger.info(f"Executing plan with {len(plan.steps)} steps")
        
        step_results: list[StepResult] = []
        completed: set[int] = set()
        step_outputs: dict[int, Any] = {}
        
        while True:
            next_step = None
            for i, step in enumerate(plan.steps):
                if i in completed:
                    continue
                if all(dep in completed for dep in step.requires):
                    next_step = (i, step)
                    break
            
            if next_step is None:
                break
            
            step_idx, step = next_step
            
            result = await self._execute_step(
                step,
                previous_outputs=step_outputs,
                context=context
            )
            
            step_results.append(result)
            completed.add(step_idx)
            
            if result.success:
                step_outputs[step_idx] = result.output
            else:
                logger.warning(f"Step {step_idx} failed: {result.error}")
                
        success = all(r.success for r in step_results)
        
        final_output = await self._generate_final_output(
            plan, step_results, step_outputs, context
        )
        
        return ExecutionResult(
            plan=plan,
            success=success,
            step_results=step_results,
            final_output=final_output,
            error=None if success else "Some steps failed"
        )
    
    async def _execute_step(
        self,
        step: ExecutionStep,
        previous_outputs: dict[int, Any],
        context: Optional[dict[str, Any]] = None
    ) -> StepResult:
        logger.debug(f"Executing step: {step.step_type} - {step.description}")
        
        if step.step_type == StepType.SKILL_CALL:
            return await self._execute_skill_step(step, previous_outputs)
        
        elif step.step_type == StepType.LLM_REASON:
            return await self._execute_llm_step(step, previous_outputs, context)
        
        elif step.step_type == StepType.USER_INPUT:
            return StepResult(
                step=step,
                success=False,
                error="User input needed - should be handled before execution"
            )
        
        elif step.step_type == StepType.COMPLETE:
            return StepResult(step=step, success=True, output="Task complete")
        
        else:
            return StepResult(
                step=step,
                success=False,
                error=f"Unknown step type: {step.step_type}"
            )
    
    async def _execute_skill_step(
        self,
        step: ExecutionStep,
        previous_outputs: dict[int, Any]
    ) -> StepResult:
        if not step.skill_name:
            return StepResult(
                step=step,
                success=False,
                error="No skill name specified"
            )
        
        inputs = self._substitute_references(step.skill_inputs, previous_outputs)
        
        skill_result: SkillResult = await self.skill_executor.execute(
            step.skill_name,
            inputs
        )
        
        return StepResult(
            step=step,
            success=skill_result.success,
            output=skill_result.outputs if skill_result.success else None,
            error=skill_result.error
        )
    
    async def _execute_llm_step(
        self,
        step: ExecutionStep,
        previous_outputs: dict[int, Any],
        context: Optional[dict[str, Any]] = None
    ) -> StepResult:
        context_str = ""
        if previous_outputs:
            context_str = "\n\nPrevious step results:\n"
            for i, output in previous_outputs.items():
                context_str += f"Step {i}: {self._summarize_output(output)}\n"
        
        if context:
            context_str += f"\nSession context: {context}"
        
        messages = [
            Message(
                role="system",
                content="You are a helpful AI assistant. Use the provided context to assist the user."
            ),
            Message(
                role="user",
                content=f"{step.description}{context_str}"
            )
        ]
        
        try:
            response = await self.llm.generate(messages)
            return StepResult(
                step=step,
                success=True,
                output=response.content
            )
        except Exception as e:
            return StepResult(
                step=step,
                success=False,
                error=str(e)
            )
    
    def _substitute_references(
        self,
        inputs: dict[str, Any],
        previous_outputs: dict[int, Any]
    ) -> dict[str, Any]:
        result = {}
        for key, value in inputs.items():
            if isinstance(value, str) and value.startswith("$step_"):
                try:
                    ref = value[1:]
                    parts = ref.split(".", 1)
                    step_ref = parts[0]
                    step_idx = int(step_ref.split("_")[1])
                    
                    if step_idx in previous_outputs:
                        output = previous_outputs[step_idx]
                        if len(parts) > 1 and isinstance(output, dict):
                            result[key] = output.get(parts[1], value)
                        else:
                            result[key] = output
                    else:
                        result[key] = value
                except Exception:
                    result[key] = value
            else:
                result[key] = value
        
        return result
    
    def _summarize_output(self, output: Any, max_len: int = 500) -> str:
        if output is None:
            return "None"
        
        if isinstance(output, str):
            return output[:max_len] + ("..." if len(output) > max_len else "")
        
        if isinstance(output, dict):
            if "result" in output:
                return self._summarize_output(output["result"], max_len)
            return str(output)[:max_len]
        
        return str(output)[:max_len]
    
    async def _generate_final_output(
        self,
        plan: ExecutionPlan,
        step_results: list[StepResult],
        step_outputs: dict[int, Any],
        context: Optional[dict[str, Any]] = None
    ) -> Any:
        if len(step_results) == 1:
            return step_results[0].output
        
        results_summary = []
        for i, result in enumerate(step_results):
            if result.success:
                results_summary.append(f"Step {i+1} ({result.step.description}): SUCCESS\n{self._summarize_output(result.output)}")
            else:
                results_summary.append(f"Step {i+1} ({result.step.description}): FAILED - {result.error}")
        
        synthesis_prompt = f"""The user asked: "{plan.request}"

I executed {len(step_results)} steps:
{chr(10).join(results_summary)}

Provide a clear, helpful summary of the results for the user."""

        messages = [
            Message(role="system", content="Summarize task execution results clearly and helpfully."),
            Message(role="user", content=synthesis_prompt)
        ]
        
        try:
            response = await self.llm.generate(messages, max_tokens=1000)
            return response.content
        except Exception as e:
            logger.error(f"Failed to generate summary: {e}")
            return step_outputs