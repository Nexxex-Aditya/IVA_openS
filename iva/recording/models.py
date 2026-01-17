from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

class RecordingStatus(Enum):
    IDLE = "idle"
    RECORDING = "recording"
    STOPPED = "stopped"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    ERROR = "error"

class InputEventType(Enum):
    MOUSE_CLICK = "mouse_click"
    MOUSE_DOUBLE_CLICK = "mouse_double_click"
    MOUSE_RIGHT_CLICK = "mouse_right_click"
    MOUSE_MOVE = "mouse_move"
    MOUSE_SCROLL = "mouse_scroll"
    MOUSE_DRAG_START = "mouse_drag_start"
    MOUSE_DRAG_END = "mouse_drag_end"
    KEY_PRESS = "key_press"
    KEY_RELEASE = "key_release"
    KEY_COMBO = "key_combo"

@dataclass
class Frame:
    
    frame_id: str
    timestamp: float
    image_base64: str
    width: int
    height: int
    sequence_number: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame_id": self.frame_id,
            "timestamp": self.timestamp,
            "image_base64": self.image_base64[:100] + "..." if len(self.image_base64) > 100 else self.image_base64,
            "width": self.width,
            "height": self.height,
            "sequence_number": self.sequence_number,
        }

@dataclass
class InputEvent:
    
    event_id: str
    event_type: InputEventType
    timestamp: float
    x: Optional[int] = None
    y: Optional[int] = None
    button: Optional[str] = None
    key: Optional[str] = None
    modifiers: List[str] = field(default_factory=list)
    scroll_delta: Optional[int] = None
    text: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp,
            "x": self.x,
            "y": self.y,
            "button": self.button,
            "key": self.key,
            "modifiers": self.modifiers,
            "scroll_delta": self.scroll_delta,
            "text": self.text,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "InputEvent":
        return cls(
            event_id=data["event_id"],
            event_type=InputEventType(data["event_type"]),
            timestamp=data["timestamp"],
            x=data.get("x"),
            y=data.get("y"),
            button=data.get("button"),
            key=data.get("key"),
            modifiers=data.get("modifiers", []),
            scroll_delta=data.get("scroll_delta"),
            text=data.get("text"),
        )

@dataclass
class DetectedAction:
    
    action_id: str
    action_type: str
    timestamp: float
    description: str
    target_element: Optional[str] = None
    target_text: Optional[str] = None
    coordinates: Optional[Tuple[int, int]] = None
    typed_text: Optional[str] = None
    confidence: float = 0.0
    raw_event: Optional[InputEvent] = None
    before_frame_id: Optional[str] = None
    after_frame_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_id": self.action_id,
            "action_type": self.action_type,
            "timestamp": self.timestamp,
            "description": self.description,
            "target_element": self.target_element,
            "target_text": self.target_text,
            "coordinates": self.coordinates,
            "typed_text": self.typed_text,
            "confidence": self.confidence,
            "before_frame_id": self.before_frame_id,
            "after_frame_id": self.after_frame_id,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DetectedAction":
        coords = data.get("coordinates")
        return cls(
            action_id=data["action_id"],
            action_type=data["action_type"],
            timestamp=data["timestamp"],
            description=data["description"],
            target_element=data.get("target_element"),
            target_text=data.get("target_text"),
            coordinates=tuple(coords) if coords else None,
            typed_text=data.get("typed_text"),
            confidence=data.get("confidence", 0.0),
            before_frame_id=data.get("before_frame_id"),
            after_frame_id=data.get("after_frame_id"),
        )

@dataclass
class RecordingSession:
    
    session_id: str
    name: str
    status: RecordingStatus
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    frame_count: int = 0
    event_count: int = 0
    frames: List[Frame] = field(default_factory=list)
    events: List[InputEvent] = field(default_factory=list)
    detected_actions: List[DetectedAction] = field(default_factory=list)
    error: Optional[str] = None
    
    @property
    def duration(self) -> float:
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0
    
    def to_dict(self, include_frames: bool = False) -> Dict[str, Any]:
        result = {
            "session_id": self.session_id,
            "name": self.name,
            "status": self.status.value,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "frame_count": self.frame_count,
            "event_count": self.event_count,
            "detected_actions": [a.to_dict() for a in self.detected_actions],
            "error": self.error,
        }
        if include_frames:
            result["frames"] = [f.to_dict() for f in self.frames]
            result["events"] = [e.to_dict() for e in self.events]
        return result

@dataclass
class GeneratedScript:
    
    script_id: str
    name: str
    session_id: str
    script_type: str
    code: str
    created_at: float
    action_count: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "script_id": self.script_id,
            "name": self.name,
            "session_id": self.session_id,
            "script_type": self.script_type,
            "code": self.code,
            "created_at": self.created_at,
            "action_count": self.action_count,
        }