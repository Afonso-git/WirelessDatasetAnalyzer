"""Aggregate-only reports and privacy-conscious visualizations."""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import mean, median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from wireless_analyzer.html_report import write_html_report
from wireless_analyzer.ingest import Dataset
from wireless_analyzer.validation import (
    NUMERIC_COLUMNS,
    ValidationResult,
    normalized_name,
)
from wireless_analyzer.wifi import (
    SECURITY_CATEGORIES,
    is_wifi,
    record_type,
    security_category,
    wifi_band,
)

COARSE_COORDINATE_BIN_DEGREES = 0.025
MAX_DENSITY_GRID_CELLS_PER_AXIS = 250
GENERATED_CHARTS = {
    "signal_strength.png",
    "wifi_security.png",
    "channels.png",
    "geographic_density.png",
    # Written by versions before 0.2; listed so a re-run removes it
    "authentication_modes.png",
}
BAND_ORDER = ["2.4 GHz", "5 GHz", "6 GHz", "Unknown"]
BAND_COLORS = {"2.4 GHz": "#E76F51", "5 GHz": "#2A9D8F", "6 GHz": "#6A4C93", "Unknown": "#ADB5BD"}
SECURITY_COLORS = {
    "Open": "#D62828",
    "WEP": "#F77F00",
    "WPA": "#FCBF49",
    "WPA2": "#2A9D8F",
    "WPA2/WPA3": "#3A86FF",
    "WPA3": "#264653",
    "Enterprise": "#6A4C93",
    "Unknown": "#ADB5BD",
}


def _column_by_names(columns: list[str], aliases: set[str]) -> str | None:
    for column in columns:
        if normalized_name(column) in aliases:
            return column
    return None


def _network_key(identifier: str) -> str:
    """Case- and separator-insensitive key, so 00-11-... and 00:11:... are one network."""
    return identifier.strip().casefold().replace("-", ":")


def _wifi_rows(result: ValidationResult) -> list[dict[str, str]]:
    type_column = result.type_column
    if type_column is None:
        return list(result.accepted)
    return [row for row in result.accepted if is_wifi(row[type_column], True)]


def _unique_wifi_networks(
    result: ValidationResult, columns: list[str]
) -> dict[str, dict[str, str]]:
    """Last observation of every Wi-Fi network, keyed by BSSID. Kept in memory only."""
    networks: dict[str, dict[str, str]] = {}
    for row in _wifi_rows(result):
        networks[_network_key(row[result.identifier_column])] = row
    return networks


def network_summary(dataset: Dataset, result: ValidationResult) -> dict[str, object]:
    """Aggregate counts of networks, record types, Wi-Fi security and bands. No identifiers."""
    type_column = result.type_column
    observations: Counter[str] = Counter()
    networks_by_type: dict[str, set[str]] = {}
    for row in result.accepted:
        kind = record_type(row[type_column]) if type_column else "WIFI"
        observations[kind] += 1
        networks_by_type.setdefault(kind, set()).add(_network_key(row[result.identifier_column]))

    total_networks = sum(len(keys) for keys in networks_by_type.values())
    wifi_networks = _unique_wifi_networks(result, dataset.columns)
    auth_column = _column_by_names(dataset.columns, {"authmode", "authentication", "security"})
    frequency_column = _column_by_names(dataset.columns, {"frequency"})

    security: Counter[str] = Counter()
    bands: Counter[str] = Counter()
    for row in wifi_networks.values():
        if auth_column:
            security[security_category(row[auth_column])] += 1
        bands[wifi_band(row[frequency_column] if frequency_column else None)] += 1

    return {
        "record_types": dict(sorted(observations.items())),
        "unique_networks": {
            "total": total_networks,
            "by_type": {kind: len(keys) for kind, keys in sorted(networks_by_type.items())},
            "mean_observations_per_network": (
                round(len(result.accepted) / total_networks, 2) if total_networks else 0
            ),
        },
        "wifi_security": {
            category: security[category]
            for category in SECURITY_CATEGORIES
            if security[category]
        },
        "wifi_bands": dict(sorted(bands.items())),
    }


