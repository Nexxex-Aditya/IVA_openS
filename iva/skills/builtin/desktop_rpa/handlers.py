from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import time
from datetime import datetime
from typing import Any, Optional

logger = logging.getLogger(__name__)

try:
    import pyautogui
    pyautogui.PAUSE = 0.5
    pyautogui.FAILSAFE = True
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False
    logger.warning("pyautogui not available - install with: pip install pyautogui")

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

async def rpa_action(
    action: str,
    x: Optional[int] = None,
    y: Optional[int] = None,
    text: Optional[str] = None,
    key: Optional[str] = None,
    keys: Optional[list[str]] = None,
    window_title: Optional[str] = None,
    app_path: Optional[str] = None,
    delay: float = 0.5,
    **kwargs
) -> dict[str, Any]:
    if not PYAUTOGUI_AVAILABLE:
        return {
            "success": False,
            "error": "pyautogui is required. Install with: pip install pyautogui"
        }
    
    if delay > 0:
        await asyncio.sleep(delay)
    
    try:
        if action == "click":
            return await click(x, y)
        elif action == "double_click":
            return await double_click(x, y)
        elif action == "right_click":
            return await right_click(x, y)
        elif action == "type_text":
            return await type_text(text)
        elif action == "press_key":
            return await press_key(key)
        elif action == "hotkey":
            return await hotkey(keys)
        elif action == "screenshot":
            return await screenshot()
        elif action == "find_text":
            return await find_text_on_screen(text)
        elif action == "move_mouse":
            return await move_mouse(x, y)
        elif action == "scroll":
            return await scroll(kwargs.get("amount", 3))
        elif action == "get_window":
            return await get_window_info(window_title)
        elif action == "focus_window":
            return await focus_window(window_title)
        elif action == "list_windows":
            return await list_windows()
        elif action == "open_app":
            return await open_application(app_path)
        elif action == "close_app":
            return await close_application(window_title)
        else:
            return {"success": False, "error": f"Unknown action: {action}"}
            
    except Exception as e:
        logger.exception(f"RPA action failed: {action}")
        return {"success": False, "error": str(e)}

async def click(x: int, y: int) -> dict[str, Any]:
    if x is None or y is None:
        return {"success": False, "error": "Coordinates (x, y) required"}
    
    pyautogui.click(x, y)
    return {
        "success": True,
        "action": "click",
        "position": {"x": x, "y": y}
    }

async def double_click(x: int, y: int) -> dict[str, Any]:
    if x is None or y is None:
        return {"success": False, "error": "Coordinates (x, y) required"}
    
    pyautogui.doubleClick(x, y)
    return {
        "success": True,
        "action": "double_click",
        "position": {"x": x, "y": y}
    }

async def right_click(x: int, y: int) -> dict[str, Any]:
    if x is None or y is None:
        return {"success": False, "error": "Coordinates (x, y) required"}
    
    pyautogui.rightClick(x, y)
    return {
        "success": True,
        "action": "right_click",
        "position": {"x": x, "y": y}
    }

async def type_text(text: str) -> dict[str, Any]:
    if not text:
        return {"success": False, "error": "No text provided"}
    
    pyautogui.write(text, interval=0.05)
    return {
        "success": True,
        "action": "type_text",
        "text": text,
        "length": len(text)
    }

async def press_key(key: str) -> dict[str, Any]:
    if not key:
        return {"success": False, "error": "No key specified"}
    
    key_map = {
        "enter": "return",
        "esc": "escape",
        "del": "delete",
        "ins": "insert",
    }
    key = key_map.get(key.lower(), key.lower())
    
    pyautogui.press(key)
    return {
        "success": True,
        "action": "press_key",
        "key": key
    }

async def hotkey(keys: list[str]) -> dict[str, Any]:
    if not keys or len(keys) < 2:
        return {"success": False, "error": "At least 2 keys required for hotkey"}
    
    pyautogui.hotkey(*keys)
    return {
        "success": True,
        "action": "hotkey",
        "keys": keys
    }

