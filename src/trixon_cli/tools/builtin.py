"""Built-in tech-stack & workspace tools for Trixon CLI."""

from __future__ import annotations

import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from trixon_cli.models import ActionRisk
from trixon_cli.tools.base import BaseTool, ToolExecutionError

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache", "dist", "build"}

STACK_MARKERS: dict[str, str] = {
    "pyproject.toml": "Python (pyproject.toml)",
    "requirements.txt": "Python (requirements.txt)",
    "Pipfile": "Python (Pipenv)",
    "package.json": "JavaScript / TypeScript (Node.js)",
    "tsconfig.json": "TypeScript",
    "Cargo.toml": "Rust (Cargo)",
    "go.mod": "Go",
    "Gemfile": "Ruby",
    "pom.xml": "Java (Maven)",
    "build.gradle": "Java / Kotlin (Gradle)",
    "Dockerfile": "Docker",
    "docker-compose.yml": "Docker Compose",
    "compose.yaml": "Docker Compose",
    "Makefile": "Make",
    ".github": "GitHub Actions / Config",
}

EXTENSION_LANGS: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (React)",
    ".jsx": "JavaScript (React)",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".rb": "Ruby",
    ".sh": "Shell",
    ".sql": "SQL",
    ".md": "Markdown",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
}


def resolve_workspace_path(workspace: Path, raw_path: str) -> Path:
    """Resolve a path and ensure it stays inside the active workspace."""
    ws = workspace.resolve()
    candidate = Path(raw_path)
    target = (ws / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
    try:
        target.relative_to(ws)
    except ValueError as exc:
        raise ToolExecutionError(
            f"Path '{raw_path}' escapes workspace '{ws}'. Access denied."
        ) from exc
    return target


class DetectStackTool(BaseTool):
    """Inspects the workspace and identifies languages, manifests, and tooling."""

    name = "detect_stack"
    description = "Analyze the workspace directory to identify languages, frameworks, and project tooling."
    risk = ActionRisk.SAFE
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Relative directory path inside workspace (defaults to '.').",
            }
        },
        "required": [],
    }

    def summarize(self, arguments: dict[str, Any]) -> str:
        target = arguments.get("path") or "."
        return f"Inspect project tech stack in '{target}'"

    def execute(self, arguments: dict[str, Any], workspace: Path) -> str:
        rel = str(arguments.get("path") or ".")
        root = resolve_workspace_path(workspace, rel)
        if not root.is_dir():
            raise ToolExecutionError(f"Directory not found: {rel}")

        markers_found: list[str] = []
        for marker, label in STACK_MARKERS.items():
            if (root / marker).exists():
                markers_found.append(label)

        lang_counts: Counter[str] = Counter()
        total_files = 0
        for item in root.rglob("*"):
            if any(part in SKIP_DIRS for part in item.relative_to(root).parts):
                continue
            if item.is_file():
                total_files += 1
                lang = EXTENSION_LANGS.get(item.suffix.lower())
                if lang:
                    lang_counts[lang] += 1

        report = {
            "workspace": str(root),
            "git_repo": (root / ".git").exists(),
            "detected_manifests": markers_found or ["None detected yet"],
            "total_files": total_files,
            "languages": dict(lang_counts.most_common(10)),
        }
        return json.dumps(report, indent=2)


class ListFilesTool(BaseTool):
    """Lists files and folders within the workspace."""

    name = "list_files"
    description = "List files and subdirectories inside a workspace path."
    risk = ActionRisk.SAFE
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Directory relative to workspace (defaults to '.').",
            },
            "max_depth": {
                "type": "integer",
                "description": "Maximum directory traversal depth (default 2).",
            },
        },
        "required": [],
    }

    def summarize(self, arguments: dict[str, Any]) -> str:
        rel = arguments.get("path") or "."
        depth = arguments.get("max_depth", 2)
        return f"List files in '{rel}' (depth <= {depth})"

    def execute(self, arguments: dict[str, Any], workspace: Path) -> str:
        rel = str(arguments.get("path") or ".")
        max_depth = max(1, min(int(arguments.get("max_depth", 2)), 5))
        root = resolve_workspace_path(workspace, rel)
        if not root.is_dir():
            raise ToolExecutionError(f"Directory not found: {rel}")

        entries: list[str] = []

        def walk(directory: Path, depth: int) -> None:
            if depth > max_depth:
                return
            for child in sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if child.name in SKIP_DIRS:
                    continue
                rel_child = child.relative_to(root)
                suffix = "/" if child.is_dir() else ""
                entries.append(f"{rel_child}{suffix}")
                if child.is_dir() and depth < max_depth:
                    walk(child, depth + 1)

        walk(root, 1)
        return "\n".join(entries) if entries else "(directory is empty)"


