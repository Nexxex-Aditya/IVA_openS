from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from iva.agents.base import Agent, AgentResult, AgentType, Task
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

class CodingAgent(Agent):
    
    name = "coding"
    description = "Writes, debugs, and reviews code in various languages"
    agent_type = AgentType.CODING
    skills = ["code_executor", "file_ops"]
    
    system_prompt = """You are a Coding Agent specialized in software development.

Your capabilities:
- Write code in Python, JavaScript, TypeScript, and other languages
- Debug and fix code issues
- Review code for improvements
- Refactor and optimize code
- Explain code and concepts

When writing code:
1. Understand the requirements fully
2. Plan the structure and approach
3. Write clean, well-documented code
4. Include error handling
5. Test or validate the solution

Always:
- Use best practices
- Add comments where helpful
- Handle edge cases
- Consider security implications"""

    async def process(self, task: Task) -> AgentResult:
        actions = []
        
        analysis = await self.think(
            f"Analyze this coding task: {task.description}\n"
            "What type of task is it? (write code, debug, review, explain)"
        )
        actions.append("Analyzed coding task")
        
        if task.files:
            actions.append(f"Working with files: {task.files}")
        
        if task.context and task.context.get("code"):
            prompt = f"""Task: {task.description}

Existing code:
```
{task.context.get('code')}
```

Provide the solution or improved code."""
        else:
            prompt = f"""Task: {task.description}

Provide the complete code solution. Include:
1. The code
2. Brief explanation
3. Usage example if applicable"""
        
        result = await self.think(prompt)
        actions.append("Generated code solution")
        
        registry = get_registry()
        code_skill = registry.get("code_executor")
        
        if code_skill and "```python" in result:
            import re
            code_match = re.search(r'```python\n(.*?)```', result, re.DOTALL)
            if code_match:
                code = code_match.group(1)
                try:
                    actions.append("Code ready for execution")
                except Exception as e:
                    actions.append(f"Code execution note: {e}")
        
        return AgentResult(
            success=True,
            content=result,
            actions_taken=actions
        )