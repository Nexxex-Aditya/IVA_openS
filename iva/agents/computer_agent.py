from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from iva.agents.base import Agent, AgentResult, AgentType, Task
from iva.agents.computer.controller import get_computer_controller
from iva.agents.computer.actions import Action, ActionType, parse_action_from_llm
from iva.agents.computer.safety import get_computer_safety

logger = logging.getLogger(__name__)

class ComputerAgent(Agent):
    
    name = "computer"
    description = "Controls the computer - clicks, types, takes screenshots, automates tasks"
    agent_type = AgentType.COMPUTER
    skills = ["computer_controller", "vision"]
    
    system_prompt = """You are a Computer Agent capable of controlling the desktop.

Your capabilities:
- Take screenshots to see what's on screen
- Move and click the mouse
- Type text
- Use keyboard shortcuts
- Scroll and drag

When automating a task:
1. First, take a screenshot to see the current state
2. Identify UI elements needed
3. Plan the sequence of actions
4. Execute step by step
5. Verify each action succeeded

Output actions in this format:
ACTION: screenshot()
ACTION: click(x=100, y=200)
ACTION: type(text="Hello")
ACTION: press(key="enter")
ACTION: hotkey(keys=["ctrl", "c"])

Always verify actions before executing potentially destructive operations.
Be precise with coordinates and cautious with actions."""

    async def process(self, task: Task) -> AgentResult:
        actions_taken = []
        controller = get_computer_controller()
        safety = get_computer_safety()
        
        try:
            actions_taken.append("Taking screenshot")
            screenshot_b64 = controller.screenshot_base64()
            
            screen_description = "Screen captured"
            try:
                from iva.vision.analyzer import get_vision_analyzer
                analyzer = get_vision_analyzer()
                if await analyzer.is_available():
                    screen_description = await analyzer.describe_screen(screenshot_b64)
                    actions_taken.append(f"Analyzed screen: {screen_description[:100]}...")
            except Exception as e:
                logger.warning(f"Vision analysis not available: {e}")
            
            plan = await self.think(
                f"Task: {task.description}\n\n"
                f"Current screen state: {screen_description}\n\n"
                f"Plan the sequence of actions needed. Use these action formats:\n"
                f"ACTION: click(x=100, y=200)\n"
                f"ACTION: type(text='...')\n"
                f"ACTION: press(key='enter')\n"
                f"ACTION: hotkey(keys=['ctrl', 'c'])\n\n"
                f"Provide the complete plan with actions."
            )
            actions_taken.append("Created automation plan")
            
            executed_count = 0
            lines = plan.split('\n')
            
            for line in lines:
                if 'ACTION:' in line:
                    action = parse_action_from_llm(line)
                    if action:
                        safety_result = safety.check_action(action)
                        if not safety_result.allowed:
                            actions_taken.append(f"Blocked: {safety_result.reason}")
                            continue
                        
                        if safety_result.requires_confirmation and task.requires_confirmation:
                            actions_taken.append(f"Needs confirmation: {action.action_type.value}")
                            continue
                        
                        await self._execute_action(action, controller)
                        executed_count += 1
                        actions_taken.append(f"Executed: {action.action_type.value}")
            
            final_screenshot = controller.screenshot_base64()
            
            return AgentResult(
                success=True,
                content=f"Completed automation task. Executed {executed_count} actions.\n\n{plan}",
                data={"final_screenshot": final_screenshot},
                actions_taken=actions_taken
            )
            
        except Exception as e:
            logger.error(f"Computer automation failed: {e}")
            return AgentResult(
                success=False,
                content="",
                error=str(e),
                actions_taken=actions_taken
            )
    
    async def _execute_action(self, action: Action, controller):
        params = action.params
        
        if action.action_type == ActionType.CLICK:
            controller.click(params.get("x"), params.get("y"))
        
        elif action.action_type == ActionType.DOUBLE_CLICK:
            controller.double_click(params.get("x"), params.get("y"))
        
        elif action.action_type == ActionType.RIGHT_CLICK:
            controller.right_click(params.get("x"), params.get("y"))
        
        elif action.action_type == ActionType.TYPE:
            controller.type_text(params.get("text", ""))
        
        elif action.action_type == ActionType.PRESS:
            controller.press_key(params.get("key", ""))
        
        elif action.action_type == ActionType.HOTKEY:
            keys = params.get("keys", [])
            if keys:
                controller.hotkey(*keys)
        
        elif action.action_type == ActionType.SCROLL:
            controller.scroll(
                params.get("clicks", 0),
                params.get("x"),
                params.get("y")
            )
        
        elif action.action_type == ActionType.WAIT:
            controller.wait(params.get("seconds", 1))
        
        elif action.action_type == ActionType.SCREENSHOT:
            controller.screenshot(save=True)