# Trixon AI Ecosystem — CLI Interface (`feat/cli-interface`)

**Trixon CLI** is an interactive AI tech-stack assistant you can talk to in your terminal, with human-in-the-loop **`y/n` permission controls** before the AI inspects files, edits code, or runs shell commands.

## Features

- **Conversational terminal chat** — talk naturally in an interactive REPL or run one-shot prompts (`--once`).
- **Built-in `y/n` Permission Engine** — every tool call pauses with a risk-tagged card (`SAFE`, `MODERATE`, `HIGH RISK`) and lets you choose:
  - `y` — allow once
  - `n` (or `Enter`) — deny safely (default)
  - `a` — always allow that tool for the current session
  - `?` — inspect full action payload before deciding
- **Permission modes** — `strict` (default: ask `y/n` for everything), `standard` (auto-allow read-only tools), `dry-run` (simulate without executing), and `auto`.
- **Multi-provider AI support** — plug in **Google Gemini** (`gemini-helium` via Interactions API), **OpenAI / OpenAI-compatible** (OpenRouter, Groq, etc.), **Anthropic Claude**, **local Ollama**, or start immediately with the built-in offline **`mock` demo provider** (zero API keys or packages required).
- **Starter tech-stack tools** — `detect_stack`, `list_files`, `read_file`, `write_file`, and `run_command`, all workspace-scoped and logged in `/audit`.

## Quick Start (Zero Dependencies)

Requires Python 3.9+ (no `pip install` needed to try it right away):

```bash
./trixon
```

Or run with `python3`:

```bash
python3 trixon
```

Without any API keys configured, Trixon launches in **demo (`mock`) mode** so you can immediately try the chat + `y/n` permission loop:

```text
you ❯ analyze tech stack
you ❯ list files
you ❯ create notes.txt with hello from trixon
you ❯ run git status
```

## Connecting a Real AI Model

**Easiest way (interactive setup wizard):**

```bash
./trixon --setup
```

Or inside Trixon CLI, type `/setup gemini` (or `openai`, `anthropic`, `ollama`). It securely asks for your API key, saves it to `.env` (which is gitignored), and switches immediately.

**Manual setup:**

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Add any key you want to use (`.env` is gitignored):
   - **Gemini**: `GEMINI_API_KEY=...` (default model: `gemini-helium`)
   - **OpenAI / compatible**: `OPENAI_API_KEY=...` (optional `OPENAI_BASE_URL=...`)
   - **Anthropic**: `ANTHROPIC_API_KEY=...`
   - **Ollama (local)**: start `ollama serve`, then launch `./trixon --provider ollama`

Optional SDK install (recommended for Gemini):

```bash
pip install -e ".[gemini]"   # installs google-genai>=3.8.0
# or install everything:
pip install -e ".[all]"
```

## Slash Commands (Inside Trixon CLI)

| Command | Description |
| --- | --- |
| `/help` | List available commands |
| `/provider [name]` | Show or switch provider (`mock`, `gemini`, `openai`, `anthropic`, `ollama`) |
| `/model [name]` | Show or switch the active model |
| `/permissions [mode]` | Switch mode (`strict`, `standard`, `dry-run`, `auto`) or `reset` session rules |
| `/tools` | Show registered actions and risk levels |
| `/stack` | Inspect the workspace tech stack |
| `/audit` | View every approved/denied action from this session |
| `/clear` | Clear chat history |
| `/exit` | Quit Trixon CLI |

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
