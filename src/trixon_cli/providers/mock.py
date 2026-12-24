"""Built-in interactive Mock/Demo provider for testing Trixon CLI without API keys."""

from __future__ import annotations

import json
import re
import uuid

from trixon_cli.models import Message, ProviderResponse, ToolCall, ToolSpec
from trixon_cli.providers.base import BaseProvider


class MockProvider(BaseProvider):
    """Rule-based demo backend that exercises the full chat + y/n permission workflow."""

    name = "mock"

    def __init__(self, model: str = "trixon-demo-v1") -> None:
        super().__init__(model=model)

    def _next_id(self) -> str:
        return f"mock_{uuid.uuid4().hex[:8]}"

    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ProviderResponse:
        if not messages:
            return ProviderResponse(
                text="Hi! I'm Trixon (demo mode). Ask me to inspect your tech stack, list files, read/create a file, or run a command.",
                provider=self.name,
                model=self.model,
            )

        last = messages[-1]

        # Turn 2: Respond cleanly after a tool call was approved, denied, or dry-run
        if last.role == "tool":
            return self._summarize_tool_results(last)

        text = last.content.strip()
        lower = text.lower()

        # 1. Run shell command: "run <cmd>" / "execute <cmd>" / "git status"
        cmd_match = re.match(r"^(?:run|exec|execute|shell)\s+(.+)$", text, flags=re.IGNORECASE)
        if cmd_match:
            cmd = cmd_match.group(1).strip()
            return ProviderResponse(
                tool_calls=[
                    ToolCall(
                        id=self._next_id(),
                        name="run_command",
                        arguments={"command": cmd},
                        reason=f"Run `{cmd}` as requested",
                    )
                ],
                provider=self.name,
                model=self.model,
            )
        if lower in ("git status", "git branch", "git log", "pwd", "whoami"):
            return ProviderResponse(
                tool_calls=[
                    ToolCall(
                        id=self._next_id(),
                        name="run_command",
                        arguments={"command": text},
                        reason=f"Run `{text}` to inspect repository state",
                    )
                ],
                provider=self.name,
                model=self.model,
            )

        # 2. Create / write file: "create <path> with <content>" or "write <path> ..."
        write_match = re.match(
            r"^(?:create|write|make)\s+(?:a\s+file\s+|file\s+)?([^\s]+)(?:\s+(?:with|saying|containing)\s+(.+))?$",
            text,
            flags=re.IGNORECASE,
        )
        if write_match:
            path = write_match.group(1).strip("'\"")
            content = (write_match.group(2) or f"# Created by Trixon CLI\n").strip("'\"")
            if not content.endswith("\n"):
                content += "\n"
            return ProviderResponse(
                tool_calls=[
                    ToolCall(
                        id=self._next_id(),
                        name="write_file",
                        arguments={"path": path, "content": content},
                        reason=f"Create/update `{path}` in workspace",
                    )
                ],
                provider=self.name,
                model=self.model,
            )

        # 3. Read file: "read <path>" / "open <path>" / "show <path>" / "cat <path>"
        read_match = re.match(
            r"^(?:read|open|show|cat|inspect)\s+(?:file\s+)?([^\s]+)$",
            text,
            flags=re.IGNORECASE,
        )
        if read_match and read_match.group(1).lower() not in ("stack", "files", "directory", "repo", "project"):
            path = read_match.group(1).strip("'\"")
            return ProviderResponse(
                tool_calls=[
                    ToolCall(
                        id=self._next_id(),
                        name="read_file",
                        arguments={"path": path},
                        reason=f"Read `{path}` from workspace",
                    )
                ],
                provider=self.name,
                model=self.model,
            )

        # 4. List files
        if any(kw in lower for kw in ("list files", "ls", "show files", "what files", "directory structure", "tree")):
            return ProviderResponse(
                tool_calls=[
                    ToolCall(
                        id=self._next_id(),
                        name="list_files",
                        arguments={"path": ".", "max_depth": 2},
                        reason="List files in the current workspace",
                    )
                ],
                provider=self.name,
                model=self.model,
            )

        # 5. Analyze tech stack
        if any(kw in lower for kw in ("stack", "analyze", "detect", "inspect project", "inspect repo", "demo")):
            return ProviderResponse(
                tool_calls=[
                    ToolCall(
                        id=self._next_id(),
                        name="detect_stack",
                        arguments={"path": "."},
                        reason="Scan workspace manifests and languages to summarize the tech stack",
                    )
                ],
                provider=self.name,
                model=self.model,
            )

        # 6. General conversational response
        return ProviderResponse(
            text=(
                f"I'm running in offline **mock/demo** mode (`{self.model}`).\n\n"
                "Here are a few things you can ask me right now to test the y/n permission flow:\n"
                "  • \"analyze tech stack\"  → runs `detect_stack` (SAFE)\n"
                "  • \"list files\"          → runs `list_files` (SAFE)\n"
                "  • \"read README.md\"      → runs `read_file` (SAFE)\n"
                "  • \"create notes.txt with hello from trixon\" → runs `write_file` (MODERATE)\n"
                "  • \"run git status\"      → runs `run_command` (HIGH RISK)\n\n"
                "When you're ready to talk to a real AI model, set an API key in `.env` "
                "(e.g. `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) or run local Ollama, "
                "then switch anytime with `/provider gemini` (or `openai`, `anthropic`, `ollama`)."
            ),
            provider=self.name,
            model=self.model,
        )

    def _summarize_tool_results(self, tool_msg: Message) -> ProviderResponse:
        lines: list[str] = []
        for res in tool_msg.tool_results:
            if res.denied:
                lines.append(
                    f"Got it — you denied `{res.name}`, so I did not execute it. "
                    "Let me know if you want to try a different command or inspect something else."
                )
            elif res.dry_run:
                lines.append(
                    f"[Dry-run] `{res.name}` was simulated only and made no changes."
                )
            elif not res.ok:
                lines.append(f"`{res.name}` returned an error:\n{res.output}")
            elif res.name == "detect_stack":
                try:
                    data = json.loads(res.output)
                    manifests = ", ".join(data.get("detected_manifests", []))
                    langs = data.get("languages", {})
                    lang_summary = (
                        ", ".join(f"{k} ({v})" for k, v in langs.items())
                        if langs
                        else "No source files detected yet"
                    )
                    lines.append(
                        "Here's what I found in your workspace:\n"
                        f"  • Manifests / tooling : {manifests}\n"
                        f"  • Languages           : {lang_summary}\n"
                        f"  • Total files scanned : {data.get('total_files', 0)}\n"
                        f"  • Git repository      : {'Yes' if data.get('git_repo') else 'No'}"
                    )
                except json.JSONDecodeError:
                    lines.append(res.output)
            else:
                lines.append(f"Completed `{res.name}`:\n{res.output}")

        return ProviderResponse(
            text="\n\n".join(lines),
            provider=self.name,
            model=self.model,
        )
