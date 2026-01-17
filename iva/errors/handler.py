from __future__ import annotations

import asyncio
import json
import logging
import os
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

class ErrorSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class ErrorCategory(str, Enum):
    NETWORK = "network"
    VALIDATION = "validation"
    PERMISSION = "permission"
    RESOURCE = "resource"
    TIMEOUT = "timeout"
    BUSINESS_LOGIC = "business"
    SYSTEM = "system"
    UNKNOWN = "unknown"

@dataclass
class ErrorRecord:
    id: str
    timestamp: str
    category: ErrorCategory
    severity: ErrorSeverity
    message: str
    details: str
    context: dict = field(default_factory=dict)
    task_id: Optional[str] = None
    skill_name: Optional[str] = None
    retry_count: int = 0
    resolved: bool = False
    resolution: Optional[str] = None
    escalated: bool = False
    escalated_to: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "category": self.category.value,
            "severity": self.severity.value,
            "message": self.message,
            "details": self.details,
            "context": self.context,
            "task_id": self.task_id,
            "skill_name": self.skill_name,
            "retry_count": self.retry_count,
            "resolved": self.resolved,
            "resolution": self.resolution,
            "escalated": self.escalated,
            "escalated_to": self.escalated_to
        }

class ErrorClassifier:
    
    PATTERNS = {
        ErrorCategory.NETWORK: [
            "connection", "timeout", "refused", "unreachable",
            "dns", "ssl", "certificate", "http", "socket"
        ],
        ErrorCategory.VALIDATION: [
            "invalid", "required", "missing", "format", "type",
            "constraint", "validation", "schema"
        ],
        ErrorCategory.PERMISSION: [
            "permission", "denied", "unauthorized", "forbidden",
            "access", "authentication", "token"
        ],
        ErrorCategory.RESOURCE: [
            "not found", "file", "directory", "path", "exists",
            "resource", "missing file"
        ],
        ErrorCategory.TIMEOUT: [
            "timeout", "timed out", "deadline", "exceeded"
        ],
        ErrorCategory.BUSINESS_LOGIC: [
            "rule", "policy", "business", "violation", "rejected"
        ],
        ErrorCategory.SYSTEM: [
            "memory", "disk", "cpu", "system", "runtime", "crash"
        ]
    }
    
    SEVERITY_PATTERNS = {
        ErrorSeverity.CRITICAL: [
            "fatal", "critical", "crash", "corrupt", "data loss"
        ],
        ErrorSeverity.HIGH: [
            "failed", "error", "exception", "unable"
        ],
        ErrorSeverity.MEDIUM: [
            "warning", "deprecated", "retry"
        ],
        ErrorSeverity.LOW: [
            "info", "notice", "minor"
        ]
    }
    
    @classmethod
    def classify(cls, error: Exception, context: dict = None) -> tuple[ErrorCategory, ErrorSeverity]:
        error_text = str(error).lower()
        error_type = type(error).__name__.lower()
        
        category = ErrorCategory.UNKNOWN
        for cat, patterns in cls.PATTERNS.items():
            if any(p in error_text or p in error_type for p in patterns):
                category = cat
                break
        
        severity = ErrorSeverity.MEDIUM
        for sev, patterns in cls.SEVERITY_PATTERNS.items():
            if any(p in error_text for p in patterns):
                severity = sev
                break
        
        if isinstance(error, (ConnectionError, TimeoutError)):
            category = ErrorCategory.NETWORK
            severity = ErrorSeverity.MEDIUM
        elif isinstance(error, PermissionError):
            category = ErrorCategory.PERMISSION
            severity = ErrorSeverity.HIGH
        elif isinstance(error, FileNotFoundError):
            category = ErrorCategory.RESOURCE
            severity = ErrorSeverity.MEDIUM
        elif isinstance(error, (ValueError, TypeError)):
            category = ErrorCategory.VALIDATION
            severity = ErrorSeverity.LOW
        elif isinstance(error, MemoryError):
            category = ErrorCategory.SYSTEM
            severity = ErrorSeverity.CRITICAL
        
        return category, severity

class RetryStrategy:
    
    RETRY_CONFIG = {
        ErrorCategory.NETWORK: {"max_retries": 3, "delay": 5, "backoff": 2.0},
        ErrorCategory.TIMEOUT: {"max_retries": 2, "delay": 10, "backoff": 1.5},
        ErrorCategory.RESOURCE: {"max_retries": 1, "delay": 1, "backoff": 1.0},
        ErrorCategory.VALIDATION: {"max_retries": 0, "delay": 0, "backoff": 1.0},
        ErrorCategory.PERMISSION: {"max_retries": 0, "delay": 0, "backoff": 1.0},
        ErrorCategory.BUSINESS_LOGIC: {"max_retries": 0, "delay": 0, "backoff": 1.0},
        ErrorCategory.SYSTEM: {"max_retries": 1, "delay": 30, "backoff": 1.0},
        ErrorCategory.UNKNOWN: {"max_retries": 1, "delay": 5, "backoff": 2.0},
    }
    
    @classmethod
    def should_retry(cls, category: ErrorCategory, attempt: int) -> bool:
        config = cls.RETRY_CONFIG.get(category, cls.RETRY_CONFIG[ErrorCategory.UNKNOWN])
        return attempt < config["max_retries"]
    
    @classmethod
    def get_delay(cls, category: ErrorCategory, attempt: int) -> float:
        config = cls.RETRY_CONFIG.get(category, cls.RETRY_CONFIG[ErrorCategory.UNKNOWN])
        return config["delay"] * (config["backoff"] ** attempt)

