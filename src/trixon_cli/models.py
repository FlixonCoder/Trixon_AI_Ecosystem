"""Core domain models for Trixon CLI."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class ActionRisk(str, Enum):
    """Risk classification for tool execution."""

    SAFE = "safe"          # Read-only inspection
    MODERATE = "moderate"  # File creation or edits inside workspace
    HIGH = "high"          # Arbitrary shell commands or destructive ops


class PermissionMode(str, Enum):
    """Controls when Trixon asks the user for y/n permission."""

    STRICT = "strict"      # Ask y/n for EVERY tool call (default)
    STANDARD = "standard"  # Auto-allow SAFE tools; ask y/n for MODERATE & HIGH
    DRY_RUN = "dry-run"    # Never execute tools; preview what would run
    AUTO = "auto"          # Auto-approve all tool calls (with visible warning)


@dataclass(frozen=True)
class ToolSpec:
    """Provider-agnostic JSON schema describing a callable tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    risk: ActionRisk = ActionRisk.SAFE


@dataclass
class ToolCall:
    """A single action requested by an AI provider."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    reason: str = ""


@dataclass
class ToolResult:
    """Outcome of attempting to execute a ToolCall."""

    call_id: str
    name: str
    output: str
    ok: bool = True
    denied: bool = False
    dry_run: bool = False


@dataclass
class Message:
    """Conversation message exchanged between the user, assistant, and tools."""

    role: str  # "user" | "assistant" | "tool"
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)


@dataclass
class ProviderResponse:
    """Normalized response returned by any AI provider adapter."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    raw_id: str | None = None
    usage: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ApprovalOutcome:
    """Result of evaluating a permission check for a single tool call."""

    allowed: bool
    decision: str  # "allow_once" | "allow_session" | "auto_allowed" | "denied" | "dry_run"
    dry_run: bool = False


@dataclass
class AuditEntry:
    """Session audit log entry for every permission request."""

    tool_name: str
    risk: ActionRisk
    summary: str
    decision: str
    executed: bool
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%H:%M:%S")
    )
