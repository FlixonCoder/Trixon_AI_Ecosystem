"""Google Gemini provider using the current Interactions API (google-genai SDK or REST fallback)."""

from __future__ import annotations

import json
from typing import Any

from trixon_cli.models import Message, ProviderResponse, ToolCall, ToolSpec
from trixon_cli.providers.base import BaseProvider, ProviderError, post_json

GEMINI_INTERACTIONS_REST_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_REST_API_REVISION = "2026-05-20"


class GeminiProvider(BaseProvider):
    """Talks to Gemini models (default: `gemini-helium`) via the Interactions API."""

    name = "gemini"

    def __init__(self, api_key: str | None, model: str = "gemini-helium") -> None:
        super().__init__(model=model)
        self.api_key = api_key
        self._previous_interaction_id: str | None = None
        self._sdk_client: Any = None
        if api_key:
            self._init_sdk_client()

    def _init_sdk_client(self) -> None:
        try:
            from google import genai  # type: ignore[import-not-found]

            self._sdk_client = genai.Client(api_key=self.api_key)
        except Exception:
            self._sdk_client = None

    def reset(self) -> None:
        self._previous_interaction_id = None

    @staticmethod
    def _format_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            }
            for t in tools
        ]

    @staticmethod
    def _build_turn_input(messages: list[Message]) -> Any:
        """Build the Interactions API `input` for the latest user or tool-result turn."""
        if not messages:
            return ""
        last = messages[-1]
        if last.role == "tool":
            return [
                {
                    "type": "function_result",
                    "name": res.name,
                    "call_id": res.call_id,
                    "result": [
                        {
                            "type": "text",
                            "text": (
                                "USER_DENIED_PERMISSION: The user rejected this action."
                                if res.denied
                                else (
                                    f"DRY_RUN_SIMULATED: {res.output}"
                                    if res.dry_run
                                    else res.output
                                )
                            ),
                        }
                    ],
                }
                for res in last.tool_results
            ]
        return last.content

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ProviderResponse:
        if not self.api_key:
            raise ProviderError(
                "GEMINI_API_KEY is not set. Add it to `.env` or export GEMINI_API_KEY=... "
                "(or switch to `/provider mock`)."
            )

        turn_input = self._build_turn_input(messages)
        formatted_tools = self._format_tools(tools)

        if self._sdk_client is not None:
            return self._chat_via_sdk(turn_input, formatted_tools, system_prompt)
        return self._chat_via_rest(turn_input, formatted_tools, system_prompt)

    def _chat_via_sdk(
        self,
        turn_input: Any,
        formatted_tools: list[dict[str, Any]],
        system_prompt: str,
    ) -> ProviderResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "input": turn_input,
            "system_instruction": system_prompt,
        }
        if formatted_tools:
            kwargs["tools"] = formatted_tools
        if self._previous_interaction_id:
            kwargs["previous_interaction_id"] = self._previous_interaction_id

        try:
            interaction = self._sdk_client.interactions.create(**kwargs)
        except Exception as exc:
            raise ProviderError(f"Gemini SDK request failed: {exc}") from exc

        self._previous_interaction_id = getattr(interaction, "id", None)
        tool_calls: list[ToolCall] = []
        for step in getattr(interaction, "steps", None) or []:
            if getattr(step, "type", None) == "function_call":
                raw_args = getattr(step, "arguments", None) or {}
                args = dict(raw_args) if isinstance(raw_args, dict) else {}
                tool_calls.append(
                    ToolCall(
                        id=str(getattr(step, "id", "")),
                        name=str(getattr(step, "name", "")),
                        arguments=args,
                    )
                )

        text = getattr(interaction, "output_text", None) or ""
        return ProviderResponse(
            text=text,
            tool_calls=tool_calls,
            provider=self.name,
            model=self.model,
            raw_id=self._previous_interaction_id,
        )

    def _chat_via_rest(
        self,
        turn_input: Any,
        formatted_tools: list[dict[str, Any]],
        system_prompt: str,
    ) -> ProviderResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "input": turn_input,
            "system_instruction": system_prompt,
        }
        if formatted_tools:
            payload["tools"] = formatted_tools
        if self._previous_interaction_id:
            payload["previous_interaction_id"] = self._previous_interaction_id

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key or "",
            "Api-Revision": GEMINI_REST_API_REVISION,
        }
        data = post_json(GEMINI_INTERACTIONS_REST_URL, payload, headers)
        return self._parse_rest_response(data)

    def _parse_rest_response(self, data: dict[str, Any]) -> ProviderResponse:
        self._previous_interaction_id = data.get("id")
        tool_calls: list[ToolCall] = []
        text_parts: list[str] = []

        for step in data.get("steps") or []:
            step_type = step.get("type")
            if step_type == "function_call":
                args = step.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                tool_calls.append(
                    ToolCall(
                        id=str(step.get("id", "")),
                        name=str(step.get("name", "")),
                        arguments=args if isinstance(args, dict) else {},
                    )
                )
            elif step_type == "model_output":
                for item in step.get("content") or []:
                    if item.get("type") == "text" and item.get("text"):
                        text_parts.append(str(item["text"]))

        return ProviderResponse(
            text="\n".join(text_parts).strip(),
            tool_calls=tool_calls,
            provider=self.name,
            model=self.model,
            raw_id=self._previous_interaction_id,
        )
