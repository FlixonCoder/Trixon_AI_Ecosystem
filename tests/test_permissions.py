"""Unit tests for the Trixon y/n permission engine."""

from __future__ import annotations

import io
import unittest

from trixon_cli.models import ActionRisk, PermissionMode, ToolCall
from trixon_cli.permissions import PermissionManager
from trixon_cli.ui import TerminalUI


def _make_ui() -> tuple[TerminalUI, io.StringIO]:
    buf = io.StringIO()
    return TerminalUI(stream=buf, use_color=False), buf


class PermissionManagerTests(unittest.TestCase):
    def test_strict_mode_yes_allows_once(self) -> None:
        ui, _ = _make_ui()
        answers = iter(["y"])
        mgr = PermissionManager(mode=PermissionMode.STRICT, ui=ui, input_fn=lambda _: next(answers))
        tc = ToolCall(id="1", name="run_command", arguments={"command": "echo hi"})

        outcome = mgr.request_approval(tc, ActionRisk.HIGH, "$ echo hi")
        self.assertTrue(outcome.allowed)
        self.assertEqual(outcome.decision, "allow_once")
        self.assertEqual(len(mgr.audit_log), 1)
        self.assertTrue(mgr.audit_log[0].executed)

    def test_strict_mode_empty_enter_defaults_to_deny(self) -> None:
        ui, _ = _make_ui()
        answers = iter([""])
        mgr = PermissionManager(mode=PermissionMode.STRICT, ui=ui, input_fn=lambda _: next(answers))
        tc = ToolCall(id="2", name="write_file", arguments={"path": "a.txt", "content": "x"})

        outcome = mgr.request_approval(tc, ActionRisk.MODERATE, "Write 'a.txt'")
        self.assertFalse(outcome.allowed)
        self.assertEqual(outcome.decision, "denied")
        self.assertFalse(mgr.audit_log[0].executed)

    def test_always_option_caches_session_approval_until_reset(self) -> None:
        ui, _ = _make_ui()
        prompts_seen: list[str] = []

        def fake_input(prompt: str) -> str:
            prompts_seen.append(prompt)
            return "a" if len(prompts_seen) == 1 else "n"

        mgr = PermissionManager(mode=PermissionMode.STRICT, ui=ui, input_fn=fake_input)
        tc = ToolCall(id="3", name="list_files", arguments={})

        first = mgr.request_approval(tc, ActionRisk.SAFE, "List files")
        second = mgr.request_approval(tc, ActionRisk.SAFE, "List files")

        self.assertTrue(first.allowed)
        self.assertTrue(second.allowed)
        self.assertEqual(second.decision, "allow_session")
        self.assertEqual(len(prompts_seen), 1)

        mgr.reset_session_allows()
        third = mgr.request_approval(tc, ActionRisk.SAFE, "List files")
        self.assertFalse(third.allowed)
        self.assertEqual(len(prompts_seen), 2)

    def test_details_option_prints_details_then_reprompts(self) -> None:
        ui, buf = _make_ui()
        answers = iter(["?", "y"])
        mgr = PermissionManager(mode=PermissionMode.STRICT, ui=ui, input_fn=lambda _: next(answers))
        tc = ToolCall(id="4", name="write_file", arguments={"path": "x.py", "content": "print(1)"})

        outcome = mgr.request_approval(tc, ActionRisk.MODERATE, "Write x.py", details="FULL_SECRET_DETAIL")
        self.assertTrue(outcome.allowed)
        self.assertIn("FULL_SECRET_DETAIL", buf.getvalue())

    def test_standard_mode_auto_allows_safe_but_prompts_high(self) -> None:
        ui, _ = _make_ui()
        prompts = 0

        def fake_input(_: str) -> str:
            nonlocal prompts
            prompts += 1
            return "n"

        mgr = PermissionManager(mode=PermissionMode.STANDARD, ui=ui, input_fn=fake_input)
        safe = mgr.request_approval(ToolCall(id="5", name="detect_stack"), ActionRisk.SAFE, "Inspect stack")
        high = mgr.request_approval(ToolCall(id="6", name="run_command"), ActionRisk.HIGH, "$ rm -rf /")

        self.assertTrue(safe.allowed)
        self.assertEqual(safe.decision, "auto_allowed")
        self.assertFalse(high.allowed)
        self.assertEqual(prompts, 1)

    def test_dry_run_never_allows_execution(self) -> None:
        ui, _ = _make_ui()
        mgr = PermissionManager(mode=PermissionMode.DRY_RUN, ui=ui)
        outcome = mgr.request_approval(ToolCall(id="7", name="run_command"), ActionRisk.HIGH, "$ ls")
        self.assertFalse(outcome.allowed)
        self.assertTrue(outcome.dry_run)
        self.assertEqual(outcome.decision, "dry_run")

    def test_keyboard_interrupt_denies_safely(self) -> None:
        ui, _ = _make_ui()

        def raise_interrupt(_: str) -> str:
            raise KeyboardInterrupt

        mgr = PermissionManager(mode=PermissionMode.STRICT, ui=ui, input_fn=raise_interrupt)
        outcome = mgr.request_approval(ToolCall(id="8", name="run_command"), ActionRisk.HIGH, "$ ls")
        self.assertFalse(outcome.allowed)
        self.assertEqual(outcome.decision, "denied")


if __name__ == "__main__":
    unittest.main()
