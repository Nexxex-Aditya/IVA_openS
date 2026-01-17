from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

class FileAccessSandbox:
    
    DEFAULT_ALLOWED_DIRS = [
        "data",
        "user_files",
        "uploads",
    ]
    
    BLOCKED_EXTENSIONS = {
        '.exe', '.dll', '.so', '.sh', '.bat', '.cmd', '.ps1',
        '.vbs', '.js', '.jar', '.msi', '.app', '.scr'
    }
    
    MAX_READ_SIZE = 50 * 1024 * 1024
    MAX_WRITE_SIZE = 10 * 1024 * 1024
    
    def __init__(
        self,
        allowed_dirs: Optional[list[str]] = None,
        base_dir: Optional[str] = None
    ):
        self.base_dir = Path(base_dir or os.getcwd()).resolve()
        
        if allowed_dirs:
            self.allowed_dirs = [
                (self.base_dir / d).resolve() for d in allowed_dirs
            ]
        else:
            self.allowed_dirs = [
                (self.base_dir / d).resolve() for d in self.DEFAULT_ALLOWED_DIRS
            ]
        
        for dir_path in self.allowed_dirs:
            dir_path.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Sandbox initialized with {len(self.allowed_dirs)} allowed directories")
    
    def is_path_allowed(self, path: str) -> tuple[bool, str]:
        try:
            resolved = Path(path).resolve()
            
            for allowed_dir in self.allowed_dirs:
                try:
                    resolved.relative_to(allowed_dir)
                    return True, ""
                except ValueError:
                    continue
            
            try:
                resolved.relative_to(self.base_dir)
                sensitive = ['iva', 'config', '.git', 'venv', 'node_modules']
                if not any(s in str(resolved) for s in sensitive):
                    return True, ""
            except ValueError:
                pass
            
            return False, f"Access denied: {path} is outside allowed directories"
            
        except Exception as e:
            return False, f"Invalid path: {e}"
    
    def validate_read(self, path: str) -> tuple[bool, str]:
        allowed, error = self.is_path_allowed(path)
        if not allowed:
            return False, error
        
        resolved = Path(path).resolve()
        
        if not resolved.exists():
            return False, f"File not found: {path}"
        
        if not resolved.is_file():
            return False, f"Not a file: {path}"
        
        size = resolved.stat().st_size
        if size > self.MAX_READ_SIZE:
            return False, f"File too large ({size} bytes, max {self.MAX_READ_SIZE})"
        
        return True, ""
    
    def validate_write(
        self,
        path: str,
        content_size: int = 0
    ) -> tuple[bool, str]:
        allowed, error = self.is_path_allowed(path)
        if not allowed:
            return False, error
        
        resolved = Path(path).resolve()
        
        ext = resolved.suffix.lower()
        if ext in self.BLOCKED_EXTENSIONS:
            return False, f"File type not allowed: {ext}"
        
        if content_size > self.MAX_WRITE_SIZE:
            return False, f"Content too large ({content_size} bytes, max {self.MAX_WRITE_SIZE})"
        
        parent = resolved.parent
        if not parent.exists():
            try:
                parent.mkdir(parents=True, exist_ok=True)
            except PermissionError:
                return False, f"Cannot create directory: {parent}"
        
        return True, ""
    
    def validate_list(self, path: str) -> tuple[bool, str]:
        allowed, error = self.is_path_allowed(path)
        if not allowed:
            return False, error
        
        resolved = Path(path).resolve()
        
        if not resolved.exists():
            return False, f"Directory not found: {path}"
        
        if not resolved.is_dir():
            return False, f"Not a directory: {path}"
        
        return True, ""
    
    def get_safe_path(self, user_path: str) -> Optional[Path]:
        allowed, _ = self.is_path_allowed(user_path)
        if allowed:
            return Path(user_path).resolve()
        return None
    
    def add_allowed_directory(self, directory: str):
        dir_path = (self.base_dir / directory).resolve()
        dir_path.mkdir(parents=True, exist_ok=True)
        self.allowed_dirs.append(dir_path)
        logger.info(f"Added allowed directory: {dir_path}")

_sandbox: Optional[FileAccessSandbox] = None

def get_sandbox() -> FileAccessSandbox:
    global _sandbox
    if _sandbox is None:
        _sandbox = FileAccessSandbox()
    return _sandbox

def configure_sandbox(allowed_dirs: list[str], base_dir: Optional[str] = None):
    global _sandbox
    _sandbox = FileAccessSandbox(allowed_dirs, base_dir)