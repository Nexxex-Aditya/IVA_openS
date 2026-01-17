from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from iva.agents.base import Agent, AgentResult, AgentType, Task
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

class AnalysisAgent(Agent):
    
    name = "analysis"
    description = "Analyzes data, generates insights, creates visualizations"
    agent_type = AgentType.ANALYSIS
    skills = ["data_analysis", "database", "code_executor"]
    
    system_prompt = """You are an Analysis Agent specialized in data analysis.

Your capabilities:
- Analyze CSV, Excel, and JSON data
- Calculate statistics
- Find patterns and trends
- Generate insights
- Create data visualizations
- Query databases

When analyzing data:
1. Understand what insights are needed
2. Explore the data structure
3. Calculate relevant statistics
4. Identify patterns and anomalies
5. Present findings clearly

Always:
- Validate data before analysis
- Handle missing values appropriately
- Present results with context
- Include confidence levels when relevant"""

    async def process(self, task: Task) -> AgentResult:
        actions_taken = []
        
        if task.files:
            actions_taken.append(f"Working with files: {task.files}")
        
        plan = await self.think(
            f"Analyze this request: {task.description}\n"
            f"Files available: {task.files if task.files else 'None'}\n"
            f"What analysis steps are needed?"
        )
        actions_taken.append("Created analysis plan")
        
        registry = get_registry()
        data_skill = registry.get("data_analysis")
        
        if data_skill and task.files:
            actions_taken.append("Using data analysis skill")
        
        analysis_prompt = f"""Perform analysis based on this request:

{task.description}

Context: {task.context if task.context else 'No additional context'}

Provide:
1. Analysis methodology
2. Key findings
3. Statistics (if applicable)
4. Insights and recommendations
5. Suggested visualizations"""

        analysis = await self.think(analysis_prompt)
        actions_taken.append("Completed analysis")
        
        return AgentResult(
            success=True,
            content=analysis,
            data={"files_analyzed": task.files or []},
            actions_taken=actions_taken
        )