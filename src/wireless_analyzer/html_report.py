"""Self-contained HTML version of the report: one file, charts embedded, no external requests."""

from __future__ import annotations

import base64
from collections.abc import Iterable, Mapping
from html import escape
from pathlib import Path
from typing import Any

from wireless_analyzer import __version__

HTML_REPORT_NAME = "report.html"

CHART_TITLES = {
    "wifi_security.png": "Wi-Fi networks by security",
    "channels.png": "Wi-Fi observations by channel",
    "signal_strength.png": "Wi-Fi signal strength",
    "geographic_density.png": "Coarse geographic density",
}

STYLE = """
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0; color: #1d2327;
       background: #f6f7f9; }
main { max-width: 1040px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { margin: 0 0 4px; font-size: 28px; }
h2 { margin: 40px 0 12px; font-size: 20px; }
.sub { color: #5f6b76; margin: 0 0 24px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
.card { background: #fff; border: 1px solid #e3e6ea; border-radius: 10px; padding: 14px 16px; }
.card .value { font-size: 26px; font-weight: 600; }
.card .label { color: #5f6b76; font-size: 13px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(440px, 1fr)); gap: 16px; }
table { border-collapse: collapse; width: 100%; background: #fff; border: 1px solid #e3e6ea; }
th, td { padding: 7px 10px; border-bottom: 1px solid #eef0f2; text-align: left; font-size: 14px; }
th { background: #f0f2f5; font-weight: 600; }
th + th { text-align: right; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
figure { margin: 0; background: #fff; border: 1px solid #e3e6ea; border-radius: 10px;
         padding: 12px; }
figure img { width: 100%; height: auto; }
figcaption { font-weight: 600; margin-bottom: 8px; }
footer { margin-top: 40px; color: #5f6b76; font-size: 13px; }
"""


def _number(value: object) -> str:
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return escape(str(value))


def _table(headers: Iterable[str], rows: Iterable[Iterable[object]]) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = []
    for row in rows:
        cells = []
        for cell in row:
            numeric = (isinstance(cell, (int, float)) and not isinstance(cell, bool)) or (
                isinstance(cell, str) and cell.endswith("%")
            )
            css = ' class="num"' if numeric else ""
            cells.append(f"<td{css}>{_number(cell)}</td>")
        body.append(f"<tr>{''.join(cells)}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def _counts_table(title: str, counts: Mapping[str, int], label: str) -> str:
    if not counts:
        return ""
    total = sum(counts.values()) or 1
    rows = [(name, count, f"{count * 100 / total:.1f}%") for name, count in counts.items()]
    return f"<section><h2>{escape(title)}</h2>{_table([label, 'Count', 'Share'], rows)}</section>"


def _card(value: object, label: str) -> str:
    return (
        f'<div class="card"><div class="value">{_number(value)}</div>'
        f'<div class="label">{escape(label)}</div></div>'
    )


def render_html(report: Mapping[str, Any], output_dir: Path) -> str:
    """Build the HTML text from report.json's data and the chart files in ``output_dir``."""
    unique = report.get("unique_networks") or {}
    cards = [
        _card(report.get("input_rows", 0), "Input rows"),
        _card(report.get("accepted_rows", 0), "Accepted"),
        _card(report.get("rejected_rows", 0), "Rejected"),
        _card(report.get("duplicate_rows", 0), "Duplicates"),
    ]
    if unique:
        cards.append(_card(unique.get("total", 0), "Unique networks"))
        mean = unique.get("mean_observations_per_network", 0)
        cards.append(_card(mean, "Observations per network"))

    sections = [f'<div class="cards">{"".join(cards)}</div>']

    figures = []
    for name in report.get("charts", []):
        path = output_dir / name
        if not path.is_file():
            continue
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        title = CHART_TITLES.get(name, name)
        figures.append(
            f"<figure><figcaption>{escape(title)}</figcaption>"
            f'<img alt="{escape(title)}" src="data:image/png;base64,{data}"></figure>'
        )
    if figures:
        grid = f'<div class="grid">{"".join(figures)}</div>'
        sections.append(f"<section><h2>Charts</h2>{grid}</section>")

    by_type = unique.get("by_type") or {}
    observations = report.get("record_types") or {}
    if by_type or observations:
        kinds = sorted(set(by_type) | set(observations))
        rows = [(kind, by_type.get(kind, 0), observations.get(kind, 0)) for kind in kinds]
        sections.append(
            "<section><h2>Record types</h2>"
            + _table(["Type", "Unique networks", "Observations"], rows)
            + "</section>"
        )
    for title, key, label in (
        ("Wi-Fi security (unique networks)", "wifi_security", "Category"),
        ("Wi-Fi bands (unique networks)", "wifi_bands", "Band"),
        ("Excluded rows", "rejection_counts", "Reason"),
    ):
        sections.append(_counts_table(title, report.get(key) or {}, label))

    summaries = report.get("numeric_summaries") or {}
    if summaries:
        numeric_rows = [
            (column, s["count"], s["min"], s["max"], s["mean"], s["median"])
            for column, s in summaries.items()
        ]
        sections.append(
            "<section><h2>Numeric columns</h2>"
            + _table(["Column", "Count", "Min", "Max", "Mean", "Median"], numeric_rows)
            + "</section>"
        )

    profiles = report.get("column_profiles") or []
    if profiles:
        rows = [(p["name"], p["non_empty_values"], p["missing_values"]) for p in profiles]
        sections.append(
            "<section><h2>Column completeness</h2>"
            + _table(["Column", "Filled", "Missing"], rows)
            + "</section>"
        )

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Wireless dataset report</title>"
        f"<style>{STYLE}</style></head><body><main>"
        "<h1>Wireless dataset report</h1>"
        '<p class="sub">Aggregates only: no MAC addresses, SSIDs or exact coordinates.</p>'
        + "".join(sections)
        + f"<footer>Generated by Wireless Dataset Analyzer {escape(__version__)}.</footer>"
        "</main></body></html>\n"
    )


def write_html_report(report: Mapping[str, Any], output_dir: Path) -> str:
    (output_dir / HTML_REPORT_NAME).write_text(render_html(report, output_dir), encoding="utf-8")
    return HTML_REPORT_NAME
