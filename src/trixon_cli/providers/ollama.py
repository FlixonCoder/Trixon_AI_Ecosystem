"""Local Ollama provider using `/api/chat` over stdlib HTTP."""

from __future__ import annotations

import uuid
from typing import Any

from trixon_cli.models import Message, ProviderResponse, ToolCall, ToolSpec
from trixon_cli.providers.base import BaseProvider, ProviderError, post_json


class OllamaProvider(BaseProvider):
    """Talks to a locally running Ollama server with native tool-calling support."""

    name = "ollama"

    def __init__(
        self,
        model: str = "llama3.2",
        host: str = "http://localhost:11434",
    ) -> None:
        super().__init__(model=model)
        self.host = host.rstrip("/")

    @staticmethod
    def _format_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]

    @staticmethod
    def _format_messages(messages: list[Message], system_prompt: str) -> list[dict[str, Any]]:
        formatted: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            if msg.role == "user":
                formatted.append({"role": "user", "content": msg.content})
            elif msg.role == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": msg.content}
                if msg.tool_calls:
                    entry["tool_calls"] = [
                        {
                            "function": {
                                "name": tc.name,
                                "arguments": tc.arguments,
                            }
                        }
                        for tc in msg.tool_calls
                    ]
                formatted.append(entry)
            elif msg.role == "tool":
                for res in msg.tool_results:
                    content = (
                        "USER_DENIED_PERMISSION: The user rejected this action."
                        if res.denied
                        else (f"DRY_RUN_SIMULATED: {res.output}" if res.dry_run else res.output)
                    )
                    formatted.append({"role": "tool", "content": content})
        return formatted

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ProviderResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._format_messages(messages, system_prompt),
            "stream": False,
        }
        if tools:
            payload["tools"] = self._format_tools(tools)

        try:
            data = post_json(
                f"{self.host}/api/chat",
                payload,
                headers={"Content-Type": "application/json"},
                timeout=120,
            )
        except ProviderError as exc:
            raise ProviderError(
                f"Could not reach Ollama at {self.host}. Is `ollama serve` running? ({exc})"
            ) from exc

        return self._parse_response(data)

    def _parse_response(self, data: dict[str, Any]) -> ProviderResponse:
        message = data.get("message") or {}
        text = str(message.get("content") or "").strip()
        tool_calls: list[ToolCall] = []

        for raw_tc in message.get("tool_calls") or []:
            fn = raw_tc.get("function") or {}
            args = fn.get("arguments") or {}
            tool_calls.append(
                ToolCall(
                    id=f"ollama_{uuid.uuid4().hex[:8]}",
                    name=str(fn.get("name", "")),
                    arguments=args if isinstance(args, dict) else {},
                )
            )

        return ProviderResponse(
            text=text,
            tool_calls=tool_calls,
            provider=self.name,
            model=self.model,
        )
