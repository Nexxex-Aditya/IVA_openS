from __future__ import annotations

import logging
from typing import Optional, List

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

router = APIRouter()
logger = logging.getLogger(__name__)

class StartRecordingRequest(BaseModel):
    name: str = Field(default="Recording", description="Name for the recording")
    capture_interval_ms: int = Field(default=500, description="Frame capture interval")

class StartRecordingResponse(BaseModel):
    success: bool
    session_id: str
    message: str

class StopRecordingResponse(BaseModel):
    success: bool
    session_id: Optional[str]
    duration: float
    frame_count: int
    event_count: int
    message: str

class RecordingStatusResponse(BaseModel):
    is_recording: bool
    session_id: Optional[str]
    session_name: Optional[str]
    duration: float
    frame_count: int
    event_count: int

class SessionSummary(BaseModel):
    session_id: str
    name: str
    status: str
    duration: float
    frame_count: int
    event_count: int
    action_count: int
    start_time: Optional[float]
    end_time: Optional[float]

class DetectedActionResponse(BaseModel):
    action_id: str
    action_type: str
    timestamp: float
    description: str
    target_element: Optional[str]
    target_text: Optional[str]
    coordinates: Optional[list]
    typed_text: Optional[str]
    confidence: float

class AnalyzeRequest(BaseModel):
    pass

class AnalyzeResponse(BaseModel):
    success: bool
    session_id: str
    action_count: int
    actions: List[DetectedActionResponse]
    message: str

class GenerateScriptRequest(BaseModel):
    script_type: str = Field(default="python", description="Type: 'python' or 'iva_skill'")
    name: str = Field(default="automation", description="Script name")
    description: str = Field(default="Auto-generated automation", description="Description")

class GenerateScriptResponse(BaseModel):
    success: bool
    script_id: str
    script_type: str
    name: str
    code: str
    action_count: int
    message: str

@router.post("/start", response_model=StartRecordingResponse)
async def start_recording(request: StartRecordingRequest) -> StartRecordingResponse:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    
    if recorder.is_recording:
        raise HTTPException(
            status_code=400,
            detail="Recording already in progress. Stop current recording first."
        )
    
    try:
        session_id = recorder.start_recording(name=request.name)
        return StartRecordingResponse(
            success=True,
            session_id=session_id,
            message=f"Started recording: {request.name}"
        )
    except Exception as e:
        logger.error(f"Failed to start recording: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/stop", response_model=StopRecordingResponse)
async def stop_recording() -> StopRecordingResponse:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    
    if not recorder.is_recording:
        raise HTTPException(
            status_code=400,
            detail="No recording in progress"
        )
    
    try:
        session = recorder.stop_recording()
        
        if session:
            return StopRecordingResponse(
                success=True,
                session_id=session.session_id,
                duration=session.duration,
                frame_count=session.frame_count,
                event_count=session.event_count,
                message=f"Recording stopped: {session.frame_count} frames, {session.event_count} events"
            )
        else:
            return StopRecordingResponse(
                success=False,
                session_id=None,
                duration=0,
                frame_count=0,
                event_count=0,
                message="Failed to stop recording"
            )
    except Exception as e:
        logger.error(f"Failed to stop recording: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/status", response_model=RecordingStatusResponse)
async def get_recording_status() -> RecordingStatusResponse:
    from iva.recording.recorder import get_screen_recorder
    import time
    
    recorder = get_screen_recorder()
    session = recorder.current_session
    
    if session:
        duration = time.time() - session.start_time if session.start_time else 0
        return RecordingStatusResponse(
            is_recording=recorder.is_recording,
            session_id=session.session_id,
            session_name=session.name,
            duration=duration,
            frame_count=len(session.frames),
            event_count=len(session.events),
        )
    else:
        return RecordingStatusResponse(
            is_recording=False,
            session_id=None,
            session_name=None,
            duration=0,
            frame_count=0,
            event_count=0,
        )

@router.get("/sessions", response_model=List[SessionSummary])
async def list_sessions() -> List[SessionSummary]:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    sessions = recorder.list_sessions()
    
    return [
        SessionSummary(
            session_id=s.session_id,
            name=s.name,
            status=s.status.value,
            duration=s.duration,
            frame_count=s.frame_count,
            event_count=s.event_count,
            action_count=len(s.detected_actions),
            start_time=s.start_time,
            end_time=s.end_time,
        )
        for s in sessions
    ]

