from __future__ import annotations

import ast
import io
import sys
import traceback
from contextlib import redirect_stdout, redirect_stderr
from typing import Any, Optional
import threading
import queue

SAFE_BUILTINS = {
    'abs': abs,
    'all': all,
    'any': any,
    'bool': bool,
    'dict': dict,
    'enumerate': enumerate,
    'filter': filter,
    'float': float,
    'int': int,
    'len': len,
    'list': list,
    'map': map,
    'max': max,
    'min': min,
    'print': print,
    'range': range,
    'reversed': reversed,
    'round': round,
    'set': set,
    'sorted': sorted,
    'str': str,
    'sum': sum,
    'tuple': tuple,
    'type': type,
    'zip': zip,
    'True': True,
    'False': False,
    'None': None,
}

ALLOWED_MODULES = {
    'math',
    'datetime',
    'json',
    're',
    'collections',
    'itertools',
    'functools',
    'statistics',
    'decimal',
    'fractions',
    'random',
    'string',
    'textwrap',
    'csv',
}

OPTIONAL_MODULES = {
    'pandas',
    'numpy',
}

class CodeExecutionError(Exception):
    pass

class SafeImporter:
    
    def __init__(self, allowed_modules: set[str]):
        self.allowed_modules = allowed_modules
    
    def __call__(self, name: str, *args, **kwargs):
        if name not in self.allowed_modules:
            raise ImportError(f"Import of '{name}' is not allowed for security reasons")
        return __builtins__['__import__'](name, *args, **kwargs)

def validate_code(code: str) -> tuple[bool, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"Syntax error: {e}"
    
    dangerous_patterns = []
    
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                if node.func.id in ['eval', 'exec', 'compile', 'open', '__import__']:
                    dangerous_patterns.append(f"Dangerous function: {node.func.id}")
            elif isinstance(node.func, ast.Attribute):
                if node.func.attr in ['system', 'popen', 'spawn', 'fork']:
                    dangerous_patterns.append(f"Dangerous method: {node.func.attr}")
        
        if isinstance(node, ast.Attribute):
            if node.attr in ['__class__', '__bases__', '__subclasses__', '__globals__']:
                dangerous_patterns.append(f"Dangerous attribute: {node.attr}")
    
    if dangerous_patterns:
        return False, "Security violation: " + "; ".join(dangerous_patterns)
    
    return True, ""

def create_safe_globals(variables: dict[str, Any] = None) -> dict[str, Any]:
    safe_globals = {
        '__builtins__': SAFE_BUILTINS.copy(),
    }
    
    allowed = ALLOWED_MODULES.copy()
    
    for mod in OPTIONAL_MODULES:
        try:
            __import__(mod)
            allowed.add(mod)
        except ImportError:
            pass
    
    safe_globals['__builtins__']['__import__'] = SafeImporter(allowed)
    
    try:
        import math
        safe_globals['math'] = math
    except ImportError:
        pass
    
    try:
        import datetime
        safe_globals['datetime'] = datetime
    except ImportError:
        pass
    
    try:
        import json
        safe_globals['json'] = json
    except ImportError:
        pass
    
    try:
        import re
        safe_globals['re'] = re
    except ImportError:
        pass
    
    try:
        import pandas as pd
        safe_globals['pd'] = pd
        safe_globals['pandas'] = pd
    except ImportError:
        pass
    
    try:
        import numpy as np
        safe_globals['np'] = np
        safe_globals['numpy'] = np
    except ImportError:
        pass
    
    if variables:
        safe_globals.update(variables)
    
    return safe_globals

def execute_with_timeout(code: str, globals_dict: dict, timeout: int) -> tuple[Any, str, str]:
    result_queue = queue.Queue()
    
    def run_code():
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        
        try:
            with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
                exec_result = exec(code, globals_dict)
                
                try:
                    tree = ast.parse(code)
                    if tree.body and isinstance(tree.body[-1], ast.Expr):
                        last_expr = ast.Expression(tree.body[-1].value)
                        compiled = compile(last_expr, '<expr>', 'eval')
                        exec_result = eval(compiled, globals_dict)
                except:
                    pass
                
                result_queue.put({
                    'success': True,
                    'result': exec_result,
                    'stdout': stdout_capture.getvalue(),
                    'stderr': stderr_capture.getvalue()
                })
        except Exception as e:
            result_queue.put({
                'success': False,
                'error': str(e),
                'traceback': traceback.format_exc(),
                'stdout': stdout_capture.getvalue(),
                'stderr': stderr_capture.getvalue()
            })
    
    thread = threading.Thread(target=run_code, daemon=True)
    thread.start()
    thread.join(timeout=timeout)
    
    if thread.is_alive():
        return None, "", "Execution timed out after {} seconds".format(timeout)
    
    try:
        return result_queue.get_nowait(), "", ""
    except queue.Empty:
        return None, "", "No result from execution"

async def execute_code(
    code: str,
    timeout: int = 30,
    variables: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    is_safe, error = validate_code(code)
    if not is_safe:
        return {
            "success": False,
            "result": None,
            "output": "",
            "error": error
        }
    
    safe_globals = create_safe_globals(variables or {})
    
    result, stdout, stderr = execute_with_timeout(code, safe_globals, timeout)
    
    if stderr:
        return {
            "success": False,
            "result": None,
            "output": stdout,
            "error": stderr
        }
    
    if result is None:
        return {
            "success": False,
            "result": None,
            "output": "",
            "error": "Execution failed"
        }
    
    if isinstance(result, dict):
        if result.get('success'):
            output_parts = []
            if result.get('stdout'):
                output_parts.append(result['stdout'])
            if result.get('result') is not None:
                output_parts.append(f"Result: {result['result']}")
            
            return {
                "success": True,
                "result": result.get('result'),
                "output": "\n".join(output_parts) if output_parts else "Code executed successfully",
                "error": None
            }
        else:
            return {
                "success": False,
                "result": None,
                "output": result.get('stdout', ''),
                "error": result.get('error', 'Unknown error')
            }
    
    return {
        "success": True,
        "result": result,
        "output": str(result) if result else "Code executed successfully",
        "error": None
    }

async def validate_python(code: str) -> dict[str, Any]:
    errors = []
    warnings = []
    
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return {
            "is_valid": False,
            "errors": [f"Syntax error at line {e.lineno}: {e.msg}"],
            "warnings": []
        }
    
    is_safe, security_error = validate_code(code)
    if not is_safe:
        errors.append(security_error)
    
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in SAFE_BUILTINS and node.id not in ['pd', 'np', 'math', 'datetime', 'json', 're']:
                warnings.append(f"Variable '{node.id}' may not be defined")
    
    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings[:5]
    }

async def calculate(expression: str) -> dict[str, Any]:
    code = f"result = {expression}\nresult"
    return await execute_code(code, timeout=5)