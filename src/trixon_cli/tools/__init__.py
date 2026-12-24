"""Built-in tool registration helper."""

from __future__ import annotations

from trixon_cli.tools.base import BaseTool, ToolExecutionError, ToolRegistry
from trixon_cli.tools.builtin import (
    DetectStackTool,
    ListFilesTool,
    ReadFileTool,
    RunCommandTool,
    WriteFileTool,
    resolve_workspace_path,
)


def create_default_registry() -> ToolRegistry:
    """Register the starter suite of Trixon tech-stack tools."""
    registry = ToolRegistry()
    registry.register(DetectStackTool())
    registry.register(ListFilesTool())
    registry.register(ReadFileTool())
    registry.register(WriteFileTool())
    registry.register(RunCommandTool())
    return registry


__all__ = [
    "BaseTool",
    "DetectStackTool",
    "ListFilesTool",
    "ReadFileTool",
    "RunCommandTool",
    "ToolExecutionError",
    "ToolRegistry",
    "WriteFileTool",
    "create_default_registry",
    "resolve_workspace_path",
]
