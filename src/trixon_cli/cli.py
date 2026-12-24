"""Command-line entry point and interactive REPL for Trixon CLI."""

from __future__ import annotations

import argparse
import getpass
from pathlib import Path
from typing import Callable, Sequence

from trixon_cli import __version__
from trixon_cli.agent import TrixonAgent
from trixon_cli.config import (
    DEFAULT_MODELS,
    SUPPORTED_PROVIDERS,
    TrixonConfig,
    save_dotenv_values,
)
from trixon_cli.models import PermissionMode
from trixon_cli.permissions import PermissionManager
from trixon_cli.providers import ProviderError, create_provider
from trixon_cli.tools import create_default_registry
from trixon_cli.ui import TerminalUI

try:
    import readline  # noqa: F401  # Enables arrow-key history in interactive terminals
except ImportError:
    pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trixon",
        description="Trixon CLI — Conversational AI tech-stack assistant with y/n permission controls.",
    )
    parser.add_argument(
        "--provider",
        choices=SUPPORTED_PROVIDERS,
        default=None,
        help="AI backend to use (default: auto-detect API key or fall back to mock).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Override the model name for the active provider.",
    )
    parser.add_argument(
        "--permissions",
        choices=[m.value for m in PermissionMode],
        default=None,
        help="Permission policy: strict (default, ask y/n always), standard, dry-run, or auto.",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="Target workspace directory (defaults to current working directory).",
    )
    parser.add_argument(
        "--once",
        metavar="PROMPT",
        default=None,
        help="Run a single prompt and exit instead of starting the interactive REPL.",
    )
    parser.add_argument(
        "--setup",
        action="store_true",
        help="Run interactive provider & API key setup (saved to .env) before chatting.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color output.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"trixon-cli {__version__}",
    )
    return parser


def _print_help(ui: TerminalUI) -> None:
    ui.write("")
    ui.write("Trixon CLI Commands")
    ui.write("───────────────────")
    commands = [
        ("/help", "Show this help message"),
        ("/setup [provider]", "Interactive setup wizard to save an API key (e.g. /setup gemini)"),
        ("/provider [name]", "Show or switch provider (mock, gemini, openai, anthropic, ollama)"),
        ("/model [name]", "Show or switch the active model"),
        ("/permissions [mode]", "Switch mode (strict, standard, dry-run, auto) or 'reset' session rules"),
        ("/tools", "List registered actions and their risk levels"),
        ("/stack", "Ask Trixon to analyze the current workspace tech stack"),
        ("/audit", "Display the permission audit log for this session"),
        ("/clear", "Clear conversation history"),
        ("/exit", "Quit Trixon CLI (also /quit or Ctrl+D)"),
    ]
    for cmd, desc in commands:
        ui.write(f"  {cmd:<22} {desc}")
    ui.write("")


