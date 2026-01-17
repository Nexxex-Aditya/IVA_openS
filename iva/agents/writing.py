from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from iva.agents.base import Agent, AgentResult, AgentType, Task

logger = logging.getLogger(__name__)

class WritingAgent(Agent):
    
    name = "writing"
    description = "Creates and edits written content - documents, emails, reports"
    agent_type = AgentType.WRITING
    skills = ["file_ops", "email"]
    
    system_prompt = """You are a Writing Agent specialized in content creation.

Your capabilities:
- Write professional documents
- Compose emails
- Create reports and summaries
- Edit and proofread content
- Adapt tone and style for different audiences

When writing:
1. Understand the purpose and audience
2. Structure content logically
3. Use clear, engaging language
4. Proofread for errors
5. Format appropriately

Writing principles:
- Be clear and concise
- Use active voice when possible
- Organize with headings and sections
- Match tone to context (formal, casual, technical)"""

    async def process(self, task: Task) -> AgentResult:
        actions_taken = []
        
        analysis = await self.think(
            f"Analyze this writing task: {task.description}\n"
            "What type of content is needed? What's the target audience? What tone should be used?"
        )
        actions_taken.append("Analyzed writing requirements")
        
        content_type = "document"
        if "email" in task.description.lower():
            content_type = "email"
        elif "report" in task.description.lower():
            content_type = "report"
        elif "summary" in task.description.lower():
            content_type = "summary"
        
        actions_taken.append(f"Creating {content_type}")
        
        prompt = f"""Create {content_type} based on this request:

{task.description}

Additional context: {task.context if task.context else 'None provided'}

Provide well-formatted, professional content."""

        content = await self.think(prompt)
        actions_taken.append(f"Generated {content_type}")
        
        return AgentResult(
            success=True,
            content=content,
            data={"content_type": content_type},
            actions_taken=actions_taken
        )