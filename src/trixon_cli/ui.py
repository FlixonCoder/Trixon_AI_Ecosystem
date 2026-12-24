"""Clean ANSI terminal UI for Trixon CLI (zero external dependencies)."""

from __future__ import annotations

import os
import sys
import textwrap
from typing import TextIO

from trixon_cli import __version__
from trixon_cli.models import ActionRisk, AuditEntry, PermissionMode, ToolResult


class _Style:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"


class TerminalUI:
    """Handles styled terminal output for chat turns, permission cards, and logs."""

    def __init__(
        self,
        stream: TextIO | None = None,
        use_color: bool | None = None,
        width: int = 72,
    ) -> None:
        self.stream = stream or sys.stdout
        if use_color is None:
            no_color = os.environ.get("NO_COLOR") is not None
            is_tty = hasattr(self.stream, "isatty") and self.stream.isatty()
            self.use_color = is_tty and not no_color
        else:
            self.use_color = use_color
        self.width = max(56, width)

    def _c(self, text: str, *codes: str) -> str:
        if not self.use_color or not codes:
            return text
        return f"{''.join(codes)}{text}{_Style.RESET}"

    def write(self, text: str = "") -> None:
        self.stream.write(text + "\n")
        self.stream.flush()

    def _risk_label(self, risk: ActionRisk) -> str:
        if risk == ActionRisk.SAFE:
            return "SAFE"
        if risk == ActionRisk.MODERATE:
            return "MODERATE"
        return "HIGH RISK"

    def _risk_badge(self, risk: ActionRisk, pad: int = 0) -> str:
        label = self._risk_label(risk).ljust(pad)
        if risk == ActionRisk.SAFE:
            return self._c(label, _Style.BOLD, _Style.GREEN)
        if risk == ActionRisk.MODERATE:
            return self._c(label, _Style.BOLD, _Style.YELLOW)
        return self._c(label, _Style.BOLD, _Style.RED)

    def _risk_color(self, risk: ActionRisk) -> str:
        if risk == ActionRisk.SAFE:
            return _Style.GREEN
        if risk == ActionRisk.MODERATE:
            return _Style.YELLOW
        return _Style.RED

    def print_banner(
        self,
        provider: str,
        model: str,
        permission_mode: PermissionMode,
        workspace: str,
    ) -> None:
        inner = self.width - 4
        border_top = "╭" + "─" * (self.width - 2) + "╮"
        border_bot = "╰" + "─" * (self.width - 2) + "╯"
        title = f"TRIXON CLI v{__version__}  —  AI Tech-Stack Assistant"

        self.write("")
        self.write(self._c(border_top, _Style.CYAN))
        self.write(
            self._c("│ ", _Style.CYAN)
            + self._c(title.ljust(inner), _Style.BOLD, _Style.WHITE)
            + self._c(" │", _Style.CYAN)
        )
        self.write(self._c("├" + "─" * (self.width - 2) + "┤", _Style.CYAN))

        rows = [
            ("Provider", f"{provider} ({model})"),
            ("Permissions", f"{permission_mode.value} (asks y/n before actions)" if permission_mode == PermissionMode.STRICT else permission_mode.value),
            ("Workspace", workspace),
        ]
        for label, value in rows:
            line = f"{label:<12}: {value}"
            if len(line) > inner:
                line = line[: inner - 1] + "…"
            self.write(
                self._c("│ ", _Style.CYAN)
                + line.ljust(inner)
                + self._c(" │", _Style.CYAN)
            )

        self.write(self._c(border_bot, _Style.CYAN))
        self.write(
            self._c(
                "Type a message to chat, or /help for commands (/provider, /permissions, /exit).",
                _Style.DIM,
            )
        )
        if provider == "mock":
            self.write(
                self._c(
                    "Demo mode active (no API key required). Try: 'analyze tech stack', "
                    "'list files', 'create hello.txt', or 'run git status'.",
                    _Style.YELLOW,
                )
            )
        self.write("")

    def prompt_label(self) -> str:
        return self._c("you ❯ ", _Style.BOLD, _Style.CYAN)

    def print_assistant(self, text: str, provider: str = "", model: str = "") -> None:
        header = "trixon"
        if provider:
            header = f"trixon [{provider}]"
        self.write("")
        self.write(self._c(f"● {header}", _Style.BOLD, _Style.MAGENTA))
        for line in text.rstrip().splitlines():
            self.write(f"  {line}")
        self.write("")

    def print_info(self, message: str) -> None:
        self.write(self._c(f"ℹ {message}", _Style.CYAN))

    def print_success(self, message: str) -> None:
        self.write(self._c(f"✓ {message}", _Style.GREEN))

    def print_warning(self, message: str) -> None:
        self.write(self._c(f"⚠ {message}", _Style.YELLOW))

    def print_error(self, message: str) -> None:
        self.write(self._c(f"✖ {message}", _Style.RED))

    def print_permission_card(
        self,
        tool_name: str,
        risk: ActionRisk,
        summary: str,
        reason: str = "",
        preview: str = "",
    ) -> None:
        color = self._risk_color(risk)
        raw_title = f" Permission Required [{self._risk_label(risk)}] "
        dashes = max(2, self.width - 3 - len(raw_title))
        top = f"╭─{raw_title}{'─' * dashes}╮"
        bot = "╰" + "─" * (self.width - 2) + "╯"
        inner = self.width - 4

        self.write("")
        self.write(self._c(top, color))

        fields = [("Action", tool_name), ("Target", summary)]
        if reason:
            fields.append(("Reason", reason))

        for label, value in fields:
            wrapped = textwrap.wrap(value, width=max(20, inner - 10)) or [""]
            for idx, chunk in enumerate(wrapped):
                prefix = f"{label:<7}: " if idx == 0 else "         "
                line = (prefix + chunk).ljust(inner)[:inner]
                self.write(self._c("│ ", color) + line + self._c(" │", color))

        if preview:
            self.write(self._c("├" + "─" * (self.width - 2) + "┤", color))
            preview_lines = preview.splitlines()[:8]
            for pline in preview_lines:
                clipped = pline[:inner]
                self.write(
                    self._c("│ ", color)
                    + self._c(clipped.ljust(inner), _Style.DIM)
                    + self._c(" │", color)
                )
            if len(preview.splitlines()) > 8:
                more = f"... ({len(preview.splitlines()) - 8} more lines; press '?' for details)"
                self.write(
                    self._c("│ ", color)
                    + self._c(more[:inner].ljust(inner), _Style.DIM)
                    + self._c(" │", color)
                )

        self.write(self._c(bot, color))

    def print_permission_details(self, details: str) -> None:
        self.write(self._c("── Action Details ──", _Style.DIM))
        for line in details.splitlines():
            self.write(self._c(f"  {line}", _Style.DIM))
        self.write(self._c("────────────────────", _Style.DIM))

    def print_tool_result(self, result: ToolResult) -> None:
        if result.denied:
            self.write(self._c(f"  ⊘ Denied `{result.name}` — skipped.", _Style.YELLOW))
            return
        if result.dry_run:
            self.write(self._c(f"  ◌ Dry-run `{result.name}` — simulated only.", _Style.CYAN))
            return
        if not result.ok:
            self.write(self._c(f"  ✖ `{result.name}` failed: {result.output}", _Style.RED))
            return

        lines = result.output.splitlines()
        preview = lines[:6]
        self.write(self._c(f"  ✓ `{result.name}` completed:", _Style.GREEN))
        for line in preview:
            self.write(self._c(f"    {line}", _Style.DIM))
        if len(lines) > 6:
            self.write(self._c(f"    … ({len(lines) - 6} more lines)", _Style.DIM))

    def print_audit_log(self, entries: list[AuditEntry]) -> None:
        if not entries:
            self.print_info("No actions have been requested yet in this session.")
            return
        self.write("")
        self.write(self._c("Session Permission Audit Log", _Style.BOLD))
        self.write(self._c("─" * self.width, _Style.DIM))
        for entry in entries:
            badge = self._risk_badge(entry.risk, pad=9)
            status = "EXECUTED" if entry.executed else "BLOCKED"
            self.write(
                f"  [{entry.timestamp}] {entry.tool_name:<14} {badge}  "
                f"decision={entry.decision:<13} ({status}) — {entry.summary}"
            )
        self.write("")