class ErrorHandler:
    
    def __init__(self, log_dir: str = "./data/errors"):
        self.log_dir = log_dir
        self.errors: list[ErrorRecord] = []
        self.escalation_handlers: list[Callable] = []
        self.notification_handlers: list[Callable] = []
        
        os.makedirs(log_dir, exist_ok=True)
    
    def add_escalation_handler(self, handler: Callable):
        self.escalation_handlers.append(handler)
    
    def add_notification_handler(self, handler: Callable):
        self.notification_handlers.append(handler)
    
    async def handle(
        self,
        error: Exception,
        operation: Callable = None,
        context: dict = None,
        task_id: str = None,
        skill_name: str = None
    ) -> "ErrorResolution":
        import uuid
        
        category, severity = ErrorClassifier.classify(error, context)
        
        record = ErrorRecord(
            id=str(uuid.uuid4())[:8],
            timestamp=datetime.utcnow().isoformat(),
            category=category,
            severity=severity,
            message=str(error),
            details=traceback.format_exc(),
            context=context or {},
            task_id=task_id,
            skill_name=skill_name
        )
        
        self.errors.append(record)
        self._log_error(record)
        
        logger.warning(f"Error [{category.value}|{severity.value}]: {error}")
        
        if operation and RetryStrategy.should_retry(category, 0):
            resolution = await self._retry_operation(operation, record)
            if resolution.resolved:
                return resolution
        
        if severity == ErrorSeverity.CRITICAL:
            await self._escalate(record, "CRITICAL error requires immediate attention")
            
        elif severity == ErrorSeverity.HIGH:
            await self._notify(record, "High severity error occurred")
            
        return ErrorResolution(
            resolved=False,
            error_record=record,
            result=None
        )
    
    async def _retry_operation(
        self,
        operation: Callable,
        record: ErrorRecord
    ) -> "ErrorResolution":
        max_retries = RetryStrategy.RETRY_CONFIG.get(
            record.category, 
            RetryStrategy.RETRY_CONFIG[ErrorCategory.UNKNOWN]
        )["max_retries"]
        
        for attempt in range(max_retries):
            delay = RetryStrategy.get_delay(record.category, attempt)
            
            logger.info(f"Retrying operation (attempt {attempt + 1}/{max_retries}) after {delay}s")
            await asyncio.sleep(delay)
            
            record.retry_count = attempt + 1
            
            try:
                if asyncio.iscoroutinefunction(operation):
                    result = await operation()
                else:
                    result = operation()
                
                record.resolved = True
                record.resolution = f"Resolved after {attempt + 1} retries"
                self._log_error(record)
                
                return ErrorResolution(
                    resolved=True,
                    error_record=record,
                    result=result,
                    retry_count=attempt + 1
                )
                
            except Exception as e:
                logger.warning(f"Retry {attempt + 1} failed: {e}")
                record.message = str(e)
        
        record.resolution = f"Failed after {max_retries} retries"
        return ErrorResolution(resolved=False, error_record=record)
    
    async def _escalate(self, record: ErrorRecord, reason: str):
        record.escalated = True
        record.escalated_to = "admin"
        
        logger.error(f"ESCALATION: {reason} - {record.message}")
        
        for handler in self.escalation_handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(record, reason)
                else:
                    handler(record, reason)
            except Exception as e:
                logger.error(f"Escalation handler failed: {e}")
        
        self._log_error(record)
    
    async def _notify(self, record: ErrorRecord, message: str):
        logger.warning(f"NOTIFICATION: {message} - {record.message}")
        
        for handler in self.notification_handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(record, message)
                else:
                    handler(record, message)
            except Exception as e:
                logger.error(f"Notification handler failed: {e}")
    
    def _log_error(self, record: ErrorRecord):
        filepath = os.path.join(
            self.log_dir,
            f"{datetime.utcnow().strftime('%Y-%m-%d')}_errors.jsonl"
        )
        
        with open(filepath, "a") as f:
            f.write(json.dumps(record.to_dict()) + "\n")
    
    def get_recent_errors(self, limit: int = 50) -> list[ErrorRecord]:
        return self.errors[-limit:]
    
    def get_unresolved_errors(self) -> list[ErrorRecord]:
        return [e for e in self.errors if not e.resolved]
    
    def get_escalated_errors(self) -> list[ErrorRecord]:
        return [e for e in self.errors if e.escalated and not e.resolved]

@dataclass
class ErrorResolution:
    resolved: bool
    error_record: ErrorRecord
    result: Any = None
    retry_count: int = 0

_handler: Optional[ErrorHandler] = None

def get_error_handler() -> ErrorHandler:
    global _handler
    if _handler is None:
        _handler = ErrorHandler()
    return _handler

def with_error_handling(
    max_retries: int = 3,
    on_error: str = "retry"
):
    def decorator(func):
        async def wrapper(*args, **kwargs):
            handler = get_error_handler()
            
            async def operation():
                return await func(*args, **kwargs)
            
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                if on_error == "retry":
                    resolution = await handler.handle(
                        e, 
                        operation=operation,
                        context={"function": func.__name__, "args": str(args)}
                    )
                    if resolution.resolved:
                        return resolution.result
                raise
        
        return wrapper
    return decorator