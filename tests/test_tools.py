"""Unit tests for built-in workspace tools and path safety."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trixon_cli.tools import (
    DetectStackTool,
    ListFilesTool,
    ReadFileTool,
    RunCommandTool,
    ToolExecutionError,
    WriteFileTool,
    resolve_workspace_path,
)


class BuiltinToolsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_workspace_path_blocks_traversal(self) -> None:
        with self.assertRaises(ToolExecutionError):
            resolve_workspace_path(self.ws, "../outside.txt")

    def test_write_read_and_list_files(self) -> None:
        writer = WriteFileTool()
        reader = ReadFileTool()
        lister = ListFilesTool()

        msg = writer.execute({"path": "sub/demo.py", "content": "print('trixon')\n"}, self.ws)
        self.assertIn("Created", msg)

        content = reader.execute({"path": "sub/demo.py"}, self.ws)
        self.assertEqual(content, "print('trixon')\n")

        listed = lister.execute({"path": ".", "max_depth": 2}, self.ws)
        self.assertIn("sub/", listed)
        self.assertIn("sub/demo.py", listed)

    def test_detect_stack_reports_manifests_and_languages(self) -> None:
        (self.ws / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
        (self.ws / "app.py").write_text("x = 1\n", encoding="utf-8")

        raw = DetectStackTool().execute({}, self.ws)
        data = json.loads(raw)
        self.assertIn("Python (pyproject.toml)", data["detected_manifests"])
        self.assertEqual(data["languages"].get("Python"), 1)

    def test_run_command_captures_output(self) -> None:
        out = RunCommandTool().execute({"command": "echo trixon-ok"}, self.ws)
        self.assertIn("exit_code: 0", out)
        self.assertIn("trixon-ok", out)


if __name__ == "__main__":
    unittest.main()
