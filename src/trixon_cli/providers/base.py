"""Provider abstraction and shared stdlib HTTP helper for Trixon CLI."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Any

from trixon_cli.models import Message, ProviderResponse, ToolSpec


class ProviderError(RuntimeError):
    """Raised when an AI provider call fails or is misconfigured."""


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: int = 60,
) -> dict[str, Any]:
    """Send an HTTP POST JSON request using only the Python standard library."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ProviderError(f"HTTP {exc.code} from {url}: {detail[:500]}") from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"Network error contacting {url}: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Invalid JSON response from {url}: {exc}") from exc


class BaseProvider(ABC):
    """Common interface implemented by all Trixon AI model backends."""

    name: str
    model: str

    def __init__(self, model: str) -> None:
        self.model = model

    def reset(self) -> None:
        """Reset any server-side conversation state (e.g., on /clear)."""

    @abstractmethod
    def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ProviderResponse:
        """Send conversation state to the model and return text and/or tool calls."""