def _run_setup_wizard(
    config: TrixonConfig,
    ui: TerminalUI,
    provider_hint: str | None = None,
    input_fn: Callable[[str], str] = input,
    secret_fn: Callable[[str], str] = getpass.getpass,
) -> bool:
    """Interactive setup wizard that saves provider credentials into workspace `.env`."""
    ui.write("")
    ui.write("Trixon Provider Setup (saved locally to .env — never committed to Git)")
    ui.write("──────────────────────────────────────────────────────────────────────")

    valid_choices = ("gemini", "openai", "anthropic", "ollama", "mock")
    chosen = (provider_hint or "").lower().strip()
    if chosen not in valid_choices:
        try:
            raw = input_fn("Provider [gemini / openai / anthropic / ollama / mock] (default: gemini): ")
        except (KeyboardInterrupt, EOFError):
            ui.write("")
            ui.print_info("Setup cancelled.")
            return False
        chosen = raw.strip().lower() or "gemini"

    if chosen not in valid_choices:
        ui.print_error(f"Unknown provider '{chosen}'. Choose one of: {', '.join(valid_choices)}")
        return False

    updates: dict[str, str] = {"TRIXON_PROVIDER": chosen}

    if chosen == "gemini":
        ui.print_info("Get a Google AI Studio key (starts with 'AIza') at: https://aistudio.google.com/apikey")
        try:
            key = secret_fn("Paste your GEMINI_API_KEY (hidden while typing): ").strip()
        except (KeyboardInterrupt, EOFError):
            ui.write("")
            ui.print_info("Setup cancelled.")
            return False
        if not key:
            ui.print_warning("No API key entered. Setup cancelled.")
            return False
        if key.startswith("AQ."):
            ui.print_error(
                "That looks like a Vertex AI Express key ('AQ....'), which the Gemini Developer API rejects. "
                "Please create a Google AI Studio key (starts with 'AIza...') at https://aistudio.google.com/apikey."
            )
            return False
        updates["GEMINI_API_KEY"] = key
        config.gemini_api_key = key

    elif chosen == "openai":
        try:
            key = secret_fn("Paste your OPENAI_API_KEY (hidden while typing): ").strip()
            base_url = input_fn(f"Base URL (Enter for {config.openai_base_url}): ").strip()
        except (KeyboardInterrupt, EOFError):
            ui.write("")
            ui.print_info("Setup cancelled.")
            return False
        if not key:
            ui.print_warning("No API key entered. Setup cancelled.")
            return False
        updates["OPENAI_API_KEY"] = key
        config.openai_api_key = key
        if base_url:
            updates["OPENAI_BASE_URL"] = base_url.rstrip("/")
            config.openai_base_url = base_url.rstrip("/")

    elif chosen == "anthropic":
        try:
            key = secret_fn("Paste your ANTHROPIC_API_KEY (hidden while typing): ").strip()
        except (KeyboardInterrupt, EOFError):
            ui.write("")
            ui.print_info("Setup cancelled.")
            return False
        if not key:
            ui.print_warning("No API key entered. Setup cancelled.")
            return False
        updates["ANTHROPIC_API_KEY"] = key
        config.anthropic_api_key = key

    elif chosen == "ollama":
        try:
            host = input_fn(f"Ollama host (Enter for {config.ollama_host}): ").strip()
        except (KeyboardInterrupt, EOFError):
            ui.write("")
            ui.print_info("Setup cancelled.")
            return False
        if host:
            updates["OLLAMA_HOST"] = host.rstrip("/")
            config.ollama_host = host.rstrip("/")

    default_model = DEFAULT_MODELS[chosen]
    try:
        model_choice = input_fn(f"Model name (Enter for default '{default_model}'): ").strip()
    except (KeyboardInterrupt, EOFError):
        ui.write("")
        ui.print_info("Setup cancelled.")
        return False

    config.provider = chosen
    config.model = model_choice or None
    updates["TRIXON_MODEL"] = model_choice

    env_path = save_dotenv_values(config.workspace / ".env", updates)
    ui.print_success(
        f"Saved `{chosen}` settings to {env_path.name} (model: `{config.resolve_model(chosen)}`)."
    )
    return True


