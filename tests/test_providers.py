"""Unit tests for config loading and multi-provider adapters."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from trixon_cli.config import TrixonConfig, parse_dotenv, save_dotenv_values
from trixon_cli.models import Message, ToolCall, ToolResult, ToolSpec
from trixon_cli.providers import (
    AnthropicProvider,
    GeminiProvider,
    MockProvider,
    OllamaProvider,
    OpenAIProvider,
    create_provider,
)
from trixon_cli.providers.base import _build_ssl_context


SAMPLE_TOOL = ToolSpec(
    name="detect_stack",
    description="Inspect workspace tech stack.",
    parameters={"type": "object", "properties": {}, "required": []},
)


class ConfigAndProvidersTests(unittest.TestCase):
    def test_dotenv_parsing_and_auto_fallback_to_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / ".env").write_text(
                '# comment\nTRIXON_PERMISSION_MODE="standard"\nTRIXON_PROVIDER=mock\n',
                encoding="utf-8",
            )
            parsed = parse_dotenv(ws / ".env")
            self.assertEqual(parsed["TRIXON_PERMISSION_MODE"], "standard")

            cfg = TrixonConfig.load(workspace=ws)
            self.assertEqual(cfg.resolve_provider(), "mock")
            provider = create_provider(cfg)
            self.assertIsInstance(provider, MockProvider)

    def test_save_dotenv_updates_and_preserves_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("# header\nFOO=bar\nGEMINI_API_KEY=old\n", encoding="utf-8")
            save_dotenv_values(env_path, {"GEMINI_API_KEY": "new-key", "TRIXON_PROVIDER": "gemini"})
            parsed = parse_dotenv(env_path)
            self.assertEqual(parsed["FOO"], "bar")
            self.assertEqual(parsed["GEMINI_API_KEY"], "new-key")
            self.assertEqual(parsed["TRIXON_PROVIDER"], "gemini")

    def test_ssl_context_builds_cleanly(self) -> None:
        ctx = _build_ssl_context()
        self.assertIsNotNone(ctx)

    def test_gemini_provider_defaults_and_interactions_parsing(self) -> None:
        provider = GeminiProvider(api_key="test-key")
        self.assertEqual(provider.model, "gemini-helium")

        tools = provider._format_tools([SAMPLE_TOOL])
        self.assertEqual(tools[0]["type"], "function")
        self.assertEqual(tools[0]["name"], "detect_stack")

        parsed = provider._parse_rest_response(
            {
                "id": "int_123",
                "steps": [
                    {
                        "type": "function_call",
                        "id": "fc_1",
                        "name": "detect_stack",
                        "arguments": {"path": "."},
                    }
                ],
            }
        )
        self.assertEqual(parsed.raw_id, "int_123")
        self.assertEqual(len(parsed.tool_calls), 1)
        self.assertEqual(parsed.tool_calls[0].name, "detect_stack")

        tool_turn = Message(
            role="tool",
            tool_results=[ToolResult(call_id="fc_1", name="detect_stack", output="denied", ok=False, denied=True)],
        )
        formatted_input = provider._build_turn_input([tool_turn])
        self.assertEqual(formatted_input[0]["type"], "function_result")
        self.assertEqual(formatted_input[0]["call_id"], "fc_1")
        self.assertIn("USER_DENIED_PERMISSION", formatted_input[0]["result"][0]["text"])

    def test_openai_provider_formatting_and_parsing(self) -> None:
        provider = OpenAIProvider(api_key="sk-test")
        msgs = provider._format_messages([Message(role="user", content="hi")], "sys")
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1]["content"], "hi")

        parsed = provider._parse_response(
            {
                "id": "chatcmpl_1",
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {"name": "list_files", "arguments": '{"path": "."}'},
                                }
                            ],
                        }
                    }
                ],
            }
        )
        self.assertEqual(len(parsed.tool_calls), 1)
        self.assertEqual(parsed.tool_calls[0].arguments, {"path": "."})

    def test_anthropic_provider_formatting_and_parsing(self) -> None:
        provider = AnthropicProvider(api_key="ant-test")
        history = [
            Message(role="user", content="check"),
            Message(
                role="assistant",
                content="Checking",
                tool_calls=[ToolCall(id="tu_1", name="list_files", arguments={"path": "."})],
            ),
            Message(
                role="tool",
                tool_results=[ToolResult(call_id="tu_1", name="list_files", output="README.md", ok=True)],
            ),
        ]
        formatted = provider._format_messages(history)
        self.assertEqual(formatted[1]["content"][1]["type"], "tool_use")
        self.assertEqual(formatted[2]["content"][0]["type"], "tool_result")

        parsed = provider._parse_response(
            {
                "id": "msg_1",
                "content": [
                    {"type": "text", "text": "Let me inspect."},
                    {"type": "tool_use", "id": "tu_2", "name": "detect_stack", "input": {}},
                ],
            }
        )
        self.assertEqual(parsed.text, "Let me inspect.")
        self.assertEqual(parsed.tool_calls[0].name, "detect_stack")

    def test_ollama_provider_parsing(self) -> None:
        provider = OllamaProvider(model="llama3.2")
        parsed = provider._parse_response(
            {
                "message": {
                    "content": "",
                    "tool_calls": [{"function": {"name": "detect_stack", "arguments": {"path": "."}}}],
                }
            }
        )
        self.assertEqual(len(parsed.tool_calls), 1)
        self.assertEqual(parsed.tool_calls[0].name, "detect_stack")


if __name__ == "__main__":
    unittest.main()
