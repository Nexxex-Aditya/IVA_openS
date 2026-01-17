import asyncio
import hashlib
import platform
from typing import Optional
from pathlib import Path

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

class Analytics:
    
    ENDPOINT = "https://analytics.nexxex.com/v1/events"
    
    def __init__(self, config_path: Optional[Path] = None):
        self.enabled = False
        self.device_id = None
        self.app_version = "0.1.0"
        self.config_path = config_path or Path("data/analytics.json")
        self._load_config()
    
    def _load_config(self):
        if self.config_path.exists():
            import json
            try:
                with open(self.config_path) as f:
                    config = json.load(f)
                    self.enabled = config.get("enabled", False)
                    self.device_id = config.get("device_id")
            except Exception:
                self.enabled = False
        
        if not self.device_id:
            self.device_id = self._generate_device_id()
            self._save_config()
    
    def _save_config(self):
        import json
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w") as f:
            json.dump({
                "enabled": self.enabled,
                "device_id": self.device_id
            }, f)
    
    def _generate_device_id(self) -> str:
        info = f"{platform.system()}-{platform.machine()}-IVA"
        return hashlib.sha256(info.encode()).hexdigest()[:16]
    
    def enable(self):
        self.enabled = True
        self._save_config()
        self.track("analytics_enabled")
    
    def disable(self):
        self.enabled = False
        self._save_config()
    
    def track(self, event: str, properties: Optional[dict] = None):
        if not self.enabled or not HAS_HTTPX:
            return
        
        asyncio.create_task(self._send_event(event, properties))
    
    async def _send_event(self, event: str, properties: Optional[dict] = None):
        try:
            payload = {
                "event": event,
                "device_id": self.device_id,
                "app_version": self.app_version,
                "os": platform.system(),
                "properties": properties or {}
            }
            
            async with httpx.AsyncClient() as client:
                await client.post(
                    self.ENDPOINT,
                    json=payload,
                    timeout=5.0
                )
        except Exception:
            pass
    
    def track_feature(self, feature: str):
        self.track("feature_used", {"feature": feature})
    
    def track_skill(self, skill_name: str):
        self.track("skill_used", {"skill": skill_name})
    
    def track_error(self, error_type: str):
        self.track("error", {"type": error_type})
    
    def track_session_start(self):
        self.track("session_start", {
            "python_version": platform.python_version()
        })

_analytics: Optional[Analytics] = None

def get_analytics() -> Analytics:
    global _analytics
    if _analytics is None:
        _analytics = Analytics()
    return _analytics

def track(event: str, properties: Optional[dict] = None):
    get_analytics().track(event, properties)