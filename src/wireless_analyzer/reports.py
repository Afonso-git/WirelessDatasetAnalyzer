"""Aggregate-only reports and privacy-conscious visualizations."""

from __future__ import annotations

import json
import math
from array import array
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


def _finite(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


class Aggregate:
    """Everything the report needs, collected one accepted row at a time.

    Only numbers and counters are kept (plus one small entry per unique network), never the
    rows themselves, so memory grows with the number of networks rather than observations.
    """

    def __init__(
        self,
        columns: list[str],
        identifier_column: str,
        coordinate_columns: tuple[str, str] | None,
        type_column: str | None,
    ) -> None:
        self.identifier_column = identifier_column
        self.coordinate_columns = coordinate_columns
        self.type_column = type_column
        self.auth_column = _column_by_names(columns, {"authmode", "authentication", "security"})
        self.channel_column = _column_by_names(columns, {"channel"})
        self.frequency_column = _column_by_names(columns, {"frequency"})
        self.rssi_column = _column_by_names(columns, {"rssi", "signalstrength"})
        self.numeric_columns = [c for c in columns if normalized_name(c) in NUMERIC_COLUMNS]

        self.accepted = 0
        self.numeric: dict[str, array[float]] = {c: array("d") for c in self.numeric_columns}
        self.wifi_rssi: array[float] = array("d")
        self.channels: Counter[tuple[str, str]] = Counter()
        self.observations: Counter[str] = Counter()
        self.networks_by_type: dict[str, set[str]] = {}
        # Last (security, band) of each Wi-Fi network; keys never leave this object
        self.wifi_networks: dict[str, tuple[str | None, str]] = {}
        self.latitudes: array[float] = array("d")
        self.longitudes: array[float] = array("d")

    @classmethod
    def from_result(cls, columns: list[str], result: ValidationResult) -> Aggregate:
        aggregate = cls(
            columns, result.identifier_column, result.coordinate_columns, result.type_column
        )
        for row in result.accepted:
            aggregate.add(row)
        return aggregate

    def add(self, row: dict[str, str]) -> None:
        self.accepted += 1
        for column in self.numeric_columns:
            value = _finite(row[column])
            if value is not None:
                self.numeric[column].append(value)

        kind = record_type(row[self.type_column]) if self.type_column else "WIFI"
        key = _network_key(row[self.identifier_column])
        self.observations[kind] += 1
        self.networks_by_type.setdefault(kind, set()).add(key)

        if self.type_column is None or is_wifi(row[self.type_column], True):
            band = wifi_band(row[self.frequency_column] if self.frequency_column else None)
            security = security_category(row[self.auth_column]) if self.auth_column else None
            self.wifi_networks[key] = (security, band)
            if self.rssi_column:
                rssi = _finite(row[self.rssi_column])
                if rssi is not None:
                    self.wifi_rssi.append(rssi)
            if self.channel_column:
                channel = row[self.channel_column].strip()
                if channel:
                    self.channels[(band, channel)] += 1

        if self.coordinate_columns:
            lat = _finite(row[self.coordinate_columns[0]])
            lon = _finite(row[self.coordinate_columns[1]])
            if lat is not None and lon is not None:
                self.latitudes.append(lat)
                self.longitudes.append(lon)

    def numeric_summaries(self) -> dict[str, dict[str, int | float]]:
        return {
            column: {
                "count": len(values),
                "min": min(values),
                "max": max(values),
                "mean": mean(values),
                "median": median(values),
            }
            for column, values in self.numeric.items()
            if values
        }

    def security_counts(self) -> Counter[str]:
        return Counter(sec for sec, _ in self.wifi_networks.values() if sec is not None)

    def network_summary(self) -> dict[str, object]:
        """Aggregate counts of networks, record types, Wi-Fi security and bands."""
        total = sum(len(keys) for keys in self.networks_by_type.values())
        security = self.security_counts()
        bands = Counter(band for _, band in self.wifi_networks.values())
        return {
            "record_types": dict(sorted(self.observations.items())),
            "unique_networks": {
                "total": total,
                "by_type": {k: len(v) for k, v in sorted(self.networks_by_type.items())},
                "mean_observations_per_network": (
                    round(self.accepted / total, 2) if total else 0
                ),
            },
            "wifi_security": {c: security[c] for c in SECURITY_CATEGORIES if security[c]},
            "wifi_bands": dict(sorted(bands.items())),
        }


def network_summary(dataset: Dataset, result: ValidationResult) -> dict[str, object]:
    """Aggregate counts of networks, record types, Wi-Fi security and bands. No identifiers."""
    return Aggregate.from_result(dataset.columns, result).network_summary()


def _save_chart(path: Path, draw: Callable[[], None]) -> None:
    figure = plt.figure(figsize=(9, 5))
    try:
        draw()
        figure.tight_layout()
        figure.savefig(path, dpi=140)
    finally:
        plt.close(figure)


def _chart_signal(aggregate: Aggregate, output_dir: Path) -> str | None:
    values = list(aggregate.wifi_rssi)
    if not values:
        return None

    def draw() -> None:
        plt.hist(values, bins=24, color="#276FBF", edgecolor="white")
        plt.title("Wi-Fi signal strength distribution")
        plt.xlabel("RSSI (dBm)")
        plt.ylabel("Observations")

    _save_chart(output_dir / "signal_strength.png", draw)
    return "signal_strength.png"


def _chart_security(aggregate: Aggregate, output_dir: Path) -> str | None:
    security = aggregate.security_counts()
    categories = [category for category in SECURITY_CATEGORIES if security[category]]
    if not categories:
        return None

    def draw() -> None:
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

    _save_chart(output_dir / "wifi_security.png", draw)
    return "wifi_security.png"


def _channel_sort_key(item: tuple[tuple[str, str], int]) -> tuple[int, float, str]:
    (band, channel), _ = item
    number = _finite(channel)
    return (BAND_ORDER.index(band), number if number is not None else math.inf, channel)


def _chart_channels(aggregate: Aggregate, output_dir: Path) -> str | None:
    if not aggregate.channels:
        return None
    # The same channel number exists in several bands (channel 5 in 2.4 and 6 GHz),
    # so bars are grouped and coloured by band.
    common = sorted(aggregate.channels.items(), key=_channel_sort_key)

    def draw() -> None:
        positions = range(len(common))
        bands = [band for (band, _), _ in common]
        plt.bar(
            positions,
            [count for _, count in common],
            color=[BAND_COLORS[band] for band in bands],
        )
        plt.xticks(positions, [channel for (_, channel), _ in common], rotation=45)
        present = [band for band in BAND_ORDER if band in bands]
        if present != ["Unknown"]:
            handles = [Patch(color=BAND_COLORS[band], label=band) for band in present]
            plt.legend(handles=handles, title="Band")
        plt.title("Wi-Fi observations by channel")
        plt.xlabel("Channel")
        plt.ylabel("Observations")

    _save_chart(output_dir / "channels.png", draw)
    return "channels.png"


def _chart_geography(aggregate: Aggregate, output_dir: Path) -> str | None:
    latitudes, longitudes = aggregate.latitudes, aggregate.longitudes
    if not latitudes:
        return None

    def draw() -> None:
        latitude_step = max(
            COARSE_COORDINATE_BIN_DEGREES,
            (max(latitudes) - min(latitudes)) / (MAX_DENSITY_GRID_CELLS_PER_AXIS - 1),
        )
        longitude_step = max(
            COARSE_COORDINATE_BIN_DEGREES,
            (max(longitudes) - min(longitudes)) / (MAX_DENSITY_GRID_CELLS_PER_AXIS - 1),
        )
        lat_bin_min = math.floor(min(latitudes) / latitude_step)
        lat_bin_max = math.floor(max(latitudes) / latitude_step)
        lon_bin_min = math.floor(min(longitudes) / longitude_step)
        lon_bin_max = math.floor(max(longitudes) / longitude_step)
        latitude_edges = [i * latitude_step for i in range(lat_bin_min, lat_bin_max + 2)]
        longitude_edges = [i * longitude_step for i in range(lon_bin_min, lon_bin_max + 2)]
        plt.hist2d(
            list(longitudes),
            list(latitudes),
            bins=(longitude_edges, latitude_edges),
            cmap="viridis",
        )
        plt.title("Coarse geographic observation density")
        plt.xlabel("Longitude (coarsened)")
        plt.ylabel("Latitude (coarsened)")
        plt.xticks([])
        plt.yticks([])

    _save_chart(output_dir / "geographic_density.png", draw)
    return "geographic_density.png"


def _make_aggregate_charts(aggregate: Aggregate, output_dir: Path) -> list[str]:
    charts = []
    for make in (_chart_signal, _chart_security, _chart_channels, _chart_geography):
        name = make(aggregate, output_dir)
        if name:
            charts.append(name)
    return charts


def _make_charts(dataset: Dataset, result: ValidationResult, output_dir: Path) -> list[str]:
    return _make_aggregate_charts(Aggregate.from_result(dataset.columns, result), output_dir)


def write_report(
    profile: dict[str, object],
    validator_result: ValidationResult,
    aggregate: Aggregate,
    output_dir: Path,
) -> dict[str, object]:
    """Write report.json, report.html and the charts; raw records are never exported."""
    output_dir.mkdir(parents=True, exist_ok=True)
    charts = _make_aggregate_charts(aggregate, output_dir)
    for stale_chart in GENERATED_CHARTS.difference(charts):
        (output_dir / stale_chart).unlink(missing_ok=True)
    report: dict[str, object] = {
        **profile,
        "accepted_rows": aggregate.accepted,
        "rejected_rows": sum(validator_result.rejection_counts.values()),
        "rejection_counts": validator_result.rejection_counts,
        "duplicate_rows": validator_result.duplicate_count,
        "malformed_rows": validator_result.malformed_row_count,
        "numeric_summaries": aggregate.numeric_summaries(),
        "valid_coordinate_rows": len(aggregate.latitudes),
        **aggregate.network_summary(),
        "charts": charts,
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    write_html_report(report, output_dir)
    return report


def write_outputs(
    dataset: Dataset,
    profile: dict[str, object],
    result: ValidationResult,
    output_dir: Path,
) -> dict[str, object]:
    """Report for a dataset already in memory (see pipeline.run_pipeline for large files)."""
    return write_report(profile, result, Aggregate.from_result(dataset.columns, result), output_dir)
