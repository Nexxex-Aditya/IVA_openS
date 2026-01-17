from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, List, Optional

from iva.recording.models import (
    Frame,
    InputEvent,
    InputEventType,
    RecordingSession,
    RecordingStatus,
)

logger = logging.getLogger(__name__)

_mss = None
_PIL = None
_pynput_mouse = None
_pynput_keyboard = None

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

def _get_pynput():
    global _pynput_mouse, _pynput_keyboard
    if _pynput_mouse is None:
        try:
            from pynput import mouse, keyboard
            _pynput_mouse = mouse
            _pynput_keyboard = keyboard
        except ImportError:
            raise ImportError("pynput not installed. Run: pip install pynput")
    return _pynput_mouse, _pynput_keyboard

class ScreenRecorder:
    
    def __init__(
        self,
        capture_interval_ms: int = 500,
        capture_mouse_moves: bool = False,
        recordings_dir: Optional[Path] = None
    ):
        self.capture_interval_ms = capture_interval_ms
        self.capture_mouse_moves = capture_mouse_moves
        self.recordings_dir = recordings_dir or Path("data/recordings")
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        
        self._current_session: Optional[RecordingSession] = None
        self._recording = False
        self._capture_thread: Optional[threading.Thread] = None
        self._mouse_listener = None
        self._keyboard_listener = None
        self._event_lock = threading.Lock()
        self._frame_sequence = 0
        
        self._sessions: dict[str, RecordingSession] = {}
    
    @property
    def is_recording(self) -> bool:
        return self._recording
    
    @property
    def current_session(self) -> Optional[RecordingSession]:
        return self._current_session
    
    def start_recording(self, name: str = "Recording") -> str:
        if self._recording:
            raise RuntimeError("Recording already in progress")
        
        session_id = str(uuid.uuid4())[:8]
        
        self._current_session = RecordingSession(
            session_id=session_id,
            name=name,
            status=RecordingStatus.RECORDING,
            start_time=time.time(),
            frames=[],
            events=[],
        )
        self._sessions[session_id] = self._current_session
        self._frame_sequence = 0
        self._recording = True
        
        self._capture_thread = threading.Thread(
            target=self._capture_loop,
            daemon=True
        )
        self._capture_thread.start()
        
        self._start_input_listeners()
        
        logger.info(f"Started recording: {session_id} ({name})")
        return session_id
    
    def stop_recording(self) -> Optional[RecordingSession]:
        if not self._recording:
            return None
        
        self._recording = False
        
        self._stop_input_listeners()
        
        if self._capture_thread:
            self._capture_thread.join(timeout=2.0)
            self._capture_thread = None
        
        if self._current_session:
            self._current_session.status = RecordingStatus.STOPPED
            self._current_session.end_time = time.time()
            self._current_session.frame_count = len(self._current_session.frames)
            self._current_session.event_count = len(self._current_session.events)
            
            self._save_session_metadata(self._current_session)
            
            logger.info(
                f"Stopped recording: {self._current_session.session_id} "
                f"({self._current_session.frame_count} frames, "
                f"{self._current_session.event_count} events)"
            )
            
            session = self._current_session
            self._current_session = None
            return session
        
        return None
    
    def get_session(self, session_id: str) -> Optional[RecordingSession]:
        return self._sessions.get(session_id)
    
    def list_sessions(self) -> List[RecordingSession]:
        return list(self._sessions.values())
    
    def delete_session(self, session_id: str) -> bool:
        if session_id in self._sessions:
            session = self._sessions.pop(session_id)
            session_dir = self.recordings_dir / session_id
            if session_dir.exists():
                import shutil
                shutil.rmtree(session_dir)
            logger.info(f"Deleted recording: {session_id}")
            return True
        return False
    
    def _capture_loop(self):
        mss = _get_mss()
        Image = _get_pil()
        
        interval = self.capture_interval_ms / 1000.0
        
        with mss.mss() as sct:
            monitor = sct.monitors[0]
            
            while self._recording:
                try:
                    screenshot = sct.grab(monitor)
                    
                    img = Image.frombytes(
                        "RGB",
                        screenshot.size,
                        screenshot.bgra,
                        "raw",
                        "BGRX"
                    )
                    
                    buffer = io.BytesIO()
                    img.save(buffer, format="PNG", optimize=True)
                    image_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
                    
                    frame = Frame(
                        frame_id=str(uuid.uuid4())[:8],
                        timestamp=time.time(),
                        image_base64=image_base64,
                        width=screenshot.width,
                        height=screenshot.height,
                        sequence_number=self._frame_sequence,
                    )
                    
                    if self._current_session:
                        self._current_session.frames.append(frame)
                    
                    self._frame_sequence += 1
                    
                except Exception as e:
                    logger.error(f"Frame capture error: {e}")
                
                time.sleep(interval)
    
    def _start_input_listeners(self):
        try:
            mouse, keyboard = _get_pynput()
            
            logger.info("Starting input listeners...")
            
            self._mouse_listener = mouse.Listener(
                on_click=self._on_mouse_click,
                on_scroll=self._on_mouse_scroll,
                on_move=self._on_mouse_move if self.capture_mouse_moves else None,
            )
            self._mouse_listener.start()
            logger.info("Mouse listener started")
            
            self._keyboard_listener = keyboard.Listener(
                on_press=self._on_key_press,
                on_release=self._on_key_release,
            )
            self._keyboard_listener.start()
            logger.info("Keyboard listener started")
            
        except Exception as e:
            logger.warning(f"Failed to start input listeners: {e}")
            import traceback
            logger.warning(traceback.format_exc())
    
    def _stop_input_listeners(self):
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
            logger.info("Mouse listener stopped")
        
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None
            logger.info("Keyboard listener stopped")
    
    def _add_event(self, event: InputEvent):
        with self._event_lock:
            if self._current_session and self._recording:
                self._current_session.events.append(event)
                logger.debug(f"Event captured: {event.event_type.value} at ({event.x}, {event.y})")
    
    def _on_mouse_click(self, x, y, button, pressed):
        if not pressed:
            return
        
        logger.info(f"Mouse click detected: ({x}, {y}) button={button}")
        
        event_type = InputEventType.MOUSE_CLICK
        if hasattr(button, 'name'):
            if button.name == 'right':
                event_type = InputEventType.MOUSE_RIGHT_CLICK
        
        event = InputEvent(
            event_id=str(uuid.uuid4())[:8],
            event_type=event_type,
            timestamp=time.time(),
            x=int(x),
            y=int(y),
            button=button.name if hasattr(button, 'name') else 'left',
        )
        self._add_event(event)
    
    def _on_mouse_scroll(self, x, y, dx, dy):
        event = InputEvent(
            event_id=str(uuid.uuid4())[:8],
            event_type=InputEventType.MOUSE_SCROLL,
            timestamp=time.time(),
            x=int(x),
            y=int(y),
            scroll_delta=int(dy),
        )
        self._add_event(event)
    
    def _on_mouse_move(self, x, y):
        event = InputEvent(
            event_id=str(uuid.uuid4())[:8],
            event_type=InputEventType.MOUSE_MOVE,
            timestamp=time.time(),
            x=int(x),
            y=int(y),
        )
        self._add_event(event)
    
    def _on_key_press(self, key):
        key_str = self._key_to_string(key)
        
        event = InputEvent(
            event_id=str(uuid.uuid4())[:8],
            event_type=InputEventType.KEY_PRESS,
            timestamp=time.time(),
            key=key_str,
        )
        self._add_event(event)
    
    def _on_key_release(self, key):
        pass
    
    def _key_to_string(self, key) -> str:
        try:
            if hasattr(key, 'char') and key.char:
                return key.char
            if hasattr(key, 'name'):
                return key.name
            return str(key)
        except:
            return str(key)
    
    def _save_session_metadata(self, session: RecordingSession):
        session_dir = self.recordings_dir / session.session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        
        metadata = session.to_dict(include_frames=False)
        metadata_file = session_dir / "metadata.json"
        
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)
        
        events_file = session_dir / "events.json"
        with open(events_file, "w") as f:
            json.dump([e.to_dict() for e in session.events], f, indent=2)
        
        logger.debug(f"Saved session metadata: {metadata_file}")

_recorder: Optional[ScreenRecorder] = None

def get_screen_recorder() -> ScreenRecorder:
    global _recorder
    if _recorder is None:
        _recorder = ScreenRecorder()
    return _recorder