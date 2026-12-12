from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_pipeline import VALID_ROW, write_wigle_csv

from wireless_analyzer import __version__
from wireless_analyzer.cli import build_parser, main


def run_cli(*args: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_successful_run_prints_summary_and_writes_report(self) -> None:
        source = self.root / "export.csv"
        write_wigle_csv(source, [VALID_ROW, VALID_ROW], compressed=False)
        output = self.root / "out"

        code, stdout, stderr = run_cli("--input", str(source), "--output", str(output))

        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("1 accepted, 1 rejected, 1 duplicates", stdout)
        report = json.loads((output / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["accepted_rows"], 1)

    def test_missing_input_file_returns_2(self) -> None:
        code, stdout, stderr = run_cli("--input", str(self.root / "missing.csv"))
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("Analysis failed", stderr)

    def test_schema_error_returns_2(self) -> None:
        source = self.root / "no_mac.csv"
        source.write_text("SSID,RSSI\nnet,-50\n", encoding="utf-8")
        code, _, stderr = run_cli("--input", str(source), "--output", str(self.root / "out"))
        self.assertEqual(code, 2)
        self.assertIn("MAC or BSSID", stderr)

    def test_unwritable_output_returns_2_without_leaking_paths(self) -> None:
        source = self.root / "export.csv"
        write_wigle_csv(source, [VALID_ROW], compressed=False)
        error = PermissionError("/secret/path")
        with patch("wireless_analyzer.cli.run_pipeline", side_effect=error):
            code, _, stderr = run_cli("--input", str(source))
        self.assertEqual(code, 2)
        self.assertIn("PermissionError", stderr)
        self.assertNotIn("/secret/path", stderr)

    def test_input_is_required(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            build_parser().parse_args([])
        self.assertEqual(ctx.exception.code, 2)

    def test_version_flag(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn(__version__, stdout.getvalue())

    def test_python_dash_m_entry_point(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "wireless_analyzer", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(__version__, result.stdout)


if __name__ == "__main__":
    unittest.main()
