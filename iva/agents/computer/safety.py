from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import List, Optional, Set

from iva.agents.computer.actions import Action, ActionType

logger = logging.getLogger(__name__)

@dataclass
class SafetyResult:
    allowed: bool
    reason: Optional[str] = None
    requires_confirmation: bool = False

class ComputerSafety:
    
    DANGEROUS_HOTKEYS: Set[tuple] = {
        ("alt", "f4"),
        ("ctrl", "alt", "delete"),
        ("ctrl", "shift", "esc"),
        ("win", "r"),
        ("ctrl", "w"),
        ("ctrl", "q"),
    }
    
    SENSITIVE_PATTERNS = [
        r"password",
        r"passwd",
        r"secret",
        r"api.?key",
        r"token",
        r"credit.?card",
        r"\b\d{16}\b",
        r"\b\d{3}-\d{2}-\d{4}\b",
    ]
    
    RESTRICTED_AREAS = [
    ]
    
    def __init__(
        self,
        allow_dangerous_hotkeys: bool = False,
        allow_sensitive_typing: bool = False,
        screen_width: int = 1920,
        screen_height: int = 1080
    ):
        self.allow_dangerous_hotkeys = allow_dangerous_hotkeys
        self.allow_sensitive_typing = allow_sensitive_typing
        self.screen_width = screen_width
        self.screen_height = screen_height
        
        self._sensitive_regex = [
            re.compile(p, re.IGNORECASE) for p in self.SENSITIVE_PATTERNS
        ]
    
    def check_action(self, action: Action) -> SafetyResult:
        if action.action_type == ActionType.HOTKEY:
            return self._check_hotkey(action)
        elif action.action_type == ActionType.TYPE:
            return self._check_typing(action)
        elif action.action_type in (ActionType.CLICK, ActionType.DOUBLE_CLICK, ActionType.RIGHT_CLICK):
            return self._check_click(action)
        
        return SafetyResult(allowed=True)
    
    def check_actions(self, actions: List[Action]) -> List[SafetyResult]:
        return [self.check_action(a) for a in actions]
    
    def _check_hotkey(self, action: Action) -> SafetyResult:
        keys = tuple(k.lower() for k in action.params.get("keys", []))
        
        if keys in self.DANGEROUS_HOTKEYS:
            if not self.allow_dangerous_hotkeys:
                return SafetyResult(
                    allowed=False,
                    reason=f"Dangerous hotkey blocked: {'+'.join(keys)}"
                )
            else:
                return SafetyResult(
                    allowed=True,
                    requires_confirmation=True,
                    reason=f"Dangerous hotkey requires confirmation: {'+'.join(keys)}"
                )
        
        return SafetyResult(allowed=True)
    
    def _check_typing(self, action: Action) -> SafetyResult:
        text = action.params.get("text", "")
        
        for regex in self._sensitive_regex:
            if regex.search(text):
                if not self.allow_sensitive_typing:
                    return SafetyResult(
                        allowed=False,
                        reason="Potentially sensitive text blocked"
                    )
                else:
                    return SafetyResult(
                        allowed=True,
                        requires_confirmation=True,
                        reason="Typing sensitive text requires confirmation"
                    )
        
        return SafetyResult(allowed=True)
    
    def _check_click(self, action: Action) -> SafetyResult:
        x = action.params.get("x", 0)
        y = action.params.get("y", 0)
        
        if y > self.screen_height - 50:
            return SafetyResult(
                allowed=True,
                requires_confirmation=True,
                reason="Clicking near taskbar - confirm action"
            )
        
        return SafetyResult(allowed=True)

_safety: Optional[ComputerSafety] = None

def get_computer_safety() -> ComputerSafety:
    global _safety
    if _safety is None:
        _safety = ComputerSafety()
    return _safety