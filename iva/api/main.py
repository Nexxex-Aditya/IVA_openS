from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from iva.config import get_config
from iva.core.brain import Brain
from iva.llm.registry import get_llm
from iva.skills.registry import get_registry

logger = logging.getLogger(__name__)

_brain: Brain | None = None

def get_brain() -> Brain:
    global _brain
    if _brain is None:
        _brain = Brain()
    return _brain

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("IVA API starting up...")
    
    config = get_config()
    
    logger.info("Loading skills...")
    get_registry().load()
    
    logger.info("Checking LLM connection...")
    llm = get_llm()
    if await llm.is_available():
        models = await llm.list_models()
        logger.info(f"LLM available with {len(models)} models")
    else:
        logger.warning("LLM not available - some features may not work")
    
    logger.info("Initializing brain...")
    get_brain()
    
    logger.info("IVA API ready!")
    
    yield
    
    logger.info("IVA API shutting down...")

def create_app() -> FastAPI:
    config = get_config()
    
    app = FastAPI(
        title="IVA - Brain OS for Local LLMs",
        description="Making small language models smart through architecture",
        version="0.1.0",
        lifespan=lifespan
    )
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    from iva.api.routes import chat, skills, memory, auth, scheduler, rules, system, agents, vision, recording
    
    app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
    app.include_router(chat.router, prefix="/api", tags=["chat"])
    app.include_router(skills.router, prefix="/api/skills", tags=["skills"])
    app.include_router(memory.router, prefix="/api/memory", tags=["memory"])
    app.include_router(scheduler.router, prefix="/api/scheduler", tags=["scheduler"])
    app.include_router(rules.router, prefix="/api/rules", tags=["rules"])
    app.include_router(system.router, prefix="/api/system", tags=["system"])
    app.include_router(agents.router, prefix="/api/agents", tags=["agents"])
    app.include_router(vision.router, prefix="/api/vision", tags=["vision"])
    app.include_router(recording.router, prefix="/api/recording", tags=["recording"])
    
    @app.get("/")
    async def root():
        return {
            "name": "IVA - Brain OS",
            "version": "0.1.0",
            "status": "running"
        }
    
    @app.get("/health")
    async def health():
        llm = get_llm()
        llm_available = await llm.is_available()
        
        return {
            "status": "healthy" if llm_available else "degraded",
            "llm_available": llm_available,
            "skills_loaded": len(get_registry().list_names())
        }
    
    return app

app = create_app()

def run_server():
    import uvicorn
    
    config = get_config()
    
    uvicorn.run(
        "iva.api.main:app",
        host=config.api.host,
        port=config.api.port,
        reload=True,
        log_level="info"
    )

if __name__ == "__main__":
    run_server()