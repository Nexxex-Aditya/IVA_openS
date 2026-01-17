from __future__ import annotations

import asyncio
import base64
import io
import logging
import platform
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple, List

logger = logging.getLogger(__name__)

_pyautogui = None
_mss = None
_PIL = None

def _get_pyautogui():
    global _pyautogui
    if _pyautogui is None:
        try:
            import pyautogui
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.1
            _pyautogui = pyautogui
        except ImportError:
            raise ImportError("pyautogui not installed. Run: pip install pyautogui")
    return _pyautogui

def _get_mss():
    global _mss
    if _mss is None:
        try:
            import mss
            _mss = mss
        except ImportError:
            raise ImportError("mss not installed. Run: pip install mss")
    return _mss

def _get_pil():
    global _PIL
    if _PIL is None:
        try:
            from PIL import Image
            _PIL = Image
        except ImportError:
            raise ImportError("Pillow not installed. Run: pip install pillow")
    return _PIL

class MouseButton(Enum):
    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"

@dataclass
class ScreenInfo:
    width: int
    height: int
    monitors: int

@dataclass
class Box:
    x: int
    y: int
    width: int
    height: int
    
    @property
    def center(self) -> Tuple[int, int]:
        return (self.x + self.width // 2, self.y + self.height // 2)

class ComputerController:
    
    def __init__(
        self,
        safe_mode: bool = True,
        require_confirmation: bool = False,
        screenshot_dir: Optional[Path] = None
    ):
        self.safe_mode = safe_mode
        self.require_confirmation = require_confirmation
        self.screenshot_dir = screenshot_dir or Path("data/screenshots")
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        
        self._last_screenshot: Optional[bytes] = None
        self._action_history: List[dict] = []
    
    def get_screen_info(self) -> ScreenInfo:
        pyautogui = _get_pyautogui()
        size = pyautogui.size()
        
        mss = _get_mss()
        with mss.mss() as sct:
            monitors = len(sct.monitors) - 1
        
        return ScreenInfo(
            width=size.width,
            height=size.height,
            monitors=monitors
        )
    
    def screenshot(
        self,
        region: Optional[Tuple[int, int, int, int]] = None,
        save: bool = False
    ) -> bytes:
        mss = _get_mss()
        Image = _get_pil()
        
        with mss.mss() as sct:
            if region:
                monitor = {
                    "left": region[0],
                    "top": region[1],
                    "width": region[2],
                    "height": region[3]
                }
            else:
                monitor = sct.monitors[0]
            
            screenshot = sct.grab(monitor)
            
            img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
            
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            png_bytes = buffer.getvalue()
            
            self._last_screenshot = png_bytes
            
            if save:
                filename = f"screenshot_{int(time.time())}.png"
                filepath = self.screenshot_dir / filename
                with open(filepath, "wb") as f:
                    f.write(png_bytes)
                logger.info(f"Screenshot saved: {filepath}")
            
            return png_bytes
    
    def screenshot_base64(self, region: Optional[Tuple[int, int, int, int]] = None) -> str:
        png_bytes = self.screenshot(region)
        return base64.b64encode(png_bytes).decode("utf-8")
    
    def move_mouse(self, x: int, y: int, duration: float = 0.2):
        if self.safe_mode:
            self._check_bounds(x, y)
        
        pyautogui = _get_pyautogui()
        pyautogui.moveTo(x, y, duration=duration)
        
        self._log_action("move", {"x": x, "y": y})
    
    def click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: MouseButton = MouseButton.LEFT,
        clicks: int = 1
    ):
        pyautogui = _get_pyautogui()
        
        if x is not None and y is not None:
            if self.safe_mode:
                self._check_bounds(x, y)
            pyautogui.click(x, y, clicks=clicks, button=button.value)
        else:
            pyautogui.click(clicks=clicks, button=button.value)
        
        self._log_action("click", {"x": x, "y": y, "button": button.value, "clicks": clicks})
    
    def double_click(self, x: Optional[int] = None, y: Optional[int] = None):
        self.click(x, y, clicks=2)
    
    def right_click(self, x: Optional[int] = None, y: Optional[int] = None):
        self.click(x, y, button=MouseButton.RIGHT)
    
    def type_text(self, text: str, interval: float = 0.02):
        pyautogui = _get_pyautogui()
        pyautogui.typewrite(text, interval=interval)
        
        self._log_action("type", {"text": text[:50] + "..." if len(text) > 50 else text})
    
    def press_key(self, key: str):
        pyautogui = _get_pyautogui()
        pyautogui.press(key)
        
        self._log_action("press", {"key": key})
    
    def hotkey(self, *keys: str):
        pyautogui = _get_pyautogui()
        pyautogui.hotkey(*keys)
        
        self._log_action("hotkey", {"keys": list(keys)})
    
    def scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None):
        pyautogui = _get_pyautogui()
        pyautogui.scroll(clicks, x, y)
        
        self._log_action("scroll", {"clicks": clicks, "x": x, "y": y})
    
    def drag(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration: float = 0.5
    ):
        if self.safe_mode:
            self._check_bounds(start_x, start_y)
            self._check_bounds(end_x, end_y)
        
        pyautogui = _get_pyautogui()
        pyautogui.moveTo(start_x, start_y)
        pyautogui.drag(end_x - start_x, end_y - start_y, duration=duration)
        
        self._log_action("drag", {
            "start": (start_x, start_y),
            "end": (end_x, end_y)
        })
    
    def get_mouse_position(self) -> Tuple[int, int]:
        pyautogui = _get_pyautogui()
        pos = pyautogui.position()
        return (pos.x, pos.y)
    
    def wait(self, seconds: float):
        time.sleep(seconds)
    
    def _check_bounds(self, x: int, y: int):
        screen = self.get_screen_info()
        if not (0 <= x <= screen.width and 0 <= y <= screen.height):
            raise ValueError(f"Coordinates ({x}, {y}) out of bounds ({screen.width}x{screen.height})")
    
    def _log_action(self, action_type: str, params: dict):
        entry = {
            "action": action_type,
            "params": params,
            "timestamp": time.time()
        }
        self._action_history.append(entry)
        logger.debug(f"Computer action: {action_type} {params}")
    
    def get_action_history(self) -> List[dict]:
        return self._action_history.copy()
    
    def clear_action_history(self):
        self._action_history.clear()

_controller: Optional[ComputerController] = None

def get_computer_controller() -> ComputerController:
    global _controller
    if _controller is None:
        _controller = ComputerController()
    return _controller