@router.get("/{session_id}", response_model=SessionSummary)
async def get_session(session_id: str) -> SessionSummary:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return SessionSummary(
        session_id=session.session_id,
        name=session.name,
        status=session.status.value,
        duration=session.duration,
        frame_count=session.frame_count,
        event_count=session.event_count,
        action_count=len(session.detected_actions),
        start_time=session.start_time,
        end_time=session.end_time,
    )

@router.post("/{session_id}/analyze", response_model=AnalyzeResponse)
async def analyze_session(session_id: str) -> AnalyzeResponse:
    from iva.recording.recorder import get_screen_recorder
    from iva.recording.analyzer import get_recording_analyzer
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if session.status.value == "recording":
        raise HTTPException(status_code=400, detail="Cannot analyze while recording")
    
    analyzer = get_recording_analyzer()
    
    if not await analyzer.is_available():
        raise HTTPException(
            status_code=503,
            detail="Vision model not available. Install LLaVA: ollama pull llava"
        )
    
    try:
        actions = await analyzer.analyze_recording(session)
        
        return AnalyzeResponse(
            success=True,
            session_id=session_id,
            action_count=len(actions),
            actions=[
                DetectedActionResponse(
                    action_id=a.action_id,
                    action_type=a.action_type,
                    timestamp=a.timestamp,
                    description=a.description,
                    target_element=a.target_element,
                    target_text=a.target_text,
                    coordinates=list(a.coordinates) if a.coordinates else None,
                    typed_text=a.typed_text,
                    confidence=a.confidence,
                )
                for a in actions
            ],
            message=f"Analyzed {len(actions)} actions"
        )
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/{session_id}/generate", response_model=GenerateScriptResponse)
async def generate_script(
    session_id: str,
    request: GenerateScriptRequest
) -> GenerateScriptResponse:
    from iva.recording.recorder import get_screen_recorder
    from iva.recording.generator import ScriptGenerator
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if not session.detected_actions:
        raise HTTPException(
            status_code=400,
            detail="No detected actions. Run analysis first."
        )
    
    generator = ScriptGenerator()
    
    try:
        if request.script_type == "python":
            script = generator.generate_python(
                session.detected_actions,
                name=request.name,
                save=True
            )
        elif request.script_type == "iva_skill":
            script = generator.generate_iva_skill(
                session.detected_actions,
                name=request.name,
                description=request.description,
                save=True
            )
        else:
            raise HTTPException(
                status_code=400,
                detail="Invalid script_type. Use 'python' or 'iva_skill'"
            )
        
        script.session_id = session_id
        
        return GenerateScriptResponse(
            success=True,
            script_id=script.script_id,
            script_type=script.script_type,
            name=script.name,
            code=script.code,
            action_count=script.action_count,
            message=f"Generated {request.script_type} script with {script.action_count} actions"
        )
    except Exception as e:
        logger.error(f"Script generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{session_id}")
async def delete_session(session_id: str) -> dict:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    
    if recorder.is_recording and recorder.current_session and recorder.current_session.session_id == session_id:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete active recording. Stop it first."
        )
    
    if recorder.delete_session(session_id):
        return {"success": True, "message": f"Deleted session {session_id}"}
    else:
        raise HTTPException(status_code=404, detail="Session not found")

@router.get("/{session_id}/actions", response_model=List[DetectedActionResponse])
async def get_session_actions(session_id: str) -> List[DetectedActionResponse]:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return [
        DetectedActionResponse(
            action_id=a.action_id,
            action_type=a.action_type,
            timestamp=a.timestamp,
            description=a.description,
            target_element=a.target_element,
            target_text=a.target_text,
            coordinates=list(a.coordinates) if a.coordinates else None,
            typed_text=a.typed_text,
            confidence=a.confidence,
        )
        for a in session.detected_actions
    ]

class ExecuteMacroRequest(BaseModel):
    speed_multiplier: float = Field(default=1.0, description="1.0 = original speed, 2.0 = 2x faster")
    use_browser: bool = Field(default=False, description="Execute in browser instead of desktop")
    browser_url: Optional[str] = Field(default=None, description="URL to open if using browser")

class ExecuteMacroResponse(BaseModel):
    success: bool
    executed: int
    total: int
    duration: float
    errors: List[str]
    message: str

class RawEventResponse(BaseModel):
    event_id: str
    event_type: str
    timestamp: float
    x: Optional[int]
    y: Optional[int]
    button: Optional[str]
    key: Optional[str]
    scroll_delta: Optional[int]

