from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from typing import List, Optional, Tuple

from iva.recording.models import (
    DetectedAction,
    Frame,
    InputEvent,
    InputEventType,
    RecordingSession,
    RecordingStatus,
)

logger = logging.getLogger(__name__)

class RecordingAnalyzer:
    
    CLICK_ANALYSIS_PROMPT = """Analyze this screenshot and identify what UI element is at coordinates ({x}, {y}).

Look for:
1. What type of element is there? (button, link, text field, menu item, icon, etc.)
2. What text or label is on or near the element?
3. What application is this in?
4. What is the purpose of clicking this element?

Respond in JSON format:
{{
    "element_type": "button/link/text_field/menu_item/icon/other",
    "element_text": "text on the element",
    "element_label": "label near the element if any",
    "application": "name of the application",
    "action_purpose": "what this click does",
    "confidence": 0.0 to 1.0
}}"""

    TYPE_ANALYSIS_PROMPT = """Analyze this screenshot. The user typed some text here.

Look for:
1. What text field or input area received the text?
2. What is the purpose of this field (search, login, form, etc.)?
3. What application is this?

Respond in JSON format:
{{
    "field_type": "search_box/text_field/password/textarea/other",
    "field_label": "label for the field",
    "application": "name of the application",
    "field_purpose": "what this field is for",
    "confidence": 0.0 to 1.0
}}"""

    CHANGE_DETECTION_PROMPT = """Compare these two screenshots (before and after a user action).

Describe:
1. What changed between the frames?
2. What action likely caused this change?
3. Was the action successful?

Respond in JSON format:
{{
    "changes": ["list of visible changes"],
    "action_taken": "description of the action",
    "was_successful": true/false,
    "confidence": 0.0 to 1.0
}}"""

    def __init__(self, model: str = "llava"):
        self.model = model
        self._vision_analyzer = None
    
    async def _get_vision_analyzer(self):
        if self._vision_analyzer is None:
            from iva.vision.analyzer import get_vision_analyzer
            self._vision_analyzer = get_vision_analyzer()
        return self._vision_analyzer
    
    async def is_available(self) -> bool:
        analyzer = await self._get_vision_analyzer()
        return await analyzer.is_available()
    
    async def analyze_recording(
        self,
        session: RecordingSession,
        progress_callback: Optional[callable] = None
    ) -> List[DetectedAction]:
        if not session.frames or not session.events:
            logger.warning("Empty recording - no frames or events to analyze")
            return []
        
        session.status = RecordingStatus.ANALYZING
        detected_actions = []
        
        significant_events = [
            e for e in session.events
            if e.event_type in (
                InputEventType.MOUSE_CLICK,
                InputEventType.MOUSE_DOUBLE_CLICK,
                InputEventType.MOUSE_RIGHT_CLICK,
                InputEventType.KEY_PRESS,
                InputEventType.MOUSE_SCROLL,
            )
        ]
        
        typed_sequences = self._group_key_presses(significant_events)
        
        total_events = len(significant_events)
        for i, event in enumerate(significant_events):
            if progress_callback:
                progress_callback(i + 1, total_events, f"Analyzing event {i + 1}/{total_events}")
            
            if event.event_type == InputEventType.KEY_PRESS:
                is_typing = any(
                    seq["start"] <= event.timestamp <= seq["end"]
                    for seq in typed_sequences
                )
                if is_typing:
                    continue
            
            try:
                before_frame, after_frame = self._find_frames_around_event(
                    session.frames, event.timestamp
                )
                
                if before_frame:
                    action = await self._analyze_event(
                        event, before_frame, after_frame
                    )
                    if action:
                        detected_actions.append(action)
            except Exception as e:
                logger.error(f"Error analyzing event {event.event_id}: {e}")
        
        for seq in typed_sequences:
            try:
                action = await self._analyze_typing_sequence(
                    seq, session.frames
                )
                if action:
                    detected_actions.append(action)
            except Exception as e:
                logger.error(f"Error analyzing typing sequence: {e}")
        
        detected_actions.sort(key=lambda a: a.timestamp)
        
        session.detected_actions = detected_actions
        session.status = RecordingStatus.ANALYZED
        
        logger.info(f"Analyzed recording {session.session_id}: {len(detected_actions)} actions detected")
        return detected_actions
    
    async def _analyze_event(
        self,
        event: InputEvent,
        before_frame: Frame,
        after_frame: Optional[Frame]
    ) -> Optional[DetectedAction]:
        
        if event.event_type in (
            InputEventType.MOUSE_CLICK,
            InputEventType.MOUSE_DOUBLE_CLICK,
            InputEventType.MOUSE_RIGHT_CLICK,
        ):
            return await self._analyze_click(event, before_frame)
        
        elif event.event_type == InputEventType.MOUSE_SCROLL:
            return self._create_scroll_action(event)
        
        return None
    
    async def _analyze_click(
        self,
        event: InputEvent,
        frame: Frame
    ) -> Optional[DetectedAction]:
        if event.x is None or event.y is None:
            return None
        
        try:
            analyzer = await self._get_vision_analyzer()
            
            prompt = self.CLICK_ANALYSIS_PROMPT.format(x=event.x, y=event.y)
            
            response = await analyzer._call_vision_model(frame.image_base64, prompt)
            
            analysis = self._parse_json_response(response)
            
            if analysis:
                action_type = "click"
                if event.event_type == InputEventType.MOUSE_DOUBLE_CLICK:
                    action_type = "double_click"
                elif event.event_type == InputEventType.MOUSE_RIGHT_CLICK:
                    action_type = "right_click"
                
                return DetectedAction(
                    action_id=str(uuid.uuid4())[:8],
                    action_type=action_type,
                    timestamp=event.timestamp,
                    description=f"{action_type.replace('_', ' ').title()} on {analysis.get('element_type', 'element')}",
                    target_element=analysis.get("element_type"),
                    target_text=analysis.get("element_text") or analysis.get("element_label"),
                    coordinates=(event.x, event.y),
                    confidence=analysis.get("confidence", 0.5),
                    raw_event=event,
                    before_frame_id=frame.frame_id,
                )
        except Exception as e:
            logger.warning(f"Click analysis failed: {e}")
            
            return DetectedAction(
                action_id=str(uuid.uuid4())[:8],
                action_type="click",
                timestamp=event.timestamp,
                description=f"Click at ({event.x}, {event.y})",
                coordinates=(event.x, event.y),
                confidence=0.3,
                raw_event=event,
                before_frame_id=frame.frame_id,
            )
        
        return None
    
    async def _analyze_typing_sequence(
        self,
        sequence: dict,
        frames: List[Frame]
    ) -> Optional[DetectedAction]:
        text = sequence["text"]
        timestamp = sequence["start"]
        
        before_frame, _ = self._find_frames_around_event(frames, timestamp)
        
        if before_frame:
            try:
                analyzer = await self._get_vision_analyzer()
                response = await analyzer._call_vision_model(
                    before_frame.image_base64,
                    self.TYPE_ANALYSIS_PROMPT
                )
                analysis = self._parse_json_response(response)
                
                if analysis:
                    return DetectedAction(
                        action_id=str(uuid.uuid4())[:8],
                        action_type="type",
                        timestamp=timestamp,
                        description=f"Typed '{text}' in {analysis.get('field_label', 'text field')}",
                        target_element=analysis.get("field_type"),
                        target_text=analysis.get("field_label"),
                        typed_text=text,
                        confidence=analysis.get("confidence", 0.5),
                        before_frame_id=before_frame.frame_id,
                    )
            except Exception as e:
                logger.warning(f"Typing analysis failed: {e}")
        
        return DetectedAction(
            action_id=str(uuid.uuid4())[:8],
            action_type="type",
            timestamp=timestamp,
            description=f"Typed '{text}'",
            typed_text=text,
            confidence=0.3,
        )
    
    def _create_scroll_action(self, event: InputEvent) -> DetectedAction:
        direction = "up" if (event.scroll_delta or 0) > 0 else "down"
        return DetectedAction(
            action_id=str(uuid.uuid4())[:8],
            action_type="scroll",
            timestamp=event.timestamp,
            description=f"Scroll {direction}",
            coordinates=(event.x, event.y) if event.x and event.y else None,
            confidence=1.0,
            raw_event=event,
        )
    
    def _find_frames_around_event(
        self,
        frames: List[Frame],
        event_time: float
    ) -> Tuple[Optional[Frame], Optional[Frame]]:
        before_frame = None
        after_frame = None
        
        for i, frame in enumerate(frames):
            if frame.timestamp <= event_time:
                before_frame = frame
            elif frame.timestamp > event_time and after_frame is None:
                after_frame = frame
                break
        
        return before_frame, after_frame
    
    def _group_key_presses(self, events: List[InputEvent]) -> List[dict]:
        typed_sequences = []
        current_sequence = None
        last_key_time = 0
        
        for event in events:
            if event.event_type != InputEventType.KEY_PRESS:
                continue
            
            key = event.key or ""
            
            if key in ("ctrl", "alt", "shift", "cmd", "ctrl_l", "ctrl_r", 
                       "alt_l", "alt_r", "shift_l", "shift_r"):
                continue
            
            if current_sequence and (event.timestamp - last_key_time) < 1.0:
                if key == "space":
                    current_sequence["text"] += " "
                elif key == "backspace":
                    if current_sequence["text"]:
                        current_sequence["text"] = current_sequence["text"][:-1]
                elif len(key) == 1:
                    current_sequence["text"] += key
                current_sequence["end"] = event.timestamp
            else:
                if current_sequence and len(current_sequence["text"]) > 0:
                    typed_sequences.append(current_sequence)
                
                char = " " if key == "space" else (key if len(key) == 1 else "")
                current_sequence = {
                    "text": char,
                    "start": event.timestamp,
                    "end": event.timestamp,
                }
            
            last_key_time = event.timestamp
        
        if current_sequence and len(current_sequence["text"]) > 0:
            typed_sequences.append(current_sequence)
        
        return typed_sequences
    
    def _parse_json_response(self, response: str) -> Optional[dict]:
        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass
        return None

_analyzer: Optional[RecordingAnalyzer] = None

def get_recording_analyzer() -> RecordingAnalyzer:
    global _analyzer
    if _analyzer is None:
        _analyzer = RecordingAnalyzer()
    return _analyzer