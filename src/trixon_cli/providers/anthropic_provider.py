"""Anthropic Claude provider using the Messages API via stdlib HTTP."""

from __future__ import annotations

from typing import Any

from trixon_cli.models import Message, ProviderResponse, ToolCall, ToolSpec
from trixon_cli.providers.base import BaseProvider, ProviderError, post_json

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(BaseProvider):
    """Calls Anthropic Claude Messages API with native tool_use / tool_result blocks."""

    name = "anthropic"

    def __init__(
        self,
        api_key: str | None,
        model: str = "claude-sonnet-4-20250514",
        max_tokens: int = 2048,
    ) -> None:
        super().__init__(model=model)
        self.api_key = api_key
        self.max_tokens = max_tokens

    @staticmethod
    def _format_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.parameters,
            }
            for t in tools
        ]

    @staticmethod
    def _format_messages(messages: list[Message]) -> list[dict[str, Any]]:
        formatted: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "user":
                formatted.append({"role": "user", "content": msg.content})
            elif msg.role == "assistant":
                blocks: list[dict[str, Any]] = []
                if msg.content:
                    blocks.append({"type": "text", "text": msg.content})
                for tc in msg.tool_calls:
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.id,
                            "name": tc.name,
                            "input": tc.arguments,
                        }
                    )
                if blocks:
                    formatted.append({"role": "assistant", "content": blocks})
            elif msg.role == "tool":
                blocks = [
                    {
                        "type": "tool_result",
                        "tool_use_id": res.call_id,
                        "content": (
                            "USER_DENIED_PERMISSION: The user rejected this action."
                            if res.denied
                            else (f"DRY_RUN_SIMULATED: {res.output}" if res.dry_run else res.output)
                        ),
                        "is_error": not res.ok or res.denied,
                    }
                    for res in msg.tool_results
                ]
                if blocks:
                    formatted.append({"role": "user", "content": blocks})
        return formatted

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ProviderResponse:
        if not self.api_key:
            raise ProviderError(
                "ANTHROPIC_API_KEY is not set. Add it to `.env` or export ANTHROPIC_API_KEY=... "
                "(or switch to `/provider mock`)."
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system_prompt,
            "messages": self._format_messages(messages),
        }
        if tools:
            payload["tools"] = self._format_tools(tools)

        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }
        data = post_json(ANTHROPIC_MESSAGES_URL, payload, headers)
        return self._parse_response(data)

    def _parse_response(self, data: dict[str, Any]) -> ProviderResponse:
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        for block in data.get("content") or []:
            btype = block.get("type")
            if btype == "text" and block.get("text"):
                text_parts.append(str(block["text"]))
            elif btype == "tool_use":
                raw_input = block.get("input") or {}
                tool_calls.append(
                    ToolCall(
                        id=str(block.get("id", "")),
                        name=str(block.get("name", "")),
                        arguments=raw_input if isinstance(raw_input, dict) else {},
                    )
                )

        return ProviderResponse(
            text="\n".join(text_parts).strip(),
            tool_calls=tool_calls,
            provider=self.name,
            model=self.model,
            raw_id=data.get("id"),
        )