async def screenshot(region: tuple = None) -> dict[str, Any]:
    screenshots_dir = "./data/screenshots"
    os.makedirs(screenshots_dir, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(screenshots_dir, f"screenshot_{timestamp}.png")
    
    if region:
        img = pyautogui.screenshot(region=region)
    else:
        img = pyautogui.screenshot()
    
    img.save(filepath)
    
    return {
        "success": True,
        "action": "screenshot",
        "screenshot_path": filepath,
        "size": {"width": img.width, "height": img.height}
    }

async def find_text_on_screen(text: str) -> dict[str, Any]:
    return {
        "success": False,
        "error": "Text recognition requires additional OCR setup (Tesseract)",
        "suggestion": "Use find_image with a reference image instead"
    }

async def move_mouse(x: int, y: int) -> dict[str, Any]:
    if x is None or y is None:
        return {"success": False, "error": "Coordinates (x, y) required"}
    
    pyautogui.moveTo(x, y, duration=0.3)
    return {
        "success": True,
        "action": "move_mouse",
        "position": {"x": x, "y": y}
    }

async def scroll(amount: int = 3, direction: str = "down") -> dict[str, Any]:
    clicks = -amount if direction == "down" else amount
    pyautogui.scroll(clicks)
    return {
        "success": True,
        "action": "scroll",
        "amount": amount,
        "direction": direction
    }

async def get_window_info(title: str = None) -> dict[str, Any]:
    try:
        if title:
            windows = pyautogui.getWindowsWithTitle(title)
            if not windows:
                return {"success": False, "error": f"Window '{title}' not found"}
            
            window = windows[0]
            return {
                "success": True,
                "window": {
                    "title": window.title,
                    "left": window.left,
                    "top": window.top,
                    "width": window.width,
                    "height": window.height,
                    "is_active": window.isActive,
                    "is_maximized": window.isMaximized,
                    "is_minimized": window.isMinimized
                }
            }
        else:
            window = pyautogui.getActiveWindow()
            if not window:
                return {"success": False, "error": "No active window"}
            
            return {
                "success": True,
                "window": {
                    "title": window.title,
                    "left": window.left,
                    "top": window.top,
                    "width": window.width,
                    "height": window.height
                }
            }
    except Exception as e:
        return {"success": False, "error": str(e)}

async def focus_window(title: str) -> dict[str, Any]:
    if not title:
        return {"success": False, "error": "Window title required"}
    
    try:
        windows = pyautogui.getWindowsWithTitle(title)
        if not windows:
            return {"success": False, "error": f"Window '{title}' not found"}
        
        window = windows[0]
        window.activate()
        
        return {
            "success": True,
            "action": "focus_window",
            "window_title": window.title
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

async def list_windows() -> dict[str, Any]:
    try:
        windows = pyautogui.getAllWindows()
        
        window_list = []
        for w in windows:
            if w.title:
                window_list.append({
                    "title": w.title,
                    "position": {"x": w.left, "y": w.top},
                    "size": {"width": w.width, "height": w.height}
                })
        
        return {
            "success": True,
            "window_count": len(window_list),
            "windows": window_list[:20]
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

async def open_application(app_path: str) -> dict[str, Any]:
    if not app_path:
        return {"success": False, "error": "Application path required"}
    
    try:
        common_apps = {
            "notepad": "notepad.exe",
            "calculator": "calc.exe",
            "excel": "excel.exe",
            "word": "winword.exe",
            "chrome": "chrome.exe",
            "firefox": "firefox.exe",
            "explorer": "explorer.exe",
        }
        
        if app_path.lower() in common_apps:
            app_path = common_apps[app_path.lower()]
        
        if os.name == 'nt':
            os.startfile(app_path)
        else:
            subprocess.Popen([app_path])
        
        await asyncio.sleep(1)
        
        return {
            "success": True,
            "action": "open_app",
            "application": app_path
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

async def close_application(window_title: str) -> dict[str, Any]:
    if not window_title:
        return {"success": False, "error": "Window title required"}
    
    try:
        windows = pyautogui.getWindowsWithTitle(window_title)
        if not windows:
            return {"success": False, "error": f"Window '{window_title}' not found"}
        
        window = windows[0]
        window.close()
        
        return {
            "success": True,
            "action": "close_app",
            "window_title": window_title
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

async def click_button(button_text: str) -> dict[str, Any]:
    return {
        "success": False,
        "error": "Button text recognition requires OCR setup",
        "suggestion": "Use click with coordinates or find_image instead"
    }

async def wait_for_window(title: str, timeout: int = 30) -> dict[str, Any]:
    start = time.time()
    
    while time.time() - start < timeout:
        try:
            windows = pyautogui.getWindowsWithTitle(title)
            if windows:
                return {
                    "success": True,
                    "window_title": windows[0].title,
                    "wait_time": time.time() - start
                }
        except:
            pass
        await asyncio.sleep(0.5)
    
    return {
        "success": False,
        "error": f"Window '{title}' did not appear within {timeout} seconds"
    }

async def execute_workflow(steps: list[dict]) -> dict[str, Any]:
    results = []
    
    for i, step in enumerate(steps):
        action = step.pop("action")
        result = await rpa_action(action, **step)
        result["step"] = i + 1
        results.append(result)
        
        if not result["success"]:
            return {
                "success": False,
                "failed_at_step": i + 1,
                "error": result.get("error"),
                "results": results
            }
    
    return {
        "success": True,
        "steps_completed": len(results),
        "results": results
    }