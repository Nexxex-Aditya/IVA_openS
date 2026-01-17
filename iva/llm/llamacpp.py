from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from iva.llm.base import BaseLLM, LLMResponse, Message, Tool, ToolCall

logger = logging.getLogger(__name__)

class LlamaCppLLM(BaseLLM):
    
    def __init__(
        self,
        model: str = "llama",
        host: str = "http://localhost:8080",
        timeout: int = 120,
        **kwargs
    ):
        super().__init__(model, **kwargs)
        self.host = host.rstrip("/")
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.host,
                timeout=httpx.Timeout(self.timeout, connect=10.0)
            )
        return self._client
    
    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()
    
    def _format_prompt(self, messages: list[Message]) -> str:
        prompt_parts = []
        
        for msg in messages:
            if msg.role == "system":
                prompt_parts.append(f"<|im_start|>system\n{msg.content}<|im_end|>")
            elif msg.role == "user":
                prompt_parts.append(f"<|im_start|>user\n{msg.content}<|im_end|>")
            elif msg.role == "assistant":
                prompt_parts.append(f"<|im_start|>assistant\n{msg.content}<|im_end|>")
            elif msg.role == "tool":
                prompt_parts.append(f"<|im_start|>tool\n{msg.content}<|im_end|>")
        
        prompt_parts.append("<|im_start|>assistant\n")
        
        return "\n".join(prompt_parts)
    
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
        
        prompt = self._format_prompt(messages)
        
        default_stops = ["<|im_end|>", "<|im_start|>"]
        all_stops = list(set((stop or []) + default_stops))
        
        payload = {
            "prompt": prompt,
            "temperature": temperature,
            "n_predict": max_tokens,
            "stop": all_stops,
            "stream": False
        }
        
        logger.debug("Sending request to llama.cpp server")
        
        response = await client.post("/completion", json=payload)
        response.raise_for_status()
        
        data = response.json()
        content = data.get("content", "")
        
        for stop_token in all_stops:
            content = content.replace(stop_token, "")
        
        return LLMResponse(
            content=content.strip(),
            model=self.model,
            finish_reason=data.get("stop_type", "stop"),
            usage={
                "prompt_tokens": data.get("tokens_evaluated", 0),
                "completion_tokens": data.get("tokens_predicted", 0),
                "total_tokens": data.get("tokens_evaluated", 0) + data.get("tokens_predicted", 0)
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
        modified_messages = list(messages)
        
        tool_prompt = self._format_tools_for_prompt(tools)
        
        if modified_messages and modified_messages[0].role == "system":
            modified_messages[0] = Message(
                role="system",
                content=modified_messages[0].content + tool_prompt
            )
        else:
            modified_messages.insert(0, Message(
                role="system",
                content=f"You are a helpful assistant.{tool_prompt}"
            ))
        
        response = await self.generate(
            modified_messages,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        tool_calls = self._parse_tool_calls(response.content)
        
        return LLMResponse(
            content=response.content,
            tool_calls=tool_calls,
            model=response.model,
            finish_reason="tool_calls" if tool_calls else response.finish_reason,
            usage=response.usage,
            raw_response=response.raw_response
        )
    
    def _format_tools_for_prompt(self, tools: list[Tool]) -> str:
        if not tools:
            return ""
        
        prompt = "\n\n## Available Tools\n\n"
        prompt += "When you need to use a tool, respond with JSON in this exact format:\n"
        prompt += '```json\n{"tool": "tool_name", "arguments": {"arg1": "value1"}}\n```\n\n'
        prompt += "Available tools:\n\n"
        
        for tool in tools:
            prompt += f"### {tool.name}\n"
            prompt += f"{tool.description}\n"
            prompt += f"Parameters:\n```json\n{json.dumps(tool.parameters, indent=2)}\n```\n\n"
        
        return prompt
    
    def _parse_tool_calls(self, content: str) -> list[ToolCall]:
        import re
        
        tool_calls = []
        
        json_patterns = [
            r'```json\s*(\{[^`]+\})\s*```',
            r'\{[^{}]*"tool"[^{}]*\}',
        ]
        
        for pattern in json_patterns:
            matches = re.findall(pattern, content, re.DOTALL)
            for match in matches:
                try:
                    data = json.loads(match)
                    name = data.get("tool") or data.get("function") or data.get("name")
                    args = data.get("arguments") or data.get("params") or data.get("input", {})
                    
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {"input": args}
                    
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
        
        prompt = self._format_prompt(messages)
        default_stops = ["<|im_end|>", "<|im_start|>"]
        
        payload = {
            "prompt": prompt,
            "temperature": temperature,
            "n_predict": max_tokens,
            "stop": default_stops,
            "stream": True
        }
        
        async with client.stream("POST", "/completion", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data_str = line[6:]
                    try:
                        data = json.loads(data_str)
                        if "content" in data:
                            token = data["content"]
                            if token not in default_stops:
                                yield token
                        if data.get("stop"):
                            break
                    except json.JSONDecodeError:
                        continue
    
    async def is_available(self) -> bool:
        try:
            client = await self._get_client()
            response = await client.get("/health")
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"llama.cpp server not available: {e}")
            return False
    
    async def list_models(self) -> list[str]:
        if await self.is_available():
            return [self.model]
        return []