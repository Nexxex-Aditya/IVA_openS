from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

class ActionType(Enum):
    
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    MOVE = "move"
    DRAG = "drag"
    SCROLL = "scroll"
    
    TYPE = "type"
    PRESS = "press"
    HOTKEY = "hotkey"
    
    SCREENSHOT = "screenshot"
    
    WAIT = "wait"
    
    FIND_AND_CLICK = "find_and_click"

@dataclass
class Action:
    
    action_type: ActionType
    params: Dict[str, Any] = field(default_factory=dict)
    description: str = ""
    requires_confirmation: bool = False
    
    @classmethod
    def click(cls, x: int, y: int, description: str = "") -> "Action":
        return cls(
            action_type=ActionType.CLICK,
            params={"x": x, "y": y},
            description=description
        )
    
    @classmethod
    def double_click(cls, x: int, y: int, description: str = "") -> "Action":
        return cls(
            action_type=ActionType.DOUBLE_CLICK,
            params={"x": x, "y": y},
            description=description
        )
    
    @classmethod
    def right_click(cls, x: int, y: int, description: str = "") -> "Action":
        return cls(
            action_type=ActionType.RIGHT_CLICK,
            params={"x": x, "y": y},
            description=description
        )
    
    @classmethod
    def type_text(cls, text: str, description: str = "") -> "Action":
        return cls(
            action_type=ActionType.TYPE,
            params={"text": text},
            description=description
        )
    
    @classmethod
    def press(cls, key: str, description: str = "") -> "Action":
        return cls(
            action_type=ActionType.PRESS,
            params={"key": key},
            description=description
        )
    
    @classmethod
    def hotkey(cls, *keys: str, description: str = "") -> "Action":
        return cls(
            action_type=ActionType.HOTKEY,
            params={"keys": list(keys)},
            description=description
        )
    
    @classmethod
    def scroll(cls, amount: int, x: Optional[int] = None, y: Optional[int] = None) -> "Action":
        return cls(
            action_type=ActionType.SCROLL,
            params={"clicks": amount, "x": x, "y": y}
        )
    
    @classmethod
    def screenshot(cls) -> "Action":
        return cls(action_type=ActionType.SCREENSHOT)
    
    @classmethod
    def wait(cls, seconds: float) -> "Action":
        return cls(
            action_type=ActionType.WAIT,
            params={"seconds": seconds}
        )
    
    @classmethod
    def find_and_click(cls, element_description: str) -> "Action":
        return cls(
            action_type=ActionType.FIND_AND_CLICK,
            params={"element": element_description},
            requires_confirmation=True
        )
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type.value,
            "params": self.params,
            "description": self.description,
            "requires_confirmation": self.requires_confirmation
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Action":
        return cls(
            action_type=ActionType(data["action_type"]),
            params=data.get("params", {}),
            description=data.get("description", ""),
            requires_confirmation=data.get("requires_confirmation", False)
        )

@dataclass
class ActionPlan:
    
    actions: List[Action]
    goal: str
    estimated_duration: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "actions": [a.to_dict() for a in self.actions],
            "goal": self.goal,
            "estimated_duration": self.estimated_duration
        }

def parse_action_from_llm(llm_output: str) -> Optional[Action]:
    import re
    
    pattern = r"ACTION:\s*(\w+)\((.*?)\)"
    match = re.search(pattern, llm_output, re.IGNORECASE)
    
    if not match:
        return None
    
    action_name = match.group(1).lower()
    params_str = match.group(2)
    
    params = {}
    if params_str:
        param_pattern = r'(\w+)=(["\']?)([^,"\')]+)\2'
        for param_match in re.finditer(param_pattern, params_str):
            key = param_match.group(1)
            value = param_match.group(3)
            try:
                value = int(value)
            except ValueError:
                try:
                    value = float(value)
                except ValueError:
                    pass
            params[key] = value
    
    action_map = {
        "click": ActionType.CLICK,
        "double_click": ActionType.DOUBLE_CLICK,
        "doubleclick": ActionType.DOUBLE_CLICK,
        "right_click": ActionType.RIGHT_CLICK,
        "rightclick": ActionType.RIGHT_CLICK,
        "type": ActionType.TYPE,
        "press": ActionType.PRESS,
        "hotkey": ActionType.HOTKEY,
        "scroll": ActionType.SCROLL,
        "screenshot": ActionType.SCREENSHOT,
        "wait": ActionType.WAIT,
        "move": ActionType.MOVE,
    }
    
    if action_name not in action_map:
        return None
    
    return Action(
        action_type=action_map[action_name],
        params=params
    )