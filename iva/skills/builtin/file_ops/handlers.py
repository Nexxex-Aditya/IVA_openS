from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

def execute_file_operation(
    operation: str,
    path: str,
    content: str = "",
    encoding: str = "utf-8"
) -> dict[str, Any]:
    try:
        p = Path(path)
        
        if operation == "read":
            return _read_file(p, encoding)
        elif operation == "write":
            return _write_file(p, content, encoding)
        elif operation == "list":
            return _list_directory(p)
        elif operation == "info":
            return _get_info(p)
        elif operation == "exists":
            return _check_exists(p)
        else:
            return {
                "result": None,
                "success": False,
                "error": f"Unknown operation: {operation}"
            }
    except Exception as e:
        return {
            "result": None,
            "success": False,
            "error": str(e)
        }

def _read_file(path: Path, encoding: str) -> dict[str, Any]:
    if not path.exists():
        return {
            "result": None,
            "success": False,
            "error": f"File not found: {path}"
        }
    
    if not path.is_file():
        return {
            "result": None,
            "success": False,
            "error": f"Not a file: {path}"
        }
    
    if path.stat().st_size > 10 * 1024 * 1024:
        return {
            "result": None,
            "success": False,
            "error": "File too large (>10MB)"
        }
    
    content = path.read_text(encoding=encoding)
    
    return {
        "result": content,
        "success": True,
        "error": None,
        "bytes": len(content.encode(encoding)),
        "lines": content.count("\n") + 1
    }

def _write_file(path: Path, content: str, encoding: str) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    
    path.write_text(content, encoding=encoding)
    
    return {
        "result": f"Written {len(content)} characters to {path}",
        "success": True,
        "error": None,
        "bytes_written": len(content.encode(encoding))
    }

def _list_directory(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "result": None,
            "success": False,
            "error": f"Directory not found: {path}"
        }
    
    if not path.is_dir():
        return {
            "result": None,
            "success": False,
            "error": f"Not a directory: {path}"
        }
    
    items = []
    for item in path.iterdir():
        stat = item.stat()
        items.append({
            "name": item.name,
            "type": "directory" if item.is_dir() else "file",
            "size": stat.st_size if item.is_file() else None,
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    
    items.sort(key=lambda x: (x["type"] != "directory", x["name"].lower()))
    
    return {
        "result": items,
        "success": True,
        "error": None,
        "count": len(items),
        "path": str(path.absolute())
    }

def _get_info(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "result": None,
            "success": False,
            "error": f"Path not found: {path}"
        }
    
    stat = path.stat()
    
    info = {
        "name": path.name,
        "path": str(path.absolute()),
        "type": "directory" if path.is_dir() else "file",
        "size": stat.st_size,
        "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        "accessed": datetime.fromtimestamp(stat.st_atime).isoformat(),
    }
    
    if path.is_file():
        info["extension"] = path.suffix
    
    if path.is_dir():
        try:
            info["item_count"] = len(list(path.iterdir()))
        except PermissionError:
            info["item_count"] = None
    
    return {
        "result": info,
        "success": True,
        "error": None
    }

def _check_exists(path: Path) -> dict[str, Any]:
    exists = path.exists()
    
    result = {
        "exists": exists,
        "path": str(path.absolute())
    }
    
    if exists:
        result["type"] = "directory" if path.is_dir() else "file"
    
    return {
        "result": result,
        "success": True,
        "error": None
    }