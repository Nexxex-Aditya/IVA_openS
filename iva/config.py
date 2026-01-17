from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

class LLMConfig(BaseModel):
    backend: str = "ollama"
    model: str = "qwen2.5:1.5b"
    ollama_host: str = "http://localhost:11434"
    temperature: float = 0.7
    max_tokens: int = 2048
    timeout: int = 120

class MemoryConfig(BaseModel):
    learning_mode: str = "global"
    db_path: str = "./data/iva.db"
    vector_path: str = "./data/vectors"
    embedding_model: str = "all-MiniLM-L6-v2"
    retrieval_top_k: int = 5
    max_conversation_turns: int = 20

class SkillsConfig(BaseModel):
    builtin_path: str = "./iva/skills/builtin"
    user_path: str = "./user_skills"
    hot_reload: bool = True
    execution_timeout: int = 60

class BrainConfig(BaseModel):
    max_planning_steps: int = 10
    max_retries: int = 3
    learn_from_tasks: bool = True
    verification_mode: str = "auto"

class APIConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    rate_limit: int = 0
    websocket_enabled: bool = True

class LoggingConfig(BaseModel):
    level: str = "INFO"
    format: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    file: Optional[str] = None
    rich_console: bool = True

class Config(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    skills: SkillsConfig = Field(default_factory=SkillsConfig)
    brain: BrainConfig = Field(default_factory=BrainConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    
    @classmethod
    def load(cls, config_path: Optional[str | Path] = None) -> "Config":
        if config_path:
            path = Path(config_path)
        elif os.environ.get("IVA_CONFIG"):
            path = Path(os.environ["IVA_CONFIG"])
        elif Path("config/local.yaml").exists():
            path = Path("config/local.yaml")
        else:
            path = Path("config/default.yaml")
        
        config_data: dict[str, Any] = {}
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                config_data = yaml.safe_load(f) or {}
        
        config_data = cls._apply_env_overrides(config_data)
        
        return cls(**config_data)
    
    @staticmethod
    def _apply_env_overrides(config_data: dict[str, Any]) -> dict[str, Any]:
        if os.environ.get("IVA_LLM_BACKEND"):
            config_data.setdefault("llm", {})["backend"] = os.environ["IVA_LLM_BACKEND"]
        if os.environ.get("IVA_LLM_MODEL"):
            config_data.setdefault("llm", {})["model"] = os.environ["IVA_LLM_MODEL"]
        if os.environ.get("OLLAMA_HOST"):
            config_data.setdefault("llm", {})["ollama_host"] = os.environ["OLLAMA_HOST"]
        
        if os.environ.get("IVA_LEARNING_MODE"):
            config_data.setdefault("memory", {})["learning_mode"] = os.environ["IVA_LEARNING_MODE"]
        if os.environ.get("IVA_DB_PATH"):
            config_data.setdefault("memory", {})["db_path"] = os.environ["IVA_DB_PATH"]
        
        if os.environ.get("IVA_API_HOST"):
            config_data.setdefault("api", {})["host"] = os.environ["IVA_API_HOST"]
        if os.environ.get("IVA_API_PORT"):
            config_data.setdefault("api", {})["port"] = int(os.environ["IVA_API_PORT"])
        
        return config_data

_config: Optional[Config] = None

def get_config() -> Config:
    global _config
    if _config is None:
        _config = Config.load()
    return _config

def reload_config(config_path: Optional[str | Path] = None) -> Config:
    global _config
    _config = Config.load(config_path)
    return _config