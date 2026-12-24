"""Configuration loading for Trixon CLI (CLI flags > env > .env > config.json > defaults)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from trixon_cli.models import PermissionMode

DEFAULT_MODELS: dict[str, str] = {
    "mock": "trixon-demo-v1",
    "gemini": "gemini-helium",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-sonnet-4-20250514",
    "ollama": "llama3.2",
}

SUPPORTED_PROVIDERS = ("auto", "mock", "gemini", "openai", "anthropic", "ollama")


def parse_dotenv(path: Path) -> dict[str, str]:
    """Minimal, dependency-free `.env` parser."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values

    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[7:].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def save_dotenv_values(path: Path, updates: dict[str, str]) -> Path:
    """Create or update key=value pairs in a `.env` file with owner-only permissions."""
    lines: list[str] = []
    if path.is_file():
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    remaining = dict(updates)
    new_lines: list[str] = []
    for raw_line in lines:
        stripped = raw_line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.partition("=")[0].strip()
            if key.startswith("export "):
                key = key[7:].strip()
            if key in remaining:
                val = remaining.pop(key)
                new_lines.append(f"{key}={val}")
                continue
        new_lines.append(raw_line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def _load_json_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


@dataclass
class TrixonConfig:
    """Runtime settings for a Trixon CLI session."""

    workspace: Path = field(default_factory=lambda: Path.cwd().resolve())
    provider: str = "auto"
    model: str | None = None
    permission_mode: PermissionMode = PermissionMode.STRICT
    max_tool_rounds: int = 8
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str | None = None
    ollama_host: str = "http://localhost:11434"

    def resolve_provider(self) -> str:
        """Pick an active provider, auto-detecting configured API keys or falling back to mock."""
        chosen = self.provider.lower().strip()
        if chosen != "auto":
            return chosen
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        if self.anthropic_api_key:
            return "anthropic"
        return "mock"

    def resolve_model(self, provider_name: str | None = None) -> str:
        """Return the explicit model override or the default model for the active provider."""
        if self.model:
            return self.model
        active = provider_name or self.resolve_provider()
        return DEFAULT_MODELS.get(active, "trixon-demo-v1")

    @classmethod
    def load(
        cls,
        workspace: Path | None = None,
        provider_override: str | None = None,
        model_override: str | None = None,
        permission_mode_override: str | None = None,
    ) -> TrixonConfig:
        """Build configuration from files, environment variables, and CLI flags."""
        ws = (workspace or Path.cwd()).resolve()

        # Merge optional JSON configs: ~/.trixon/config.json < <workspace>/.trixon.json
        file_cfg: dict[str, Any] = {}
        try:
            home_cfg = _load_json_config(Path.home() / ".trixon" / "config.json")
            file_cfg.update(home_cfg)
        except RuntimeError:
            pass
        file_cfg.update(_load_json_config(ws / ".trixon.json"))

        # Merge `.env` without mutating process environment
        dotenv_values = parse_dotenv(ws / ".env")

        def get_env(key: str, default: str | None = None) -> str | None:
            val = os.environ.get(key)
            if val is not None and val != "":
                return val
            dot = dotenv_values.get(key)
            if dot is not None and dot != "":
                return dot
            return default

        provider = (
            provider_override
            or get_env("TRIXON_PROVIDER")
            or str(file_cfg.get("provider", "auto"))
        ).lower().strip()

        model = model_override or get_env("TRIXON_MODEL") or file_cfg.get("model")

        raw_mode = (
            permission_mode_override
            or get_env("TRIXON_PERMISSION_MODE")
            or str(file_cfg.get("permission_mode", PermissionMode.STRICT.value))
        ).lower().strip()
        try:
            permission_mode = PermissionMode(raw_mode)
        except ValueError:
            permission_mode = PermissionMode.STRICT

        return cls(
            workspace=ws,
            provider=provider,
            model=str(model) if model else None,
            permission_mode=permission_mode,
            max_tool_rounds=int(file_cfg.get("max_tool_rounds", 8)),
            gemini_api_key=get_env("GEMINI_API_KEY") or get_env("GOOGLE_API_KEY"),
            openai_api_key=get_env("OPENAI_API_KEY"),
            openai_base_url=(
                get_env("OPENAI_BASE_URL")
                or str(file_cfg.get("openai_base_url", "https://api.openai.com/v1"))
            ).rstrip("/"),
            anthropic_api_key=get_env("ANTHROPIC_API_KEY"),
            ollama_host=(
                get_env("OLLAMA_HOST")
                or str(file_cfg.get("ollama_host", "http://localhost:11434"))
            ).rstrip("/"),
        )
