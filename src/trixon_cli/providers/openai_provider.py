"""OpenAI and OpenAI-compatible provider (OpenAI, OpenRouter, Groq, vLLM, LM Studio)."""

from __future__ import annotations

import json
from typing import Any

from trixon_cli.models import Message, ProviderResponse, ToolCall, ToolSpec
from trixon_cli.providers.base import BaseProvider, ProviderError, post_json


class OpenAIProvider(BaseProvider):
    """Calls OpenAI Chat Completions API (or any compatible base URL) via stdlib HTTP."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        super().__init__(model=model)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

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
                entry: dict[str, Any] = {"role": "assistant", "content": msg.content or None}
                if msg.tool_calls:
                    entry["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments),
                            },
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
                    formatted.append(
                        {
                            "role": "tool",
                            "tool_call_id": res.call_id,
                            "name": res.name,
                            "content": content,
                        }
                    )
        return formatted

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ProviderResponse:
        if not self.api_key:
            raise ProviderError(
                "OPENAI_API_KEY is not set. Add it to `.env` or export OPENAI_API_KEY=... "
                "(or switch to `/provider mock`)."
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._format_messages(messages, system_prompt),
        }
        if tools:
            payload["tools"] = self._format_tools(tools)

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        data = post_json(f"{self.base_url}/chat/completions", payload, headers)
        return self._parse_response(data)

    def _parse_response(self, data: dict[str, Any]) -> ProviderResponse:
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError("OpenAI returned an empty choices list.")

        message = choices[0].get("message") or {}
        text = str(message.get("content") or "").strip()
        tool_calls: list[ToolCall] = []

        for raw_tc in message.get("tool_calls") or []:
            fn = raw_tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                args = {}
            tool_calls.append(
                ToolCall(
                    id=str(raw_tc.get("id", "")),
                    name=str(fn.get("name", "")),
                    arguments=args if isinstance(args, dict) else {},
                )
            )

        return ProviderResponse(
            text=text,
            tool_calls=tool_calls,
            provider=self.name,
            model=self.model,
            raw_id=data.get("id"),
        )