class ReadFileTool(BaseTool):
    """Reads the contents of a text file inside the workspace."""

    name = "read_file"
    description = "Read a text file inside the workspace."
    risk = ActionRisk.SAFE
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Path to the file relative to the workspace.",
            },
            "max_chars": {
                "type": "integer",
                "description": "Maximum number of characters to return (default 8000).",
            },
        },
        "required": ["path"],
    }

    def summarize(self, arguments: dict[str, Any]) -> str:
        return f"Read file '{arguments.get('path', '')}'"

    def execute(self, arguments: dict[str, Any], workspace: Path) -> str:
        raw_path = str(arguments.get("path") or "").strip()
        if not raw_path:
            raise ToolExecutionError("Missing required argument: 'path'")
        target = resolve_workspace_path(workspace, raw_path)
        if not target.is_file():
            raise ToolExecutionError(f"File not found: {raw_path}")

        max_chars = max(200, min(int(arguments.get("max_chars", 8000)), 40000))
        content = target.read_text(encoding="utf-8", errors="replace")
        if len(content) > max_chars:
            return content[:max_chars] + f"\n... [truncated {len(content) - max_chars} chars]"
        return content


class WriteFileTool(BaseTool):
    """Creates or overwrites a text file inside the workspace."""

    name = "write_file"
    description = "Create or overwrite a text file inside the workspace."
    risk = ActionRisk.MODERATE
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Destination file path relative to the workspace.",
            },
            "content": {
                "type": "string",
                "description": "Full text content to write to the file.",
            },
        },
        "required": ["path", "content"],
    }

    def summarize(self, arguments: dict[str, Any]) -> str:
        path = str(arguments.get("path", ""))
        content = str(arguments.get("content", ""))
        line_count = len(content.splitlines()) or (1 if content else 0)
        return f"Write '{path}' ({len(content)} chars, {line_count} lines)"

    def preview(self, arguments: dict[str, Any]) -> str:
        return str(arguments.get("content", ""))

    def execute(self, arguments: dict[str, Any], workspace: Path) -> str:
        raw_path = str(arguments.get("path") or "").strip()
        if not raw_path:
            raise ToolExecutionError("Missing required argument: 'path'")
        content = str(arguments.get("content", ""))
        target = resolve_workspace_path(workspace, raw_path)
        existed = target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        verb = "Updated" if existed else "Created"
        return f"{verb} {target.relative_to(workspace.resolve())} ({len(content)} bytes)."


class RunCommandTool(BaseTool):
    """Runs a shell command inside the workspace (high risk, always gated)."""

    name = "run_command"
    description = "Execute a terminal/shell command in the workspace directory."
    risk = ActionRisk.HIGH
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "Shell command to execute.",
            },
            "timeout_seconds": {
                "type": "integer",
                "description": "Command timeout in seconds (default 30, max 120).",
            },
        },
        "required": ["command"],
    }

    def summarize(self, arguments: dict[str, Any]) -> str:
        return f"$ {arguments.get('command', '')}"

    def execute(self, arguments: dict[str, Any], workspace: Path) -> str:
        command = str(arguments.get("command") or "").strip()
        if not command:
            raise ToolExecutionError("Missing required argument: 'command'")
        timeout = max(1, min(int(arguments.get("timeout_seconds", 30)), 120))
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(workspace.resolve()),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise ToolExecutionError(f"Command timed out after {timeout}s: {command}") from exc

        chunks: list[str] = [f"exit_code: {proc.returncode}"]
        if proc.stdout.strip():
            chunks.append(proc.stdout.rstrip())
        if proc.stderr.strip():
            chunks.append(f"[stderr]\n{proc.stderr.rstrip()}")
        output = "\n".join(chunks)
        if len(output) > 12000:
            output = output[:12000] + "\n... [output truncated]"
        return output
