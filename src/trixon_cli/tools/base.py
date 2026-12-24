"""Pluggable tool interface and registry for Trixon CLI."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from trixon_cli.models import ActionRisk, ToolSpec


class ToolExecutionError(RuntimeError):
    """Raised when a tool cannot execute due to invalid arguments or safety checks."""


class BaseTool(ABC):
    """Base class for all permission-gated actions available to Trixon."""

    name: str
    description: str
    risk: ActionRisk = ActionRisk.SAFE
    parameters: dict[str, Any]

    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
            risk=self.risk,
        )

    def summarize(self, arguments: dict[str, Any]) -> str:
        """One-line human-readable summary shown in the y/n permission prompt."""
        if not arguments:
            return "(no arguments)"
        return ", ".join(f"{k}={v!r}" for k, v in arguments.items())

    def preview(self, arguments: dict[str, Any]) -> str:
        """Optional short preview shown inside the permission card."""
        return ""

    def details(self, arguments: dict[str, Any]) -> str:
        """Full details shown when the user presses '?' in the permission prompt."""
        return json.dumps(arguments, indent=2, ensure_ascii=False)

    @abstractmethod
    def execute(self, arguments: dict[str, Any], workspace: Path) -> str:
        """Run the action inside the given workspace and return text output."""


class ToolRegistry:
    """Stores available tools and exports provider-agnostic tool schemas."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def all(self) -> list[BaseTool]:
        return list(self._tools.values())

    def specs(self) -> list[ToolSpec]:
        return [tool.spec() for tool in self._tools.values()]
