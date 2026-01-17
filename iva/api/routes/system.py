from __future__ import annotations

import os
import platform
import psutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from iva.config import get_config
from iva.llm.registry import get_llm
from iva.skills.registry import get_registry

router = APIRouter()

class SystemStatus(BaseModel):
    status: str
    version: str
    uptime: str
    platform: str
    python_version: str
    memory_usage: dict
    cpu_percent: float
    llm_status: str
    llm_model: str
    skills_loaded: int
    scheduler_running: bool

class SetupStatus(BaseModel):
    is_configured: bool
    has_llm: bool
    has_skills: bool
    has_admin: bool
    steps_completed: list[str]
    next_step: Optional[str]

@router.get("/status")
async def get_system_status() -> SystemStatus:
    config = get_config()
    
    llm = get_llm()
    llm_available = await llm.is_available()
    
    memory = psutil.virtual_memory()
    
    try:
        from iva.scheduler import get_scheduler
        scheduler = get_scheduler()
        scheduler_running = scheduler.running
    except:
        scheduler_running = False
    
    return SystemStatus(
        status="running",
        version="0.1.0",
        uptime=str(datetime.now()),
        platform=f"{platform.system()} {platform.release()}",
        python_version=platform.python_version(),
        memory_usage={
            "total_gb": round(memory.total / (1024**3), 2),
            "used_gb": round(memory.used / (1024**3), 2),
            "percent": memory.percent
        },
        cpu_percent=psutil.cpu_percent(),
        llm_status="connected" if llm_available else "disconnected",
        llm_model=config.llm.model,
        skills_loaded=len(get_registry().list_names()),
        scheduler_running=scheduler_running
    )

@router.get("/setup/status")
async def get_setup_status() -> SetupStatus:
    config = get_config()
    steps_completed = []
    
    llm = get_llm()
    has_llm = await llm.is_available()
    if has_llm:
        steps_completed.append("llm_configured")
    
    has_skills = len(get_registry().list_names()) > 0
    if has_skills:
        steps_completed.append("skills_loaded")
    
    has_admin = False
    try:
        from iva.auth.manager import get_auth_manager
        auth = get_auth_manager()
        await auth._ensure_initialized()
        has_admin = True
        steps_completed.append("admin_created")
    except:
        pass
    
    next_step = None
    if not has_llm:
        next_step = "configure_llm"
    elif not has_admin:
        next_step = "create_admin"
    elif not has_skills:
        next_step = "load_skills"
    
    return SetupStatus(
        is_configured=has_llm and has_skills and has_admin,
        has_llm=has_llm,
        has_skills=has_skills,
        has_admin=has_admin,
        steps_completed=steps_completed,
        next_step=next_step
    )

@router.get("/logs")
async def get_recent_logs(
    limit: int = 100,
    level: str = "INFO"
) -> dict:
    logs_dir = Path("./logs")
    logs = []
    
    if logs_dir.exists():
        log_files = sorted(logs_dir.glob("*.log"), reverse=True)
        if log_files:
            with open(log_files[0], "r") as f:
                lines = f.readlines()[-limit:]
                logs = [line.strip() for line in lines if level in line]
    
    return {
        "log_count": len(logs),
        "logs": logs,
        "log_level": level
    }

@router.get("/activity")
async def get_recent_activity(limit: int = 50) -> dict:
    from iva.memory.working import WorkingMemory
    
    return {
        "activities": [],
        "total_tasks_today": 0,
        "skills_used": [],
        "message": "Activity tracking will show recent work here"
    }

@router.get("/jobs")
async def get_scheduled_jobs() -> dict:
    try:
        from iva.scheduler import get_scheduler
        scheduler = get_scheduler()
        jobs = scheduler.list_jobs()
        
        return {
            "scheduler_running": scheduler.running,
            "job_count": len(jobs),
            "jobs": [
                {
                    "id": j.id,
                    "name": j.name,
                    "next_run": j.next_run,
                    "enabled": j.enabled,
                    "run_count": j.run_count,
                    "error_count": j.error_count
                }
                for j in jobs[:20]
            ]
        }
    except Exception as e:
        return {
            "scheduler_running": False,
            "job_count": 0,
            "jobs": [],
            "error": str(e)
        }

@router.get("/installation")
async def get_installation_info() -> dict:
    return {
        "github_url": "https://github.com/Nexxex-Aditya/IVA",
        "version": "0.1.0",
        "quick_install": {
            "windows": "scripts/install.bat",
            "linux_mac": "bash scripts/install.sh"
        },
        "requirements": [
            "Python 3.10+",
            "Ollama (or any local LLM)",
            "4GB+ RAM recommended"
        ],
        "steps": [
            {
                "step": 1,
                "title": "Clone Repository",
                "command": "git clone https://github.com/Nexxex-Aditya/IVA.git"
            },
            {
                "step": 2,
                "title": "Install Dependencies",
                "command": "pip install -r requirements.txt"
            },
            {
                "step": 3,
                "title": "Install Ollama",
                "command": "# Download from https://ollama.com"
            },
            {
                "step": 4,
                "title": "Pull a Model",
                "command": "ollama pull qwen2.5:1.5b"
            },
            {
                "step": 5,
                "title": "Start IVA",
                "command": "python -m uvicorn iva.api.main:app --reload"
            }
        ]
    }

@router.post("/setup/llm")
async def setup_llm(
    backend: str = "ollama",
    model: str = "qwen2.5:1.5b",
    host: str = "http://localhost:11434"
) -> dict:
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{host}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get("models", [])
                return {
                    "success": True,
                    "message": f"Connected to {backend}",
                    "available_models": [m["name"] for m in models]
                }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "suggestion": "Make sure Ollama is running: ollama serve"
        }
    
    return {"success": False, "error": "Could not connect to LLM"}

@router.get("/config")
async def get_current_config() -> dict:
    config = get_config()
    
    return {
        "llm": {
            "backend": config.llm.backend,
            "model": config.llm.model,
            "host": config.llm.ollama_host
        },
        "memory": {
            "learning_mode": config.memory.learning_mode,
            "max_turns": config.memory.max_conversation_turns
        },
        "brain": {
            "max_planning_steps": config.brain.max_planning_steps,
            "max_retries": config.brain.max_retries
        },
        "api": {
            "port": config.api.port
        }
    }