@router.post("/{session_id}/execute", response_model=ExecuteMacroResponse)
async def execute_macro(session_id: str, request: ExecuteMacroRequest) -> ExecuteMacroResponse:
    from iva.recording.recorder import get_screen_recorder
    from iva.recording.executor import get_macro_executor
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if not session.events:
        raise HTTPException(
            status_code=400,
            detail="No events recorded in this session. Record some actions first."
        )
    
    if session.status.value == "recording":
        raise HTTPException(status_code=400, detail="Cannot execute while recording")
    
    executor = get_macro_executor()
    executor.speed_multiplier = request.speed_multiplier
    
    try:
        result = await executor.execute_session(
            session,
            use_browser=request.use_browser,
            browser_url=request.browser_url
        )
        
        return ExecuteMacroResponse(
            success=result["success"],
            executed=result["executed"],
            total=result["total"],
            duration=result.get("duration", 0),
            errors=result.get("errors", []),
            message=f"Executed {result['executed']}/{result['total']} events"
        )
    except Exception as e:
        logger.error(f"Macro execution failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/{session_id}/stop-execution")
async def stop_macro_execution(session_id: str) -> dict:
    from iva.recording.executor import get_macro_executor
    
    executor = get_macro_executor()
    
    if executor.is_running:
        executor.stop()
        return {"success": True, "message": "Macro execution stopped"}
    else:
        return {"success": False, "message": "No macro currently running"}

@router.get("/{session_id}/events", response_model=List[RawEventResponse])
async def get_session_events(session_id: str) -> List[RawEventResponse]:
    from iva.recording.recorder import get_screen_recorder
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return [
        RawEventResponse(
            event_id=e.event_id,
            event_type=e.event_type.value,
            timestamp=e.timestamp,
            x=e.x,
            y=e.y,
            button=e.button,
            key=e.key,
            scroll_delta=e.scroll_delta,
        )
        for e in session.events
    ]

@router.post("/{session_id}/generate-from-events", response_model=GenerateScriptResponse)
async def generate_script_from_events(
    session_id: str,
    request: GenerateScriptRequest
) -> GenerateScriptResponse:
    from iva.recording.recorder import get_screen_recorder
    from iva.recording.generator import ScriptGenerator
    from iva.recording.models import DetectedAction
    import uuid
    
    recorder = get_screen_recorder()
    session = recorder.get_session(session_id)
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if not session.events:
        raise HTTPException(
            status_code=400,
            detail="No events recorded. Record some actions first."
        )
    
    actions = []
    for event in session.events:
        action_type = None
        description = ""
        coordinates = None
        typed_text = None
        
        if event.event_type.value == "mouse_click":
            action_type = "click"
            description = f"Click at ({event.x}, {event.y})"
            coordinates = (event.x, event.y)
        elif event.event_type.value == "mouse_right_click":
            action_type = "right_click"
            description = f"Right-click at ({event.x}, {event.y})"
            coordinates = (event.x, event.y)
        elif event.event_type.value == "mouse_double_click":
            action_type = "double_click"
            description = f"Double-click at ({event.x}, {event.y})"
            coordinates = (event.x, event.y)
        elif event.event_type.value == "mouse_scroll":
            action_type = "scroll"
            direction = "up" if (event.scroll_delta or 0) > 0 else "down"
            description = f"Scroll {direction} at ({event.x}, {event.y})"
            coordinates = (event.x, event.y)
        elif event.event_type.value == "key_press":
            action_type = "type" if event.key and len(event.key) == 1 else "press"
            description = f"Press '{event.key}'"
            typed_text = event.key if len(event.key) == 1 else None
        
        if action_type:
            actions.append(DetectedAction(
                action_id=str(uuid.uuid4())[:8],
                action_type=action_type,
                timestamp=event.timestamp,
                description=description,
                coordinates=coordinates,
                typed_text=typed_text,
                confidence=1.0,
                raw_event=event,
            ))
    
    if not actions:
        raise HTTPException(status_code=400, detail="No valid actions to generate script from")
    
    generator = ScriptGenerator()
    
    try:
        if request.script_type == "python":
            script = generator.generate_python(actions, name=request.name, save=True)
        elif request.script_type == "iva_skill":
            script = generator.generate_iva_skill(
                actions, name=request.name, description=request.description, save=True
            )
        else:
            raise HTTPException(status_code=400, detail="Invalid script_type")
        
        script.session_id = session_id
        
        return GenerateScriptResponse(
            success=True,
            script_id=script.script_id,
            script_type=script.script_type,
            name=script.name,
            code=script.code,
            action_count=script.action_count,
            message=f"Generated {request.script_type} script with {len(actions)} actions from raw events"
        )
    except Exception as e:
        logger.error(f"Script generation from events failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))