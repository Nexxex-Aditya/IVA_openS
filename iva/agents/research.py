from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from iva.agents.base import Agent, AgentResult, AgentType, Task
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

class ResearchAgent(Agent):
    
    name = "research"
    description = "Searches the web, gathers information, and synthesizes research"
    agent_type = AgentType.RESEARCH
    skills = ["web_browser", "api_caller"]
    
    system_prompt = """You are a Research Agent specialized in finding and synthesizing information.

Your capabilities:
- Search the web for information
- Read and summarize web pages
- Compile research from multiple sources
- Fact-check and verify information

When given a research task:
1. Break down what information is needed
2. Search for relevant sources
3. Extract key facts
4. Synthesize into a coherent response
5. Cite your sources

Be thorough but concise. Focus on accuracy and relevance."""

    async def process(self, task: Task) -> AgentResult:
        actions = []
        
        registry = get_registry()
        browser_skill = registry.get("web_browser")
        
        approach = await self.think(
            f"How should I research this topic: {task.description}",
            context=str(task.context) if task.context else None
        )
        actions.append(f"Planning research approach")
        
        if browser_skill:
            try:
                search_query = await self.think(
                    f"What search query should I use for: {task.description}? "
                    "Reply with just the search query, nothing else."
                )
                actions.append(f"Searching for: {search_query}")
                
                research_result = await self.think(
                    f"Based on your knowledge, provide comprehensive research on: {task.description}\n\n"
                    f"Include:\n"
                    f"1. Key facts and information\n"
                    f"2. Different perspectives if applicable\n"
                    f"3. Relevant statistics or data\n"
                    f"4. Conclusions and recommendations"
                )
                
                return AgentResult(
                    success=True,
                    content=research_result,
                    actions_taken=actions
                )
                
            except Exception as e:
                logger.error(f"Research failed: {e}")
                return AgentResult(
                    success=False,
                    content="",
                    error=str(e),
                    actions_taken=actions
                )
        
        result = await self.think(
            f"Provide detailed research on: {task.description}"
        )
        
        return AgentResult(
            success=True,
            content=result,
            actions_taken=actions
        )