"""Interactive y/n permission engine and audit logger for Trixon CLI."""

from __future__ import annotations

from typing import Callable

from trixon_cli.models import (
    ActionRisk,
    ApprovalOutcome,
    AuditEntry,
    PermissionMode,
    ToolCall,
)
from trixon_cli.ui import TerminalUI

InputFunc = Callable[[str], str]


class PermissionManager:
    """Enforces human-in-the-loop y/n permissions before any tool executes."""

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.STRICT,
        ui: TerminalUI | None = None,
        input_fn: InputFunc | None = None,
    ) -> None:
        self.mode = mode
        self.ui = ui or TerminalUI()
        self._input: InputFunc = input_fn or input
        self.session_allowed_tools: set[str] = set()
        self.audit_log: list[AuditEntry] = []

    def reset_session_allows(self) -> None:
        self.session_allowed_tools.clear()

    def _record(
        self,
        tool_call: ToolCall,
        risk: ActionRisk,
        summary: str,
        decision: str,
        executed: bool,
    ) -> None:
        self.audit_log.append(
            AuditEntry(
                tool_name=tool_call.name,
                risk=risk,
                summary=summary,
                decision=decision,
                executed=executed,
            )
        )

    def request_approval(
        self,
        tool_call: ToolCall,
        risk: ActionRisk,
        summary: str,
        preview: str = "",
        details: str = "",
    ) -> ApprovalOutcome:
        """Evaluate permission policy and prompt the user [y/n/a/?] when required."""
        # 1. Dry-run mode never executes any action
        if self.mode == PermissionMode.DRY_RUN:
            self.ui.print_permission_card(
                tool_name=tool_call.name,
                risk=risk,
                summary=summary,
                reason=tool_call.reason,
                preview=preview,
            )
            self._record(tool_call, risk, summary, decision="dry_run", executed=False)
            return ApprovalOutcome(allowed=False, decision="dry_run", dry_run=True)

        # 2. Auto mode approves automatically with a visible notice
        if self.mode == PermissionMode.AUTO:
            self.ui.print_warning(
                f"Auto-approved `{tool_call.name}` ({risk.value}): {summary}"
            )
            self._record(tool_call, risk, summary, decision="auto_allowed", executed=True)
            return ApprovalOutcome(allowed=True, decision="auto_allowed")

        # 3. Standard mode auto-allows SAFE (read-only) tools
        if self.mode == PermissionMode.STANDARD and risk == ActionRisk.SAFE:
            self.ui.print_info(f"Auto-allowed read-only `{tool_call.name}`: {summary}")
            self._record(tool_call, risk, summary, decision="auto_allowed", executed=True)
            return ApprovalOutcome(allowed=True, decision="auto_allowed")

        # 4. Previously granted session-wide approval via [a]lways
        if tool_call.name in self.session_allowed_tools:
            self.ui.print_info(
                f"Allowed `{tool_call.name}` (session rule): {summary}"
            )
            self._record(tool_call, risk, summary, decision="allow_session", executed=True)
            return ApprovalOutcome(allowed=True, decision="allow_session")

        # 5. Interactive human-in-the-loop y/n prompt
        self.ui.print_permission_card(
            tool_name=tool_call.name,
            risk=risk,
            summary=summary,
            reason=tool_call.reason,
            preview=preview,
        )

        prompt_text = "Allow this action? [y]es / [n]o (default) / [a]lways / [?] details: "
        while True:
            try:
                raw = self._input(prompt_text)
            except (KeyboardInterrupt, EOFError):
                self.ui.write("")
                self._record(tool_call, risk, summary, decision="denied", executed=False)
                return ApprovalOutcome(allowed=False, decision="denied")

            choice = raw.strip().lower()
            if choice in ("y", "yes"):
                self._record(tool_call, risk, summary, decision="allow_once", executed=True)
                return ApprovalOutcome(allowed=True, decision="allow_once")

            if choice in ("", "n", "no"):
                self._record(tool_call, risk, summary, decision="denied", executed=False)
                return ApprovalOutcome(allowed=False, decision="denied")

            if choice in ("a", "always"):
                self.session_allowed_tools.add(tool_call.name)
                self.ui.print_info(
                    f"Session rule added: `{tool_call.name}` will be allowed until /permissions reset or exit."
                )
                self._record(tool_call, risk, summary, decision="allow_session", executed=True)
                return ApprovalOutcome(allowed=True, decision="allow_session")

            if choice in ("?", "d", "details"):
                self.ui.print_permission_details(details or summary)
                continue

            self.ui.print_warning("Please enter y (yes), n (no), a (always for session), or ? (details).")
