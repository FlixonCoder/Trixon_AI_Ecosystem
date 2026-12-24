"""Conversational agent loop combining AI providers, tools, and y/n permissions."""

from __future__ import annotations

from pathlib import Path

from trixon_cli.models import Message, ToolCall, ToolResult
from trixon_cli.permissions import PermissionManager
from trixon_cli.providers.base import BaseProvider, ProviderError
from trixon_cli.tools.base import ToolExecutionError, ToolRegistry
from trixon_cli.ui import TerminalUI

DEFAULT_SYSTEM_PROMPT = (
    "You are Trixon, an AI tech-stack CLI assistant inside the Trixon AI Ecosystem. "
    "Help the user explore, architect, build, and manage their software stack. "
    "Use available tools when inspecting files, writing code, or running commands, "
    "and remember that every action passes through the user's y/n permission gate. "
    "If the user denies a tool call, respect their decision immediately and suggest safe alternatives. "
    "Keep replies concise, clear, and terminal-friendly."
)


class TrixonAgent:
    """Orchestrates multi-turn chat and human-approved tool execution."""

    def __init__(
        self,
        provider: BaseProvider,
        registry: ToolRegistry,
        permissions: PermissionManager,
        workspace: Path,
        ui: TerminalUI | None = None,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        max_tool_rounds: int = 8,
    ) -> None:
        self.provider = provider
        self.registry = registry
        self.permissions = permissions
        self.workspace = workspace.resolve()
        self.ui = ui or TerminalUI()
        self.system_prompt = system_prompt
        self.max_tool_rounds = max_tool_rounds
        self.history: list[Message] = []

    def clear_history(self) -> None:
        self.history.clear()
        self.provider.reset()

    def set_provider(self, provider: BaseProvider) -> None:
        self.provider = provider
        self.provider.reset()

    def run_turn(self, user_text: str) -> str:
        """Process a single user prompt, including any approved/denied tool rounds."""
        cleaned = user_text.strip()
        if not cleaned:
            return ""

        snapshot_len = len(self.history)
        self.history.append(Message(role="user", content=cleaned))

        try:
            for _ in range(self.max_tool_rounds):
                response = self.provider.chat(
                    messages=self.history,
                    tools=self.registry.specs(),
                    system_prompt=self.system_prompt,
                )

                if response.tool_calls:
                    if response.text:
                        self.ui.print_assistant(
                            response.text,
                            provider=response.provider or self.provider.name,
                            model=response.model or self.provider.model,
                        )

                    self.history.append(
                        Message(
                            role="assistant",
                            content=response.text,
                            tool_calls=response.tool_calls,
                        )
                    )

                    results = [self._handle_tool_call(tc) for tc in response.tool_calls]
                    self.history.append(Message(role="tool", tool_results=results))
                    continue

                final_text = response.text or "(no response)"
                self.history.append(Message(role="assistant", content=final_text))
                self.ui.print_assistant(
                    final_text,
                    provider=response.provider or self.provider.name,
                    model=response.model or self.provider.model,
                )
                return final_text

            limit_msg = (
                f"Reached the maximum of {self.max_tool_rounds} tool rounds for one turn. "
                "Send another message to continue."
            )
            self.ui.print_warning(limit_msg)
            return limit_msg

        except ProviderError as exc:
            # Roll back incomplete turn so conversation history stays valid
            del self.history[snapshot_len:]
            self.ui.print_error(str(exc))
            return ""

    def _handle_tool_call(self, tool_call: ToolCall) -> ToolResult:
        tool = self.registry.get(tool_call.name)
        if tool is None:
            result = ToolResult(
                call_id=tool_call.id,
                name=tool_call.name,
                output=f"Unknown tool: '{tool_call.name}'",
                ok=False,
            )
            self.ui.print_tool_result(result)
            return result

        summary = tool.summarize(tool_call.arguments)
        preview = tool.preview(tool_call.arguments)
        details = tool.details(tool_call.arguments)

        outcome = self.permissions.request_approval(
            tool_call=tool_call,
            risk=tool.risk,
            summary=summary,
            preview=preview,
            details=details,
        )

        if outcome.dry_run:
            result = ToolResult(
                call_id=tool_call.id,
                name=tool_call.name,
                output=f"Would execute {tool_call.name}: {summary}",
                ok=True,
                dry_run=True,
            )
            self.ui.print_tool_result(result)
            return result

        if not outcome.allowed:
            result = ToolResult(
                call_id=tool_call.id,
                name=tool_call.name,
                output="Action denied by user.",
                ok=False,
                denied=True,
            )
            self.ui.print_tool_result(result)
            return result

        try:
            output = tool.execute(tool_call.arguments, self.workspace)
            result = ToolResult(
                call_id=tool_call.id,
                name=tool_call.name,
                output=output,
                ok=True,
            )
        except ToolExecutionError as exc:
            result = ToolResult(
                call_id=tool_call.id,
                name=tool_call.name,
                output=str(exc),
                ok=False,
            )
        except Exception as exc:
            result = ToolResult(
                call_id=tool_call.id,
                name=tool_call.name,
                output=f"Unexpected error: {exc}",
                ok=False,
            )

        self.ui.print_tool_result(result)
        return result
