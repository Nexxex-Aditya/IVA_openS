from __future__ import annotations

import hashlib
import logging
import re
import time
from collections import defaultdict
from datetime import datetime
from typing import Callable, Optional

from fastapi import FastAPI, Request, Response, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

class RateLimiter:
    
    def __init__(
        self,
        requests_per_minute: int = 60,
        requests_per_hour: int = 1000,
        burst_size: int = 10
    ):
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        self.burst_size = burst_size
        
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._blocked: dict[str, float] = {}
    
    def _cleanup_old_requests(self, client_id: str):
        now = time.time()
        hour_ago = now - 3600
        self._requests[client_id] = [
            ts for ts in self._requests[client_id] if ts > hour_ago
        ]
    
    def is_allowed(self, client_id: str) -> tuple[bool, str]:
        now = time.time()
        
        if client_id in self._blocked:
            if now < self._blocked[client_id]:
                return False, "Too many requests. Please wait."
            else:
                del self._blocked[client_id]
        
        self._cleanup_old_requests(client_id)
        
        requests = self._requests[client_id]
        
        minute_ago = now - 60
        recent_requests = sum(1 for ts in requests if ts > minute_ago)
        
        if recent_requests >= self.requests_per_minute:
            self._blocked[client_id] = now + 60
            return False, f"Rate limit exceeded. Please wait 1 minute."
        
        if len(requests) >= self.requests_per_hour:
            self._blocked[client_id] = now + 300
            return False, "Hourly rate limit exceeded. Please wait 5 minutes."
        
        second_ago = now - 1
        burst_requests = sum(1 for ts in requests if ts > second_ago)
        if burst_requests >= self.burst_size:
            return False, "Too many requests too fast. Please slow down."
        
        self._requests[client_id].append(now)
        return True, "OK"
    
    def get_client_id(self, request: Request) -> str:
        if hasattr(request.state, "user_id"):
            return f"user:{request.state.user_id}"
        
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else "unknown"
        
        return f"ip:{ip}"

class InputSanitizer:
    
    PATH_TRAVERSAL = re.compile(r'\.\.[/\\]')
    COMMAND_INJECTION = re.compile(r'[;&|`$]|\$\(|`.*`')
    SQL_INJECTION = re.compile(
        r"('|\"|--|;|/\*|\*/|@@|@|char|nchar|varchar|nvarchar|"
        r"alter|begin|cast|create|cursor|declare|delete|drop|"
        r"exec|execute|fetch|insert|kill|select|sys|sysobjects|"
        r"syscolumns|table|update)\s",
        re.IGNORECASE
    )
    SCRIPT_TAGS = re.compile(r'<script[^>]*>.*?</script>', re.IGNORECASE | re.DOTALL)
    
    SAFE_EXTENSIONS = {
        '.txt', '.md', '.csv', '.json', '.yaml', '.yml',
        '.pdf', '.docx', '.xlsx', '.png', '.jpg', '.jpeg',
        '.py', '.js', '.html', '.css', '.xml'
    }
    
    @classmethod
    def sanitize_path(cls, path: str) -> tuple[bool, str, str]:
        if not path:
            return False, "", "Path cannot be empty"
        
        if cls.PATH_TRAVERSAL.search(path):
            return False, "", "Path traversal not allowed"
        
        import os
        normalized = os.path.normpath(path)
        
        return True, normalized, ""
    
    @classmethod
    def sanitize_text(cls, text: str, max_length: int = 10000) -> tuple[bool, str, str]:
        if not text:
            return True, "", ""
        
        if len(text) > max_length:
            return False, "", f"Text too long (max {max_length} characters)"
        
        if cls.COMMAND_INJECTION.search(text):
            logger.warning(f"Potential command injection blocked: {text[:100]}")
            sanitized = cls.COMMAND_INJECTION.sub('', text)
            return True, sanitized, ""
        
        sanitized = cls.SCRIPT_TAGS.sub('', text)
        
        return True, sanitized, ""
    
    @classmethod
    def validate_file_extension(cls, filename: str) -> bool:
        import os
        ext = os.path.splitext(filename)[1].lower()
        return ext in cls.SAFE_EXTENSIONS

class AuditLogger:
    
    def __init__(self, log_file: Optional[str] = None):
        self.log_file = log_file or "data/audit.log"
        self._ensure_log_file()
    
    def _ensure_log_file(self):
        import os
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
    
    def log_event(
        self,
        event_type: str,
        user_id: Optional[int],
        client_ip: str,
        details: dict,
        severity: str = "INFO"
    ):
        import json
        
        event = {
            "timestamp": datetime.utcnow().isoformat(),
            "event_type": event_type,
            "user_id": user_id,
            "client_ip": client_ip,
            "severity": severity,
            "details": details
        }
        
        try:
            with open(self.log_file, "a") as f:
                f.write(json.dumps(event) + "\n")
        except Exception as e:
            logger.error(f"Failed to write audit log: {e}")
        
        log_msg = f"AUDIT [{severity}] {event_type}: {details}"
        if severity == "CRITICAL":
            logger.critical(log_msg)
        elif severity == "WARNING":
            logger.warning(log_msg)
        else:
            logger.info(log_msg)

class SecurityMiddleware(BaseHTTPMiddleware):
    
    def __init__(
        self,
        app: FastAPI,
        rate_limiter: Optional[RateLimiter] = None,
        audit_logger: Optional[AuditLogger] = None,
        enable_rate_limiting: bool = True
    ):
        super().__init__(app)
        self.rate_limiter = rate_limiter or RateLimiter()
        self.audit_logger = audit_logger or AuditLogger()
        self.enable_rate_limiting = enable_rate_limiting
        
        self.exempt_paths = {"/health", "/", "/api/auth/login"}
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_ip = self._get_client_ip(request)
        
        if self.enable_rate_limiting and request.url.path not in self.exempt_paths:
            client_id = self.rate_limiter.get_client_id(request)
            allowed, reason = self.rate_limiter.is_allowed(client_id)
            
            if not allowed:
                self.audit_logger.log_event(
                    "RATE_LIMIT_EXCEEDED",
                    getattr(request.state, "user_id", None),
                    client_ip,
                    {"path": request.url.path, "reason": reason},
                    "WARNING"
                )
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": reason}
                )
        
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["X-Process-Time"] = str(process_time)
        
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self' data:; "
            "connect-src 'self' ws: wss:;"
        )
        
        if response.status_code >= 400:
            self.audit_logger.log_event(
                "ERROR_RESPONSE",
                getattr(request.state, "user_id", None),
                client_ip,
                {
                    "path": request.url.path,
                    "method": request.method,
                    "status_code": response.status_code
                },
                "WARNING" if response.status_code < 500 else "CRITICAL"
            )
        
        return response
    
    def _get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        return request.client.host if request.client else "unknown"

def setup_security(app: FastAPI, config: Optional[dict] = None):
    config = config or {}
    
    rate_limiter = RateLimiter(
        requests_per_minute=config.get("rate_limit_per_minute", 60),
        requests_per_hour=config.get("rate_limit_per_hour", 1000),
        burst_size=config.get("burst_size", 10)
    )
    
    audit_logger = AuditLogger(
        log_file=config.get("audit_log_file", "data/audit.log")
    )
    
    app.add_middleware(
        SecurityMiddleware,
        rate_limiter=rate_limiter,
        audit_logger=audit_logger,
        enable_rate_limiting=config.get("enable_rate_limiting", True)
    )
    
    logger.info("Security middleware enabled")