from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

class ElementType(Enum):
    BUTTON = "button"
    TEXT_FIELD = "text_field"
    CHECKBOX = "checkbox"
    DROPDOWN = "dropdown"
    LINK = "link"
    ICON = "icon"
    IMAGE = "image"
    TEXT = "text"
    MENU = "menu"
    WINDOW = "window"
    TAB = "tab"
    UNKNOWN = "unknown"

@dataclass
class BoundingBox:
    x: int
    y: int
    width: int
    height: int
    
    @property
    def center(self) -> Tuple[int, int]:
        return (self.x + self.width // 2, self.y + self.height // 2)
    
    @property
    def area(self) -> int:
        return self.width * self.height
    
    def contains(self, x: int, y: int) -> bool:
        return (self.x <= x <= self.x + self.width and 
                self.y <= y <= self.y + self.height)
    
    def to_dict(self) -> Dict[str, int]:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}

@dataclass
class UIElement:
    element_type: ElementType
    text: str
    bounding_box: BoundingBox
    confidence: float = 1.0
    attributes: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.element_type.value,
            "text": self.text,
            "box": self.bounding_box.to_dict(),
            "confidence": self.confidence,
            "attributes": self.attributes
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UIElement":
        return cls(
            element_type=ElementType(data["type"]),
            text=data["text"],
            bounding_box=BoundingBox(**data["box"]),
            confidence=data.get("confidence", 1.0),
            attributes=data.get("attributes", {})
        )

@dataclass
class ScreenAnalysis:
    
    description: str
    
    elements: List[UIElement] = field(default_factory=list)
    
    text_content: str = ""
    
    active_app: Optional[str] = None
    
    context: str = ""
    
    raw_response: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "description": self.description,
            "elements": [e.to_dict() for e in self.elements],
            "text_content": self.text_content,
            "active_app": self.active_app,
            "context": self.context
        }
    
    def find_element(self, description: str) -> Optional[UIElement]:
        description_lower = description.lower()
        for element in self.elements:
            if description_lower in element.text.lower():
                return element
        return None
    
    def find_by_type(self, element_type: ElementType) -> List[UIElement]:
        return [e for e in self.elements if e.element_type == element_type]

@dataclass
class VisionRequest:
    image_base64: str
    query: Optional[str] = None
    detect_elements: bool = True
    extract_text: bool = True

@dataclass 
class VisionResponse:
    analysis: ScreenAnalysis
    success: bool
    error: Optional[str] = None
    processing_time_ms: float = 0.0