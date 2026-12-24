"""End-to-end tests for TrixonAgent conversation + y/n permission loops."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from trixon_cli.agent import TrixonAgent
from trixon_cli.cli import _handle_slash_command
from trixon_cli.config import TrixonConfig
from trixon_cli.models import PermissionMode
from trixon_cli.permissions import PermissionManager
from trixon_cli.providers import MockProvider
from trixon_cli.tools import create_default_registry
from trixon_cli.ui import TerminalUI


class AgentWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _build_agent(self, answers: list[str], mode: PermissionMode = PermissionMode.STRICT) -> tuple[TrixonAgent, io.StringIO]:
        buf = io.StringIO()
        ui = TerminalUI(stream=buf, use_color=False)
        it = iter(answers)
        perms = PermissionManager(mode=mode, ui=ui, input_fn=lambda _: next(it))
        agent = TrixonAgent(
            provider=MockProvider(),
            registry=create_default_registry(),
            permissions=perms,
            workspace=self.ws,
            ui=ui,
        )
        return agent, buf

    def test_write_file_approved_creates_file(self) -> None:
        agent, _ = self._build_agent(answers=["y"])
        reply = agent.run_turn("create hello.txt with Hello Trixon!")

        created = self.ws / "hello.txt"
        self.assertTrue(created.is_file())
        self.assertEqual(created.read_text(encoding="utf-8"), "Hello Trixon!\n")
        self.assertIn("write_file", reply)

    def test_write_file_denied_does_not_touch_disk(self) -> None:
        agent, _ = self._build_agent(answers=["n"])
        reply = agent.run_turn("create forbidden.txt with nope")

        self.assertFalse((self.ws / "forbidden.txt").exists())
        self.assertIn("denied", reply.lower())
        self.assertEqual(agent.permissions.audit_log[0].decision, "denied")

    def test_dry_run_simulates_command_without_running(self) -> None:
        agent, _ = self._build_agent(answers=[], mode=PermissionMode.DRY_RUN)
        reply = agent.run_turn("run touch should_not_exist.txt")

        self.assertFalse((self.ws / "should_not_exist.txt").exists())
        self.assertIn("dry-run", reply.lower())

    def test_slash_commands_switch_provider_and_permissions(self) -> None:
        agent, buf = self._build_agent(answers=[])
        cfg = TrixonConfig(workspace=self.ws, provider="mock")

        self.assertTrue(_handle_slash_command("/permissions standard", agent, cfg, agent.ui))
        self.assertEqual(agent.permissions.mode, PermissionMode.STANDARD)

        self.assertTrue(_handle_slash_command("/provider gemini", agent, cfg, agent.ui))
        self.assertEqual(agent.provider.name, "gemini")
        self.assertEqual(agent.provider.model, "gemini-helium")

        self.assertTrue(_handle_slash_command("/tools", agent, cfg, agent.ui))
        self.assertIn("detect_stack", buf.getvalue())

        self.assertFalse(_handle_slash_command("/exit", agent, cfg, agent.ui))

    def test_setup_slash_command_saves_gemini_key_and_switches(self) -> None:
        agent, _ = self._build_agent(answers=[])
        cfg = TrixonConfig(workspace=self.ws, provider="mock")
        inputs = iter([""])  # accept default model gemini-helium

        keep_running = _handle_slash_command(
            "/setup gemini",
            agent,
            cfg,
            agent.ui,
            input_fn=lambda _: next(inputs),
            secret_fn=lambda _: "fake-gemini-key",
        )
        self.assertTrue(keep_running)
        self.assertEqual(agent.provider.name, "gemini")
        self.assertEqual(agent.provider.model, "gemini-helium")
        self.assertEqual(cfg.gemini_api_key, "fake-gemini-key")
        env_text = (self.ws / ".env").read_text(encoding="utf-8")
        self.assertIn("GEMINI_API_KEY=fake-gemini-key", env_text)
        self.assertIn("TRIXON_PROVIDER=gemini", env_text)

    def test_setup_rejects_vertex_express_aq_key(self) -> None:
        agent, buf = self._build_agent(answers=[])
        cfg = TrixonConfig(workspace=self.ws, provider="mock")

        keep_running = _handle_slash_command(
            "/setup gemini",
            agent,
            cfg,
            agent.ui,
            input_fn=lambda _: "",
            secret_fn=lambda _: "AQ.Ab8RN6examplevertexkey",
        )
        self.assertTrue(keep_running)
        self.assertEqual(agent.provider.name, "mock")
        self.assertIn("AIza", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
