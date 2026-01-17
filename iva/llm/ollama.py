from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from iva.llm.base import BaseLLM, LLMResponse, Message, Tool, ToolCall

logger = logging.getLogger(__name__)

class OllamaLLM(BaseLLM):
    
    def __init__(
        self,
        model: str = "auto",
        host: str = "http://localhost:11434",
        timeout: int = 120,
        **kwargs
    ):
        super().__init__(model, **kwargs)
        self.host = host.rstrip("/")
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
        self._model_verified = False
    
    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.host,
                timeout=httpx.Timeout(self.timeout, connect=10.0)
            )
        return self._client
    
    async def _ensure_model(self):
        if self._model_verified:
            return
        
        try:
            available_models = await self.list_models()
            
            if not available_models:
                logger.warning("No models found in Ollama. Please run: ollama pull <model>")
                self._model_verified = True
                return
            
            if self.model == "auto" or self.model not in available_models:
                old_model = self.model
                self.model = available_models[0]
                if old_model != "auto":
                    logger.info(f"Model '{old_model}' not found. Using '{self.model}' instead.")
                else:
                    logger.info(f"Auto-detected model: {self.model}")
            
            self._model_verified = True
        except Exception as e:
            logger.warning(f"Could not verify model: {e}")
            self._model_verified = True
    
    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()
    
    def _convert_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        ollama_messages = []
        for msg in messages:
            ollama_msg = {
                "role": msg.role,
                "content": msg.content
            }
            if msg.role == "tool" and msg.name:
                ollama_msg["role"] = "assistant"
                ollama_msg["content"] = f"Tool result from {msg.name}: {msg.content}"
            
            ollama_messages.append(ollama_msg)
        
        return ollama_messages
    
    def _convert_tools(self, tools: list[Tool]) -> list[dict[str, Any]]:
        return [tool.to_dict() for tool in tools]
    
    def _parse_tool_calls(self, response_content: str) -> list[ToolCall]:
        tool_calls = []
        
        try:
            import re
            json_pattern = r'\{[^{}]*"(?:tool|function|name)"[^{}]*\}'
            matches = re.findall(json_pattern, response_content, re.DOTALL)
            
            for match in matches:
                try:
                    data = json.loads(match)
                    name = data.get("tool") or data.get("function") or data.get("name", "")
                    args = data.get("arguments") or data.get("params") or data.get("input", {})
                    
                    if name:
                        if isinstance(args, str):
                            try:
                                args = json.loads(args)
                            except json.JSONDecodeError:
                                args = {"input": args}
                        
                        tool_calls.append(ToolCall(
                            name=name,
                            arguments=args if isinstance(args, dict) else {}
                        ))
                except json.JSONDecodeError:
                    continue
        except Exception as e:
            logger.debug(f"Error parsing tool calls: {e}")
        
        return tool_calls
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True
    )
    async def generate(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        stop: Optional[list[str]] = None,
        **kwargs
    ) -> LLMResponse:
        await self._ensure_model()
        client = await self._get_client()
        
        ollama_messages = self._convert_messages(messages)
        
        payload = {
            "model": self.model,
            "messages": ollama_messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            }
        }
        
        if stop:
            payload["options"]["stop"] = stop
        
        logger.debug(f"Sending request to Ollama: model={self.model}")
        
        response = await client.post("/api/chat", json=payload)
        response.raise_for_status()
        
        data = response.json()
        
        content = data.get("message", {}).get("content", "")
        
        return LLMResponse(
            content=content,
            model=self.model,
            finish_reason=data.get("done_reason", "stop"),
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
                "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
            },
            raw_response=data
        )
    
    async def generate_with_tools(
        self,
        messages: list[Message],
        tools: list[Tool],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        **kwargs
    ) -> LLMResponse:
        await self._ensure_model()
        client = await self._get_client()
        
        ollama_messages = self._convert_messages(messages)
        ollama_tools = self._convert_tools(tools)
        
        payload = {
            "model": self.model,
            "messages": ollama_messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            }
        }
        
        payload["tools"] = ollama_tools
        
        tool_system_addition = self._format_tools_for_prompt(tools)
        if ollama_messages and ollama_messages[0]["role"] == "system":
            ollama_messages[0]["content"] += tool_system_addition
        else:
            ollama_messages.insert(0, {
                "role": "system",
                "content": f"You are a helpful AI assistant.{tool_system_addition}"
            })
        
        logger.debug(f"Sending request to Ollama with {len(tools)} tools")
        
        response = await client.post("/api/chat", json=payload)
        response.raise_for_status()
        
        data = response.json()
        content = data.get("message", {}).get("content", "")
        
        tool_calls = []
        if "tool_calls" in data.get("message", {}):
            for tc in data["message"]["tool_calls"]:
                tool_calls.append(ToolCall(
                    name=tc.get("function", {}).get("name", ""),
                    arguments=tc.get("function", {}).get("arguments", {}),
                    id=tc.get("id")
                ))
        else:
            tool_calls = self._parse_tool_calls(content)
        
        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            model=self.model,
            finish_reason="tool_calls" if tool_calls else "stop",
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
            },
            raw_response=data
        )
    
    def _format_tools_for_prompt(self, tools: list[Tool]) -> str:
        if not tools:
            return ""
        
        prompt = "\n\n## Available Tools\n\n"
        prompt += "You can use these tools by responding with JSON in this format:\n"
        prompt += '```json\n{"tool": "tool_name", "arguments": {"arg1": "value1"}}\n```\n\n'
        
        for tool in tools:
            prompt += f"### {tool.name}\n"
            prompt += f"{tool.description}\n"
            prompt += f"Parameters: {json.dumps(tool.parameters, indent=2)}\n\n"
        
        return prompt
    
    async def stream(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        **kwargs
    ) -> AsyncIterator[str]:
        await self._ensure_model()
        client = await self._get_client()
        
        ollama_messages = self._convert_messages(messages)
        
        payload = {
            "model": self.model,
            "messages": ollama_messages,
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            }
        }
        
        async with client.stream("POST", "/api/chat", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    try:
                        data = json.loads(line)
                        if "message" in data and "content" in data["message"]:
                            yield data["message"]["content"]
                    except json.JSONDecodeError:
                        continue
    
    async def is_available(self) -> bool:
        try:
            client = await self._get_client()
            response = await client.get("/api/tags")
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"Ollama not available: {e}")
            return False
    
    async def list_models(self) -> list[str]:
        try:
            client = await self._get_client()
            response = await client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
            return [model["name"] for model in data.get("models", [])]
        except Exception as e:
            logger.error(f"Failed to list Ollama models: {e}")
            return []