def _save_chart(path: Path, draw: Callable[[], None]) -> None:
    figure = plt.figure(figsize=(9, 5))
    try:
        draw()
        figure.tight_layout()
        figure.savefig(path, dpi=140)
    finally:
        plt.close(figure)


def _numeric_values(
    rows: list[dict[str, str]], column: str
) -> list[float]:
    values = []
    for row in rows:
        try:
            value = float(row[column])
        except (ValueError, KeyError):
            continue
        if math.isfinite(value):
            values.append(value)
    return values


def _numeric_summaries(
    dataset: Dataset, result: ValidationResult
) -> dict[str, dict[str, int | float]]:
    summaries = {}
    for column in dataset.columns:
        if normalized_name(column) not in NUMERIC_COLUMNS:
            continue
        values = _numeric_values(result.accepted, column)
        if not values:
            continue
        summaries[column] = {
            "count": len(values),
            "min": min(values),
            "max": max(values),
            "mean": mean(values),
            "median": median(values),
        }
    return summaries


def _make_charts(
    dataset: Dataset, result: ValidationResult, output_dir: Path
) -> list[str]:
    charts: list[str] = []
    accepted = result.accepted
    wifi_rows = _wifi_rows(result)

    rssi_column = _column_by_names(dataset.columns, {"rssi", "signalstrength"})
    if rssi_column:
        values = _numeric_values(wifi_rows, rssi_column)
        if values:
            def draw_rssi() -> None:
                plt.hist(values, bins=24, color="#276FBF", edgecolor="white")
                plt.title("Wi-Fi signal strength distribution")
                plt.xlabel("RSSI (dBm)")
                plt.ylabel("Observations")

            filename = "signal_strength.png"
            _save_chart(output_dir / filename, draw_rssi)
            charts.append(filename)

    auth_column = _column_by_names(
        dataset.columns, {"authmode", "authentication", "security"}
    )
    if auth_column:
        security = Counter(
            security_category(row[auth_column])
            for row in _unique_wifi_networks(result, dataset.columns).values()
        )
        categories = [category for category in SECURITY_CATEGORIES if security[category]]
        if categories:

            def draw_security() -> None:
                counts = [security[category] for category in categories]
                colors = [SECURITY_COLORS[category] for category in categories]
                bars = plt.barh(
                    list(reversed(categories)),
                    list(reversed(counts)),
                    color=list(reversed(colors)),
                )
                plt.bar_label(bars, padding=3)
                plt.title("Wi-Fi networks by security (unique BSSIDs)")
                plt.xlabel("Networks")

            filename = "wifi_security.png"
            _save_chart(output_dir / filename, draw_security)
            charts.append(filename)

    channel_column = _column_by_names(dataset.columns, {"channel"})
    frequency_column = _column_by_names(dataset.columns, {"frequency"})
    if channel_column:
        # The same channel number exists in several bands (channel 5 in 2.4 and 6 GHz),
        # so bars are grouped and coloured by band.
        counts = Counter(
            (
                wifi_band(row[frequency_column] if frequency_column else None),
                row[channel_column].strip(),
            )
            for row in wifi_rows
            if row[channel_column].strip()
        )
        if counts:
            common = sorted(
                counts.items(),
                key=lambda item: (BAND_ORDER.index(item[0][0]), float(item[0][1])),
            )

            def draw_channels() -> None:
                positions = range(len(common))
                bands = [band for (band, _), _ in common]
                plt.bar(
                    positions,
                    [count for _, count in common],
                    color=[BAND_COLORS[band] for band in bands],
                )
                plt.xticks(positions, [channel for (_, channel), _ in common], rotation=45)
                present = [band for band in BAND_ORDER if band in bands]
                if len(present) > 1 or present != ["Unknown"]:
                    handles = [Patch(color=BAND_COLORS[band], label=band) for band in present]
                    plt.legend(handles=handles, title="Band")
                plt.title("Wi-Fi observations by channel")
                plt.xlabel("Channel")
                plt.ylabel("Observations")

            filename = "channels.png"
            _save_chart(output_dir / filename, draw_channels)
            charts.append(filename)

    if result.coordinate_columns:
        lat_column, lon_column = result.coordinate_columns
        points = []
        for row in accepted:
            try:
                lat = float(row[lat_column])
                lon = float(row[lon_column])
            except (ValueError, KeyError):
                continue
            if math.isfinite(lat) and math.isfinite(lon):
                points.append((lat, lon))
        if points:
            def draw_geography() -> None:
                latitudes, longitudes = zip(*points, strict=True)
                latitude_step = max(
                    COARSE_COORDINATE_BIN_DEGREES,
                    (max(latitudes) - min(latitudes))
                    / (MAX_DENSITY_GRID_CELLS_PER_AXIS - 1),
                )
                longitude_step = max(
                    COARSE_COORDINATE_BIN_DEGREES,
                    (max(longitudes) - min(longitudes))
                    / (MAX_DENSITY_GRID_CELLS_PER_AXIS - 1),
                )
                lat_bin_min = math.floor(min(latitudes) / latitude_step)
                lat_bin_max = math.floor(max(latitudes) / latitude_step)
                lon_bin_min = math.floor(min(longitudes) / longitude_step)
                lon_bin_max = math.floor(max(longitudes) / longitude_step)
                latitude_edges = [
                    index * latitude_step
                    for index in range(lat_bin_min, lat_bin_max + 2)
                ]
                longitude_edges = [
                    index * longitude_step
                    for index in range(lon_bin_min, lon_bin_max + 2)
                ]
                plt.hist2d(
                    longitudes,
                    latitudes,
                    bins=(longitude_edges, latitude_edges),
                    cmap="viridis",
                )
                plt.title("Coarse geographic observation density")
                plt.xlabel("Longitude (coarsened)")
                plt.ylabel("Latitude (coarsened)")
                plt.xticks([])
                plt.yticks([])

            filename = "geographic_density.png"
            _save_chart(output_dir / filename, draw_geography)
            charts.append(filename)

    return charts


