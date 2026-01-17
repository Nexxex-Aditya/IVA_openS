from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Type

from iva.agents.base import Agent, AgentResult, AgentType, Task
from iva.llm.base import Message
from iva.llm.registry import get_llm

logger = logging.getLogger(__name__)

@dataclass
class AgentSelection:
    primary_agent: Agent
    supporting_agents: List[Agent]
    reasoning: str

class AgentOrchestrator:
    
    SELECTION_PROMPT = """You are an AI orchestrator. Given a user request, determine which specialized agent should handle it.

Available agents:
{agents_info}

User request: {request}

Respond with JSON:
{{
    "primary_agent": "agent_name",
    "supporting_agents": ["agent_name1", "agent_name2"],
    "reasoning": "why these agents were selected"
}}

Select the most appropriate agent. Use supporting agents only if the task requires multiple expertise areas."""

    def __init__(self):
        self._agents: Dict[str, Agent] = {}
        self._llm = get_llm()
        self._register_default_agents()
    
    def _register_default_agents(self):
        from iva.agents.research import ResearchAgent
        from iva.agents.coding import CodingAgent
        from iva.agents.computer_agent import ComputerAgent
        from iva.agents.writing import WritingAgent
        from iva.agents.analysis import AnalysisAgent
        
        self.register(ResearchAgent())
        self.register(CodingAgent())
        self.register(ComputerAgent())
        self.register(WritingAgent())
        self.register(AnalysisAgent())
    
    def register(self, agent: Agent):
        self._agents[agent.name] = agent
        logger.info(f"Registered agent: {agent.name}")
    
    def unregister(self, name: str):
        if name in self._agents:
            del self._agents[name]
    
    def get_agent(self, name: str) -> Optional[Agent]:
        return self._agents.get(name)
    
    def list_agents(self) -> List[Dict[str, Any]]:
        return [agent.get_info() for agent in self._agents.values()]
    
    async def select_agent(self, request: str) -> AgentSelection:
        agents_info = "\n".join([
            f"- {name}: {agent.description} (skills: {', '.join(agent.skills)})"
            for name, agent in self._agents.items()
        ])
        
        prompt = self.SELECTION_PROMPT.format(
            agents_info=agents_info,
            request=request
        )
        
        response = await self._llm.generate([
            Message(role="user", content=prompt)
        ])
        
        import json
        import re
        
        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                
                primary_name = data.get("primary_agent", "general")
                primary = self._agents.get(primary_name) or list(self._agents.values())[0]
                
                supporting = [
                    self._agents[name] 
                    for name in data.get("supporting_agents", [])
                    if name in self._agents
                ]
                
                return AgentSelection(
                    primary_agent=primary,
                    supporting_agents=supporting,
                    reasoning=data.get("reasoning", "")
                )
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to parse agent selection: {e}")
        
        return AgentSelection(
            primary_agent=list(self._agents.values())[0],
            supporting_agents=[],
            reasoning="Default selection"
        )
    
    async def process(
        self,
        request: str,
        context: Optional[Dict[str, Any]] = None,
        files: Optional[List[str]] = None
    ) -> AgentResult:
        selection = await self.select_agent(request)
        
        logger.info(f"Selected agent: {selection.primary_agent.name}")
        if selection.supporting_agents:
            logger.info(f"Supporting agents: {[a.name for a in selection.supporting_agents]}")
        
        task = Task(
            description=request,
            context=context,
            files=files
        )
        
        result = await selection.primary_agent.process(task)
        
        if selection.supporting_agents and result.success:
            for agent in selection.supporting_agents:
                enhancement_task = Task(
                    description=f"Enhance/review this result: {result.content}",
                    context={"original_request": request, "primary_result": result.to_dict()}
                )
                
                try:
                    enhancement = await agent.process(enhancement_task)
                    if enhancement.success:
                        result.content += f"\n\n[{agent.name} adds]: {enhancement.content}"
                        result.actions_taken.extend(enhancement.actions_taken)
                except Exception as e:
                    logger.warning(f"Supporting agent {agent.name} failed: {e}")
        
        return result
    
    async def collaborate(
        self,
        request: str,
        agent_names: List[str],
        context: Optional[Dict[str, Any]] = None
    ) -> AgentResult:
        results = []
        
        for name in agent_names:
            agent = self._agents.get(name)
            if not agent:
                continue
            
            task = Task(description=request, context=context)
            
            try:
                result = await agent.process(task)
                results.append((name, result))
            except Exception as e:
                logger.error(f"Agent {name} failed: {e}")
                results.append((name, AgentResult(
                    success=False,
                    content="",
                    error=str(e)
                )))
        
        combined_content = "\n\n".join([
            f"**{name}**: {r.content}"
            for name, r in results
            if r.success
        ])
        
        all_actions = []
        for _, r in results:
            all_actions.extend(r.actions_taken)
        
        return AgentResult(
            success=any(r.success for _, r in results),
            content=combined_content,
            actions_taken=all_actions
        )

_orchestrator: Optional[AgentOrchestrator] = None

def get_orchestrator() -> AgentOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AgentOrchestrator()
    return _orchestrator