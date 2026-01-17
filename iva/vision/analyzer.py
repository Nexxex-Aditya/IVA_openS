from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from iva.vision.models import (
    BoundingBox,
    ElementType,
    ScreenAnalysis,
    UIElement,
    VisionResponse,
)

logger = logging.getLogger(__name__)

class VisionAnalyzer:
    
    ANALYZE_PROMPT = """You are a vision AI analyzing a computer screenshot.
Describe what you see in detail including:
1. The active application or window
2. Main UI elements visible (buttons, text fields, menus)
3. Any text content visible
4. The current state/context (e.g., login screen, settings page)

Be specific and actionable. If you see clickable elements, mention their approximate location (e.g., "top right", "center of screen").

Respond in this JSON format:
{
    "description": "Brief description of the screen",
    "active_app": "Name of the active application",
    "context": "What kind of screen/page this is",
    "elements": [
        {"type": "button", "text": "Submit", "location": "bottom center"},
        {"type": "text_field", "text": "Username", "location": "center"}
    ],
    "visible_text": "Key text visible on screen"
}"""

    FIND_ELEMENT_PROMPT = """You are a vision AI. Look at this screenshot and find the UI element described below.

Element to find: {element_description}

If you find it, respond with:
{{
    "found": true,
    "element": {{
        "type": "button/text_field/link/etc",
        "text": "text on the element",
        "location_x": approximate x coordinate (0-100 as percentage),
        "location_y": approximate y coordinate (0-100 as percentage),
        "description": "brief description"
    }}
}}

If not found, respond with:
{{
    "found": false,
    "reason": "why element was not found"
}}"""

    def __init__(
        self,
        model: str = "llava",
        ollama_host: str = "http://localhost:11434"
    ):
        self.model = model
        self.ollama_host = ollama_host.rstrip("/")
        self._available: Optional[bool] = None
    
    async def is_available(self) -> bool:
        if self._available is not None:
            return self._available
        
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.ollama_host}/api/tags",
                    timeout=5.0
                )
                if response.status_code == 200:
                    models = response.json().get("models", [])
                    model_names = [m["name"].split(":")[0] for m in models]
                    self._available = self.model.split(":")[0] in model_names
                else:
                    self._available = False
        except Exception as e:
            logger.warning(f"Vision model check failed: {e}")
            self._available = False
        
        return self._available
    
    async def analyze_screenshot(
        self,
        image_base64: str,
        query: Optional[str] = None
    ) -> VisionResponse:
        start_time = time.time()
        
        prompt = query or self.ANALYZE_PROMPT
        
        try:
            response_text = await self._call_vision_model(image_base64, prompt)
            analysis = self._parse_analysis_response(response_text)
            
            return VisionResponse(
                analysis=analysis,
                success=True,
                processing_time_ms=(time.time() - start_time) * 1000
            )
        except Exception as e:
            logger.error(f"Vision analysis failed: {e}")
            return VisionResponse(
                analysis=ScreenAnalysis(description="Analysis failed"),
                success=False,
                error=str(e),
                processing_time_ms=(time.time() - start_time) * 1000
            )
    
    async def find_element(
        self,
        image_base64: str,
        element_description: str,
        screen_width: int = 1920,
        screen_height: int = 1080
    ) -> Optional[UIElement]:
        prompt = self.FIND_ELEMENT_PROMPT.format(element_description=element_description)
        
        try:
            response_text = await self._call_vision_model(image_base64, prompt)
            
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if not json_match:
                return None
            
            data = json.loads(json_match.group())
            
            if not data.get("found"):
                return None
            
            element_data = data.get("element", {})
            
            x_pct = element_data.get("location_x", 50)
            y_pct = element_data.get("location_y", 50)
            x = int(screen_width * x_pct / 100)
            y = int(screen_height * y_pct / 100)
            
            return UIElement(
                element_type=ElementType(element_data.get("type", "unknown")),
                text=element_data.get("text", ""),
                bounding_box=BoundingBox(
                    x=max(0, x - 50),
                    y=max(0, y - 20),
                    width=100,
                    height=40
                ),
                attributes={"description": element_data.get("description", "")}
            )
            
        except Exception as e:
            logger.error(f"Find element failed: {e}")
            return None
    
    async def extract_text(self, image_base64: str) -> str:
        prompt = """Look at this screenshot and extract ALL visible text.
Output only the text content, organized by sections if applicable.
Do not describe the image, just list the text."""
        
        try:
            return await self._call_vision_model(image_base64, prompt)
        except Exception as e:
            logger.error(f"Text extraction failed: {e}")
            return ""
    
    async def describe_screen(self, image_base64: str) -> str:
        prompt = "Briefly describe what you see on this computer screen in 2-3 sentences."
        
        try:
            return await self._call_vision_model(image_base64, prompt)
        except Exception as e:
            logger.error(f"Screen description failed: {e}")
            return "Unable to analyze screen"
    
    async def _call_vision_model(self, image_base64: str, prompt: str) -> str:
        import httpx
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "images": [image_base64],
            "stream": False
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.ollama_host}/api/generate",
                json=payload,
                timeout=60.0
            )
            response.raise_for_status()
            return response.json().get("response", "")
    
    def _parse_analysis_response(self, response: str) -> ScreenAnalysis:
        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                
                elements = []
                for elem_data in data.get("elements", []):
                    try:
                        elements.append(UIElement(
                            element_type=ElementType(elem_data.get("type", "unknown")),
                            text=elem_data.get("text", ""),
                            bounding_box=BoundingBox(0, 0, 100, 40),
                            attributes={"location": elem_data.get("location", "")}
                        ))
                    except (ValueError, KeyError):
                        pass
                
                return ScreenAnalysis(
                    description=data.get("description", ""),
                    elements=elements,
                    text_content=data.get("visible_text", ""),
                    active_app=data.get("active_app"),
                    context=data.get("context", ""),
                    raw_response=response
                )
        except json.JSONDecodeError:
            pass
        
        return ScreenAnalysis(
            description=response[:500],
            raw_response=response
        )

_analyzer: Optional[VisionAnalyzer] = None

def get_vision_analyzer() -> VisionAnalyzer:
    global _analyzer
    if _analyzer is None:
        _analyzer = VisionAnalyzer()
    return _analyzer