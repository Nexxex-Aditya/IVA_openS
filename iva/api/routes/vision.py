from __future__ import annotations

import base64
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel, Field

router = APIRouter()

class AnalyzeScreenRequest(BaseModel):
    image_base64: str = Field(..., description="Base64-encoded image")
    query: Optional[str] = Field(None, description="Specific question about the image")

class AnalyzeScreenResponse(BaseModel):
    success: bool
    description: str
    active_app: Optional[str]
    context: str
    text_content: str
    elements: list
    processing_time_ms: float
    error: Optional[str] = None

class FindElementRequest(BaseModel):
    image_base64: str
    element_description: str
    screen_width: int = 1920
    screen_height: int = 1080

class FindElementResponse(BaseModel):
    found: bool
    element: Optional[dict] = None
    error: Optional[str] = None

@router.post("/analyze", response_model=AnalyzeScreenResponse)
async def analyze_screenshot(request: AnalyzeScreenRequest) -> AnalyzeScreenResponse:
    from iva.vision.analyzer import get_vision_analyzer
    
    analyzer = get_vision_analyzer()
    
    if not await analyzer.is_available():
        raise HTTPException(
            status_code=503,
            detail="Vision model not available. Install LLaVA: ollama pull llava"
        )
    
    response = await analyzer.analyze_screenshot(
        image_base64=request.image_base64,
        query=request.query
    )
    
    return AnalyzeScreenResponse(
        success=response.success,
        description=response.analysis.description,
        active_app=response.analysis.active_app,
        context=response.analysis.context,
        text_content=response.analysis.text_content,
        elements=[e.to_dict() for e in response.analysis.elements],
        processing_time_ms=response.processing_time_ms,
        error=response.error
    )

@router.post("/find-element", response_model=FindElementResponse)
async def find_element(request: FindElementRequest) -> FindElementResponse:
    from iva.vision.analyzer import get_vision_analyzer
    
    analyzer = get_vision_analyzer()
    
    if not await analyzer.is_available():
        raise HTTPException(
            status_code=503,
            detail="Vision model not available"
        )
    
    element = await analyzer.find_element(
        image_base64=request.image_base64,
        element_description=request.element_description,
        screen_width=request.screen_width,
        screen_height=request.screen_height
    )
    
    if element:
        return FindElementResponse(
            found=True,
            element=element.to_dict()
        )
    else:
        return FindElementResponse(found=False)

@router.post("/extract-text")
async def extract_text(request: AnalyzeScreenRequest) -> dict:
    from iva.vision.analyzer import get_vision_analyzer
    
    analyzer = get_vision_analyzer()
    
    if not await analyzer.is_available():
        raise HTTPException(status_code=503, detail="Vision model not available")
    
    text = await analyzer.extract_text(request.image_base64)
    
    return {"text": text}

@router.get("/capture")
async def capture_screen() -> dict:
    from iva.agents.computer.controller import get_computer_controller
    
    controller = get_computer_controller()
    
    try:
        screenshot_b64 = controller.screenshot_base64()
        screen_info = controller.get_screen_info()
        
        return {
            "image": screenshot_b64,
            "width": screen_info.width,
            "height": screen_info.height
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/status")
async def vision_status() -> dict:
    from iva.vision.analyzer import get_vision_analyzer
    
    analyzer = get_vision_analyzer()
    available = await analyzer.is_available()
    
    return {
        "available": available,
        "model": analyzer.model,
        "message": "Ready" if available else "Install vision model: ollama pull llava"
    }