from __future__ import annotations

import logging
from typing import Optional, Type

from iva.config import get_config
from iva.llm.base import BaseLLM

logger = logging.getLogger(__name__)

_BACKENDS: dict[str, Type[BaseLLM]] = {}

_INSTANCES: dict[str, BaseLLM] = {}

def register_backend(name: str, backend_class: Type[BaseLLM]):
    _BACKENDS[name.lower()] = backend_class
    logger.debug(f"Registered LLM backend: {name}")

def get_backend(name: str) -> Optional[Type[BaseLLM]]:
    return _BACKENDS.get(name.lower())

def list_backends() -> list[str]:
    return list(_BACKENDS.keys())

def get_llm(
    backend: Optional[str] = None,
    model: Optional[str] = None,
    **kwargs
) -> BaseLLM:
    config = get_config()
    
    backend = backend or config.llm.backend
    model = model or config.llm.model
    
    cache_key = f"{backend}:{model}"
    
    if cache_key in _INSTANCES:
        return _INSTANCES[cache_key]
    
    backend_class = get_backend(backend)
    if not backend_class:
        raise ValueError(f"Unknown LLM backend: {backend}. Available: {list_backends()}")
    
    llm_config = {
        "model": model,
        "host": config.llm.ollama_host,
        "timeout": config.llm.timeout,
        **kwargs
    }
    
    instance = backend_class(**llm_config)
    _INSTANCES[cache_key] = instance
    
    logger.info(f"Created LLM instance: {backend}:{model}")
    return instance

async def list_models(backend: Optional[str] = None) -> list[str]:
    config = get_config()
    backend = backend or config.llm.backend
    
    llm = get_llm(backend=backend)
    return await llm.list_models()

def clear_cache():
    global _INSTANCES
    _INSTANCES = {}

def _register_builtin_backends():
    try:
        from iva.llm.ollama import OllamaLLM
        register_backend("ollama", OllamaLLM)
    except ImportError as e:
        logger.warning(f"Could not register Ollama backend: {e}")
    
    try:
        from iva.llm.lmstudio import LMStudioLLM
        register_backend("lmstudio", LMStudioLLM)
    except ImportError as e:
        logger.warning(f"Could not register LM Studio backend: {e}")
    
    try:
        from iva.llm.llamacpp import LlamaCppLLM
        register_backend("llamacpp", LlamaCppLLM)
    except ImportError as e:
        logger.warning(f"Could not register llama.cpp backend: {e}")

_register_builtin_backends()