"""Allow running Trixon CLI via `python3 -m trixon_cli`."""

from __future__ import annotations

from trixon_cli.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