def write_outputs(
    dataset: Dataset,
    profile: dict[str, object],
    result: ValidationResult,
    output_dir: Path,
) -> dict[str, object]:
    """Write deterministic aggregate output; raw records are never exported."""
    output_dir.mkdir(parents=True, exist_ok=True)
    accepted_count = len(result.accepted)
    rejected_count = sum(result.rejection_counts.values())
    coordinate_count = 0
    if result.coordinate_columns:
        lat_column, lon_column = result.coordinate_columns
        coordinate_count = sum(
            row.get(lat_column, "").strip().casefold()
            not in {"", "na", "n/a", "null", "none"}
            and row.get(lon_column, "").strip().casefold()
            not in {"", "na", "n/a", "null", "none"}
            for row in result.accepted
        )

    charts = _make_charts(dataset, result, output_dir)
    for stale_chart in GENERATED_CHARTS.difference(charts):
        (output_dir / stale_chart).unlink(missing_ok=True)
    report: dict[str, object] = {
        **profile,
        "accepted_rows": accepted_count,
        "rejected_rows": rejected_count,
        "rejection_counts": result.rejection_counts,
        "duplicate_rows": result.duplicate_count,
        "malformed_rows": result.malformed_row_count,
        "numeric_summaries": _numeric_summaries(dataset, result),
        "valid_coordinate_rows": coordinate_count,
        **network_summary(dataset, result),
        "charts": charts,
    }
    report_path = output_dir / "report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    write_html_report(report, output_dir)
    return report
