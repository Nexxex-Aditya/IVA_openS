from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from iva.llm.base import BaseLLM, LLMResponse, Message, Tool, ToolCall

logger = logging.getLogger(__name__)

class LMStudioLLM(BaseLLM):
    
    def __init__(
        self,
        model: str = "local-model",
        host: str = "http://localhost:1234/v1",
        timeout: int = 120,
        api_key: str = "lm-studio",
        **kwargs
    ):
        super().__init__(model, **kwargs)
        self.host = host.rstrip("/")
        self.timeout = timeout
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.host,
                timeout=httpx.Timeout(self.timeout, connect=10.0),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                }
            )
        return self._client
    
    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()
    
    def _convert_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        openai_messages = []
        for msg in messages:
            openai_msg: dict[str, Any] = {
                "role": msg.role,
                "content": msg.content
            }
            
            if msg.name:
                openai_msg["name"] = msg.name
            
            if msg.tool_call_id:
                openai_msg["tool_call_id"] = msg.tool_call_id
            
            openai_messages.append(openai_msg)
        
        return openai_messages
    
    def _convert_tools(self, tools: list[Tool]) -> list[dict[str, Any]]:
        return [tool.to_dict() for tool in tools]
    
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
        client = await self._get_client()
        
        openai_messages = self._convert_messages(messages)
        
        payload = {
            "model": self.model,
            "messages": openai_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False
        }
        
        if stop:
            payload["stop"] = stop
        
        logger.debug(f"Sending request to LM Studio")
        
        response = await client.post("/chat/completions", json=payload)
        response.raise_for_status()
        
        data = response.json()
        
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})
        
        return LLMResponse(
            content=message.get("content", ""),
            model=data.get("model", self.model),
            finish_reason=choice.get("finish_reason", "stop"),
            usage=data.get("usage", {}),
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
        client = await self._get_client()
        
        openai_messages = self._convert_messages(messages)
        openai_tools = self._convert_tools(tools)
        
        tool_prompt = self._format_tools_for_prompt(tools)
        if openai_messages and openai_messages[0]["role"] == "system":
            openai_messages[0]["content"] += tool_prompt
        else:
            openai_messages.insert(0, {
                "role": "system",
                "content": f"You are a helpful assistant.{tool_prompt}"
            })
        
        payload = {
            "model": self.model,
            "messages": openai_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False
        }
        
        try:
            payload["tools"] = openai_tools
            response = await client.post("/chat/completions", json=payload)
            response.raise_for_status()
        except Exception:
            del payload["tools"]
            response = await client.post("/chat/completions", json=payload)
            response.raise_for_status()
        
        data = response.json()
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})
        content = message.get("content", "")
        
        tool_calls = []
        if "tool_calls" in message:
            for tc in message["tool_calls"]:
                func = tc.get("function", {})
                args = func.get("arguments", "{}")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                
                tool_calls.append(ToolCall(
                    name=func.get("name", ""),
                    arguments=args,
                    id=tc.get("id")
                ))
        else:
            tool_calls = self._parse_tool_calls_from_content(content)
        
        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            model=data.get("model", self.model),
            finish_reason="tool_calls" if tool_calls else choice.get("finish_reason", "stop"),
            usage=data.get("usage", {}),
            raw_response=data
        )
    
    def _format_tools_for_prompt(self, tools: list[Tool]) -> str:
        if not tools:
            return ""
        
        prompt = "\n\n## Available Tools\n\n"
        prompt += "You can use these tools by responding with JSON:\n"
        prompt += '```json\n{"tool": "tool_name", "arguments": {"arg1": "value1"}}\n```\n\n'
        
        for tool in tools:
            prompt += f"### {tool.name}\n{tool.description}\n"
            prompt += f"Parameters: {json.dumps(tool.parameters, indent=2)}\n\n"
        
        return prompt
    
    def _parse_tool_calls_from_content(self, content: str) -> list[ToolCall]:
        import re
        
        tool_calls = []
        json_pattern = r'\{[^{}]*"(?:tool|function|name)"[^{}]*\}'
        
        for match in re.findall(json_pattern, content, re.DOTALL):
            try:
                data = json.loads(match)
                name = data.get("tool") or data.get("function") or data.get("name")
                args = data.get("arguments") or data.get("params") or {}
                
                if name:
                    tool_calls.append(ToolCall(name=name, arguments=args))
            except json.JSONDecodeError:
                continue
        
        return tool_calls
    
    async def stream(
        self,
        messages: list[Message],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        **kwargs
    ) -> AsyncIterator[str]:
        client = await self._get_client()
        
        openai_messages = self._convert_messages(messages)
        
        payload = {
            "model": self.model,
            "messages": openai_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True
        }
        
        async with client.stream("POST", "/chat/completions", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str.strip() == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                        delta = data.get("choices", [{}])[0].get("delta", {})
                        if "content" in delta:
                            yield delta["content"]
                    except json.JSONDecodeError:
                        continue
    
    async def is_available(self) -> bool:
        try:
            client = await self._get_client()
            response = await client.get("/models")
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"LM Studio not available: {e}")
            return False
    
    async def list_models(self) -> list[str]:
        try:
            client = await self._get_client()
            response = await client.get("/models")
            response.raise_for_status()
            data = response.json()
            return [model["id"] for model in data.get("data", [])]
        except Exception as e:
            logger.error(f"Failed to list LM Studio models: {e}")
            return []