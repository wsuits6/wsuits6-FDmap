import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fdmap import cli
from fdmap.config import load_config, make_default_config


class CliTests(unittest.TestCase):
    def test_hidden_config_resolves_project_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            config_dir = project_dir / ".fdmap"
            config_dir.mkdir()
            config_path = config_dir / "fdmap.config.json"
            config_path.write_text(
                json.dumps({"name": "Test", "baseUrl": "http://localhost:5173"}),
                encoding="utf-8",
            )
            config = load_config(config_path)
        self.assertEqual(config.project_dir, project_dir)

    def test_bare_command_runs_scan(self) -> None:
        with patch.object(cli, "cmd_scan", return_value=0) as scan:
            with patch.object(sys, "argv", ["fdmap"]):
                with self.assertRaises(SystemExit) as result:
                    cli.main()
        self.assertEqual(result.exception.code, 0)
        scan.assert_called_once()

    def test_detect_dev_command_forwards_port(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            (project_dir / "package.json").write_text(
                json.dumps({"scripts": {"dev": "vite"}}),
                encoding="utf-8",
            )
            with patch.object(cli.shutil, "which", return_value="/usr/bin/npm"):
                command = cli._detect_dev_command(project_dir, port=5174)
        self.assertEqual(command, ["npm", "run", "dev", "--", "--port", "5174"])

    def test_autostart_uses_next_port_when_default_is_busy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            (project_dir / "package.json").write_text(
                json.dumps({"scripts": {"dev": "vite"}}),
                encoding="utf-8",
            )
            config = make_default_config("http://localhost:5173")
            config.config_path = project_dir / "fdmap.config.json"
            process = unittest.mock.Mock()
            process.poll.return_value = None
            args = type("Args", (), {"target": None, "no_start": False, "start_command": None})()

            with (
                patch.object(cli.shutil, "which", return_value="/usr/bin/npm"),
                patch.object(cli, "_find_available_port", return_value=5174),
                patch.object(cli, "_target_reachable", return_value=True),
                patch.object(cli.subprocess, "Popen", return_value=process) as popen,
            ):
                started = cli._ensure_target_running(config, args)

        self.assertIs(started, process)
        self.assertEqual(config.base_url, "http://localhost:5174")
        self.assertEqual(popen.call_args.args[0], ["npm", "run", "dev", "--", "--port", "5174"])
        self.assertEqual(popen.call_args.kwargs["env"]["PORT"], "5174")


if __name__ == "__main__":
    unittest.main()
