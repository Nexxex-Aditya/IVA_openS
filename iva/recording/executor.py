from __future__ import annotations

import asyncio
import logging
import time
from typing import List, Optional, Callable

from iva.recording.models import DetectedAction, InputEvent, InputEventType, RecordingSession

logger = logging.getLogger(__name__)

class MacroExecutor:
    
    def __init__(
        self,
        speed_multiplier: float = 1.0,
        delay_between_actions_ms: int = 100
    ):
        self.speed_multiplier = speed_multiplier
        self.delay_between_actions_ms = delay_between_actions_ms
        
        self._is_running = False
        self._is_paused = False
        self._should_stop = False
        self._controller = None
    
    def _get_controller(self):
        if self._controller is None:
            from iva.agents.computer.controller import get_computer_controller
            self._controller = get_computer_controller()
        return self._controller
    
    @property
    def is_running(self) -> bool:
        return self._is_running
    
    def pause(self):
        self._is_paused = True
        logger.info("Macro paused")
    
    def resume(self):
        self._is_paused = False
        logger.info("Macro resumed")
    
    def stop(self):
        self._should_stop = True
        logger.info("Macro stopped")
    
    async def execute_session(
        self,
        session: RecordingSession,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        use_browser: bool = False,
        browser_url: Optional[str] = None
    ) -> dict:
        events = session.events
        if not events:
            return {"success": False, "error": "No events to execute", "executed": 0}
        
        self._is_running = True
        self._is_paused = False
        self._should_stop = False
        
        executed_count = 0
        errors = []
        start_time = time.time()
        
        sorted_events = sorted(events, key=lambda e: e.timestamp)
        
        first_event_time = sorted_events[0].timestamp
        
        logger.info(f"Executing macro: {len(sorted_events)} events")
        
        try:
            if use_browser and browser_url:
                result = await self._execute_browser_macro(
                    sorted_events, first_event_time, browser_url, progress_callback
                )
                return result
            
            controller = self._get_controller()
            
            for i, event in enumerate(sorted_events):
                if self._should_stop:
                    break
                
                while self._is_paused:
                    await asyncio.sleep(0.1)
                    if self._should_stop:
                        break
                
                if self._should_stop:
                    break
                
                if i > 0:
                    original_delay = event.timestamp - sorted_events[i-1].timestamp
                    adjusted_delay = original_delay / self.speed_multiplier
                    actual_delay = max(adjusted_delay, self.delay_between_actions_ms / 1000)
                    await asyncio.sleep(actual_delay)
                
                try:
                    await self._execute_event(event, controller)
                    executed_count += 1
                    
                    if progress_callback:
                        progress_callback(i + 1, len(sorted_events), f"Executed: {event.event_type.value}")
                        
                except Exception as e:
                    error_msg = f"Event {i+1} failed: {str(e)}"
                    errors.append(error_msg)
                    logger.warning(error_msg)
            
        finally:
            self._is_running = False
        
        duration = time.time() - start_time
        return {
            "success": len(errors) == 0,
            "executed": executed_count,
            "total": len(sorted_events),
            "duration": duration,
            "errors": errors,
            "stopped": self._should_stop
        }
    
    async def execute_actions(
        self,
        actions: List[DetectedAction],
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> dict:
        self._is_running = True
        self._is_paused = False
        self._should_stop = False
        
        executed_count = 0
        errors = []
        start_time = time.time()
        
        controller = self._get_controller()
        
        try:
            for i, action in enumerate(actions):
                if self._should_stop:
                    break
                
                while self._is_paused:
                    await asyncio.sleep(0.1)
                    if self._should_stop:
                        break
                
                if self._should_stop:
                    break
                
                if i > 0:
                    await asyncio.sleep(self.delay_between_actions_ms / 1000)
                
                try:
                    await self._execute_detected_action(action, controller)
                    executed_count += 1
                    
                    if progress_callback:
                        progress_callback(i + 1, len(actions), action.description)
                        
                except Exception as e:
                    error_msg = f"Action {i+1} failed: {str(e)}"
                    errors.append(error_msg)
                    logger.warning(error_msg)
        
        finally:
            self._is_running = False
        
        duration = time.time() - start_time
        return {
            "success": len(errors) == 0,
            "executed": executed_count,
            "total": len(actions),
            "duration": duration,
            "errors": errors
        }
    
    async def _execute_event(self, event: InputEvent, controller):
        
        if event.event_type == InputEventType.MOUSE_CLICK:
            if event.x is not None and event.y is not None:
                controller.click(event.x, event.y)
                logger.debug(f"Clicked at ({event.x}, {event.y})")
        
        elif event.event_type == InputEventType.MOUSE_DOUBLE_CLICK:
            if event.x is not None and event.y is not None:
                controller.double_click(event.x, event.y)
                logger.debug(f"Double-clicked at ({event.x}, {event.y})")
        
        elif event.event_type == InputEventType.MOUSE_RIGHT_CLICK:
            if event.x is not None and event.y is not None:
                controller.right_click(event.x, event.y)
                logger.debug(f"Right-clicked at ({event.x}, {event.y})")
        
        elif event.event_type == InputEventType.MOUSE_SCROLL:
            if event.scroll_delta:
                controller.scroll(event.scroll_delta, event.x, event.y)
                logger.debug(f"Scrolled {event.scroll_delta} at ({event.x}, {event.y})")
        
        elif event.event_type == InputEventType.KEY_PRESS:
            if event.key:
                if len(event.key) == 1:
                    controller.type_text(event.key)
                else:
                    controller.press_key(event.key)
                logger.debug(f"Pressed key: {event.key}")
        
        elif event.event_type == InputEventType.MOUSE_MOVE:
            if event.x is not None and event.y is not None:
                controller.move_mouse(event.x, event.y)
    
    async def _execute_detected_action(self, action: DetectedAction, controller):
        
        if action.action_type == "click":
            if action.coordinates:
                x, y = action.coordinates
                controller.click(x, y)
        
        elif action.action_type == "double_click":
            if action.coordinates:
                x, y = action.coordinates
                controller.double_click(x, y)
        
        elif action.action_type == "right_click":
            if action.coordinates:
                x, y = action.coordinates
                controller.right_click(x, y)
        
        elif action.action_type == "type":
            if action.typed_text:
                controller.type_text(action.typed_text)
        
        elif action.action_type == "scroll":
            if action.coordinates and action.raw_event and action.raw_event.scroll_delta:
                x, y = action.coordinates
                controller.scroll(action.raw_event.scroll_delta, x, y)
        
        elif action.action_type == "press":
            if action.raw_event and action.raw_event.key:
                controller.press_key(action.raw_event.key)
    
    async def _execute_browser_macro(
        self,
        events: List[InputEvent],
        first_event_time: float,
        url: str,
        progress_callback: Optional[Callable] = None
    ) -> dict:
        try:
            from selenium import webdriver
            from selenium.webdriver.common.by import By
            from selenium.webdriver.common.action_chains import ActionChains
            from selenium.webdriver.chrome.options import Options
        except ImportError:
            return {
                "success": False,
                "error": "Selenium not installed. Run: pip install selenium",
                "executed": 0
            }
        
        options = Options()
        options.add_argument("--start-maximized")
        
        driver = None
        executed_count = 0
        errors = []
        
        try:
            driver = webdriver.Chrome(options=options)
            driver.get(url)
            
            await asyncio.sleep(2)
            
            actions = ActionChains(driver)
            
            for i, event in enumerate(events):
                if self._should_stop:
                    break
                
                while self._is_paused:
                    await asyncio.sleep(0.1)
                    if self._should_stop:
                        break
                
                if self._should_stop:
                    break
                
                if i > 0:
                    original_delay = event.timestamp - events[i-1].timestamp
                    adjusted_delay = original_delay / self.speed_multiplier
                    await asyncio.sleep(max(adjusted_delay, 0.05))
                
                try:
                    if event.event_type == InputEventType.MOUSE_CLICK:
                        driver.execute_script(
                            f"document.elementFromPoint({event.x}, {event.y})?.click()"
                        )
                        executed_count += 1
                    
                    elif event.event_type == InputEventType.KEY_PRESS:
                        if event.key and len(event.key) == 1:
                            active = driver.switch_to.active_element
                            active.send_keys(event.key)
                            executed_count += 1
                    
                    elif event.event_type == InputEventType.MOUSE_SCROLL:
                        driver.execute_script(f"window.scrollBy(0, {event.scroll_delta * -50})")
                        executed_count += 1
                    
                    if progress_callback:
                        progress_callback(i + 1, len(events), event.event_type.value)
                        
                except Exception as e:
                    errors.append(f"Browser event {i+1}: {str(e)}")
            
        finally:
            if driver:
                await asyncio.sleep(1)
                driver.quit()
        
        return {
            "success": len(errors) == 0,
            "executed": executed_count,
            "total": len(events),
            "errors": errors,
            "mode": "browser"
        }

_executor: Optional[MacroExecutor] = None

def get_macro_executor() -> MacroExecutor:
    global _executor
    if _executor is None:
        _executor = MacroExecutor()
    return _executor