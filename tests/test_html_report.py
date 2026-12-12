from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_pipeline import VALID_ROW, write_wigle_csv

from wireless_analyzer.html_report import render_html
from wireless_analyzer.pipeline import run_pipeline


class HtmlReportTests(unittest.TestCase):
    def test_pipeline_writes_self_contained_html_without_identifiers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "export.csv"
            write_wigle_csv(source, [VALID_ROW], compressed=False)
            report = run_pipeline(source, root / "out")

            html = (root / "out" / "report.html").read_text(encoding="utf-8")

        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertEqual(html.count("data:image/png;base64,"), len(report["charts"]))
        self.assertNotIn("src=\"http", html)
        self.assertNotIn(VALID_ROW[0], html)  # MAC
        self.assertNotIn(VALID_ROW[1], html)  # SSID
        self.assertNotIn(VALID_ROW[6], html)  # latitude

    def test_values_are_escaped(self) -> None:
        report = {
            "input_rows": 1,
            "charts": [],
            "column_profiles": [
                {"name": "<script>alert(1)</script>", "non_empty_values": 1, "missing_values": 0}
            ],
        }
        html = render_html(report, Path("."))
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_missing_chart_files_are_skipped(self) -> None:
        html = render_html({"charts": ["channels.png"]}, Path("/nonexistent"))
        self.assertNotIn("<img", html)


if __name__ == "__main__":
    unittest.main()