def _handle_slash_command(
    raw_line: str,
    agent: TrixonAgent,
    config: TrixonConfig,
    ui: TerminalUI,
    input_fn: Callable[[str], str] = input,
    secret_fn: Callable[[str], str] = getpass.getpass,
) -> bool:
    """Execute a REPL slash command. Returns False when the session should exit."""
    parts = raw_line.strip().split()
    cmd = parts[0].lower()
    args = parts[1:]

    if cmd in ("/exit", "/quit", "/q"):
        ui.print_info("Goodbye from Trixon CLI.")
        return False

    if cmd == "/help":
        _print_help(ui)
        return True

    if cmd == "/setup":
        hint = args[0].lower() if args else None
        if _run_setup_wizard(config, ui, provider_hint=hint, input_fn=input_fn, secret_fn=secret_fn):
            try:
                new_provider = create_provider(config, provider_name=config.provider)
                agent.set_provider(new_provider)
                ui.print_success(
                    f"Now connected to `{new_provider.name}` (model: `{new_provider.model}`)."
                )
            except ProviderError as exc:
                ui.print_error(str(exc))
        return True

    if cmd == "/clear":
        agent.clear_history()
        ui.print_success("Conversation history cleared.")
        return True

    if cmd == "/tools":
        ui.write("")
        ui.write("Registered Tools")
        ui.write("────────────────")
        for tool in agent.registry.all():
            allowed = " [session-allowed]" if tool.name in agent.permissions.session_allowed_tools else ""
            ui.write(f"  {tool.name:<15} ({tool.risk.value:<8}) — {tool.description}{allowed}")
        ui.write("")
        return True

    if cmd == "/audit":
        ui.print_audit_log(agent.permissions.audit_log)
        return True

    if cmd == "/stack":
        agent.run_turn("Analyze the tech stack of this workspace.")
        return True

    if cmd == "/provider":
        if not args:
            ui.print_info(
                f"Active provider: {agent.provider.name} (model: {agent.provider.model}). "
                f"Available: {', '.join(sorted(DEFAULT_MODELS.keys()))}"
            )
            return True
        target = args[0].lower()
        try:
            config.provider = target
            config.model = None  # Reset model override to new provider's default
            new_provider = create_provider(config, provider_name=target)
            agent.set_provider(new_provider)
            ui.print_success(f"Switched provider to `{new_provider.name}` (model: `{new_provider.model}`).")
        except ProviderError as exc:
            ui.print_error(str(exc))
        return True

    if cmd == "/model":
        if not args:
            ui.print_info(f"Active model: {agent.provider.model} (provider: {agent.provider.name})")
            return True
        new_model = args[0]
        config.model = new_model
        agent.provider.model = new_model
        agent.provider.reset()
        ui.print_success(f"Switched model to `{new_model}`.")
        return True

    if cmd == "/permissions":
        if not args:
            rules = ", ".join(sorted(agent.permissions.session_allowed_tools)) or "none"
            ui.print_info(
                f"Permission mode: {agent.permissions.mode.value} | session-allowed tools: {rules}"
            )
            return True
        arg = args[0].lower()
        if arg == "reset":
            agent.permissions.reset_session_allows()
            ui.print_success("Cleared all session-wide tool approvals.")
            return True
        try:
            new_mode = PermissionMode(arg)
            agent.permissions.mode = new_mode
            ui.print_success(f"Permission mode set to `{new_mode.value}`.")
        except ValueError:
            modes = ", ".join(m.value for m in PermissionMode)
            ui.print_error(f"Unknown mode '{arg}'. Choose one of: {modes}, reset")
        return True

    ui.print_warning(f"Unknown command '{cmd}'. Type /help for available commands.")
    return True


def run_repl(
    agent: TrixonAgent,
    config: TrixonConfig,
    ui: TerminalUI,
    input_fn: Callable[[str], str] = input,
) -> int:
    """Run the interactive terminal conversation loop."""
    ui.print_banner(
        provider=agent.provider.name,
        model=agent.provider.model,
        permission_mode=agent.permissions.mode,
        workspace=str(agent.workspace),
    )

    while True:
        try:
            line = input_fn(ui.prompt_label())
        except KeyboardInterrupt:
            ui.write("")
            ui.print_info("Interrupted. Type /exit to quit.")
            continue
        except EOFError:
            ui.write("")
            ui.print_info("Goodbye from Trixon CLI.")
            return 0

        text = line.strip()
        if not text:
            continue

        if text.startswith("/"):
            should_continue = _handle_slash_command(text, agent, config, ui)
            if not should_continue:
                return 0
            continue

        agent.run_turn(text)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    config = TrixonConfig.load(
        workspace=args.workspace,
        provider_override=args.provider,
        model_override=args.model,
        permission_mode_override=args.permissions,
    )

    ui = TerminalUI(use_color=False if args.no_color else None)

    if args.setup:
        hint = args.provider if args.provider and args.provider != "auto" else None
        _run_setup_wizard(config, ui, provider_hint=hint)

    try:
        provider = create_provider(config)
    except ProviderError as exc:
        ui.print_error(str(exc))
        return 1

    registry = create_default_registry()
    permissions = PermissionManager(mode=config.permission_mode, ui=ui)
    agent = TrixonAgent(
        provider=provider,
        registry=registry,
        permissions=permissions,
        workspace=config.workspace,
        ui=ui,
        max_tool_rounds=config.max_tool_rounds,
    )

    if args.once:
        agent.run_turn(args.once)
        return 0

    return run_repl(agent, config, ui)


if __name__ == "__main__":
    raise SystemExit(main())
