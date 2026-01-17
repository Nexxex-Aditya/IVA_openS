from __future__ import annotations

import json
from typing import Any

def format_for_user(data: Any, context: str = "") -> str:
    if data is None:
        return "I couldn't find any results."
    
    if isinstance(data, str):
        return data
    
    if isinstance(data, dict):
        return format_dict_for_user(data, context)
    
    if isinstance(data, list):
        return format_list_for_user(data, context)
    
    return str(data)

def format_dict_for_user(data: dict[str, Any], context: str = "") -> str:
    
    if "error" in data and data.get("error"):
        error = data["error"]
        return f"⚠️ Something went wrong: {simplify_error(error)}"
    
    if "success" in data:
        if not data["success"]:
            error = data.get("error", "Unknown error")
            return f"❌ This didn't work: {simplify_error(error)}"
    
    if "result" in data:
        result = data["result"]
        
        if isinstance(result, list) and result and "name" in str(result[0]):
            return format_file_list(result)
        
        if isinstance(result, str) and "content" not in data:
            return f"📄 Here's what's in the file:\n\n{result[:2000]}"
        
        if isinstance(result, dict):
            if "exists" in result:
                exists = result["exists"]
                path = result.get("path", "the file")
                return f"{'✅ Yes' if exists else '❌ No'}, {path} {'exists' if exists else 'does not exist'}."
            
            if "name" in result and "size" in result:
                return format_file_info(result)
    
    if "summary" in data:
        summary = data["summary"]
        return f"📊 {summary}"
    
    if "columns" in data:
        return format_data_summary(data)
    
    return format_generic_dict(data)

def format_file_list(files: list[dict]) -> str:
    if not files:
        return "📁 The folder is empty."
    
    dirs = [f for f in files if f.get("type") == "directory"]
    regular_files = [f for f in files if f.get("type") != "directory"]
    
    lines = [f"📁 Found **{len(files)} items**:\n"]
    
    if dirs:
        lines.append("**Folders:**")
        for d in dirs[:10]:
            lines.append(f"  📂 {d['name']}")
        if len(dirs) > 10:
            lines.append(f"  ... and {len(dirs) - 10} more folders")
    
    if regular_files:
        lines.append("\n**Files:**")
        for f in regular_files[:15]:
            size = format_file_size(f.get("size", 0))
            lines.append(f"  📄 {f['name']} ({size})")
        if len(regular_files) > 15:
            lines.append(f"  ... and {len(regular_files) - 15} more files")
    
    return "\n".join(lines)

def format_file_info(info: dict) -> str:
    lines = [f"📄 **{info.get('name', 'File')}**\n"]
    
    if "size" in info:
        lines.append(f"- Size: {format_file_size(info['size'])}")
    
    if "type" in info:
        lines.append(f"- Type: {info['type'].title()}")
    
    if "modified" in info:
        lines.append(f"- Last modified: {info['modified'][:10]}")
    
    return "\n".join(lines)

def format_file_size(size: int) -> str:
    if size < 1024:
        return f"{size} bytes"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    elif size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    else:
        return f"{size / (1024 * 1024 * 1024):.1f} GB"

def format_data_summary(data: dict) -> str:
    lines = ["📊 **Data Summary**\n"]
    
    if "shape" in data:
        shape = data["shape"]
        lines.append(f"- **Rows:** {shape.get('rows', 'N/A'):,}")
        lines.append(f"- **Columns:** {shape.get('columns', 'N/A')}")
    
    if "columns" in data and isinstance(data["columns"], dict):
        lines.append("\n**Column Details:**")
        for name, info in list(data["columns"].items())[:10]:
            dtype = info.get("dtype", "unknown")
            null_pct = info.get("null", 0) / info.get("non_null", 1) * 100 if info.get("non_null") else 0
            lines.append(f"  - **{name}** ({dtype})")
            
            if "mean" in info:
                lines.append(f"    Average: {info['mean']:.2f}")
            if "min" in info and "max" in info:
                lines.append(f"    Range: {info['min']} to {info['max']}")
    
    return "\n".join(lines)

def format_list_for_user(data: list, context: str = "") -> str:
    if not data:
        return "No items found."
    
    if isinstance(data[0], dict):
        if "name" in data[0]:
            items = [d.get("name", str(d)) for d in data[:20]]
            result = "Found these items:\n" + "\n".join(f"• {item}" for item in items)
            if len(data) > 20:
                result += f"\n... and {len(data) - 20} more"
            return result
    
    items = [str(item) for item in data[:20]]
    result = "\n".join(f"• {item}" for item in items)
    if len(data) > 20:
        result += f"\n... and {len(data) - 20} more"
    
    return result

def format_generic_dict(data: dict) -> str:
    lines = []
    
    for key, value in data.items():
        if key.startswith("_"):
            continue
        
        display_key = key.replace("_", " ").title()
        
        if isinstance(value, bool):
            display_value = "Yes" if value else "No"
        elif isinstance(value, (int, float)):
            if isinstance(value, float):
                display_value = f"{value:.2f}"
            else:
                display_value = f"{value:,}"
        elif isinstance(value, list):
            if len(value) <= 5:
                display_value = ", ".join(str(v) for v in value)
            else:
                display_value = f"{len(value)} items"
        elif isinstance(value, dict):
            display_value = f"{len(value)} properties"
        else:
            display_value = str(value)[:100]
        
        lines.append(f"**{display_key}:** {display_value}")
    
    return "\n".join(lines) if lines else "No details available."

def simplify_error(error: str) -> str:
    simplifications = {
        "FileNotFoundError": "I couldn't find that file",
        "PermissionError": "I don't have permission to access that",
        "Connection refused": "I couldn't connect to the service",
        "timeout": "The operation took too long",
        "JSONDecodeError": "The file format wasn't what I expected",
        "No such file or directory": "That file or folder doesn't exist",
    }
    
    for pattern, simple in simplifications.items():
        if pattern.lower() in error.lower():
            return simple
    
    if len(error) > 200:
        return error[:200] + "..."
    
    return error