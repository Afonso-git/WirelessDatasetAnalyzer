"""Schema checks, privacy-safe profiling, and deterministic record cleaning."""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from dataclasses import dataclass

from wireless_analyzer.ingest import Dataset, ParsedRow
from wireless_analyzer.wifi import is_valid_mac, is_wifi

IDENTIFIER_COLUMNS = {"mac", "bssid"}
LATITUDE_COLUMNS = {"currentlatitude", "latitude", "lat"}
LONGITUDE_COLUMNS = {"currentlongitude", "longitude", "lon", "lng"}
TYPE_COLUMNS = {"type"}
NUMERIC_COLUMNS = {
    "channel",
    "frequency",
    "rssi",
    "altitudemeters",
    "accuracymeters",
}
MISSING_VALUES = {"", "na", "n/a", "null", "none"}


class SchemaError(ValueError):
    """Raised when required dataset structure is absent or inconsistent."""


@dataclass(frozen=True)
class ValidationResult:
    """Accepted records and counts for every excluded-record reason."""

    accepted: list[dict[str, str]]
    rejection_counts: dict[str, int]
    duplicate_count: int
    malformed_row_count: int
    coordinate_columns: tuple[str, str] | None
    identifier_column: str = "MAC"
    type_column: str | None = None


def normalized_name(name: str) -> str:
    return "".join(character for character in name.casefold() if character.isalnum())


def _find_column(columns: list[str], candidates: set[str]) -> str | None:
    for column in columns:
        if normalized_name(column) in candidates:
            return column
    return None


def validate_schema(columns: list[str]) -> tuple[str, tuple[str, str] | None]:
    identifier_column = _find_column(
        columns, {normalized_name(name) for name in IDENTIFIER_COLUMNS}
    )
    if identifier_column is None:
        raise SchemaError("A MAC or BSSID column is required.")

    latitude = _find_column(
        columns, {normalized_name(name) for name in LATITUDE_COLUMNS}
    )
    longitude = _find_column(
        columns, {normalized_name(name) for name in LONGITUDE_COLUMNS}
    )
    if (latitude is None) != (longitude is None):
        raise SchemaError("Latitude and longitude columns must be present together.")

    coordinates = (latitude, longitude) if latitude and longitude else None
    return identifier_column, coordinates


class ColumnProfiler:
    """Counts filled and missing values per column, one row at a time."""

    def __init__(self, columns: list[str]) -> None:
        self.columns = columns
        self.rows = 0
        self._filled = [0] * len(columns)

    def add(self, values: list[str]) -> None:
        self.rows += 1
        for index, value in enumerate(values[: len(self.columns)]):
            if value.strip().casefold() not in MISSING_VALUES:
                self._filled[index] += 1

    def result(self, metadata_row_present: bool) -> dict[str, object]:
        return {
            "columns": self.columns,
            "column_profiles": [
                {
                    "name": name,
                    "non_empty_values": filled,
                    "missing_values": self.rows - filled,
                }
                for name, filled in zip(self.columns, self._filled, strict=True)
            ],
            "input_rows": self.rows,
            "wigle_metadata_row_present": metadata_row_present,
        }


def profile_dataset(dataset: Dataset) -> dict[str, object]:
    profiler = ColumnProfiler(dataset.columns)
    for row in dataset.rows:
        profiler.add(row.values)
    return profiler.result(dataset.metadata_row_present)


def find_type_column(columns: list[str]) -> str | None:
    """The WiGLE ``Type`` column (WIFI, BT, BLE, GSM, LTE, ...), when the export has one."""
    return _find_column(columns, TYPE_COLUMNS)


def _row_rejection(
    row: ParsedRow,
    columns: list[str],
    identifier_column: str,
    coordinate_columns: tuple[str, str] | None,
    type_column: str | None = None,
) -> str | None:
    if len(row.values) != len(columns):
        return "wrong_column_count"

    values = dict(zip(columns, row.values, strict=True))
    identifier = values[identifier_column].strip()
    if identifier.casefold() in MISSING_VALUES:
        return "missing_network_identifier"
    # Cell towers and some Bluetooth exports use other identifier formats; only Wi-Fi BSSIDs
    # must be MAC addresses.
    type_value = values[type_column] if type_column else None
    if is_wifi(type_value, type_column is not None) and not is_valid_mac(identifier):
        return "invalid_mac_address"

    for column in columns:
        if normalized_name(column) not in NUMERIC_COLUMNS:
            continue
        text = values[column].strip()
        if text.casefold() in MISSING_VALUES:
            continue
        try:
            numeric_value = float(text)
        except ValueError:
            return "invalid_numeric_value"
        if not math.isfinite(numeric_value):
            return "invalid_numeric_value"

    if coordinate_columns:
        latitude_text = values[coordinate_columns[0]].strip()
        longitude_text = values[coordinate_columns[1]].strip()
        latitude_missing = latitude_text.casefold() in MISSING_VALUES
        longitude_missing = longitude_text.casefold() in MISSING_VALUES
        if latitude_missing and longitude_missing:
            return None
        if latitude_missing != longitude_missing:
            return "incomplete_coordinate_pair"
        try:
            latitude = float(latitude_text)
            longitude = float(longitude_text)
        except ValueError:
            return "invalid_coordinate"
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            return "invalid_coordinate"
    return None


def _fingerprint(values: list[str]) -> bytes:
    """16-byte digest of a row, so duplicate detection does not keep every row in memory."""
    digest = hashlib.blake2b(digest_size=16)
    for value in values:
        encoded = value.encode("utf-8", "surrogatepass")
        digest.update(len(encoded).to_bytes(4, "little"))
        digest.update(encoded)
    return digest.digest()


class RowValidator:
    """Validates rows one at a time and remembers why rows were excluded."""

    def __init__(self, columns: list[str]) -> None:
        self.columns = columns
        self.identifier_column, self.coordinate_columns = validate_schema(columns)
        self.type_column = find_type_column(columns)
        self.rejections: Counter[str] = Counter()
        self.malformed_row_count = 0
        self._seen: set[bytes] = set()

    def check(self, row: ParsedRow) -> dict[str, str] | None:
        """The row as a column -> value dict when accepted, otherwise None."""
        reason = _row_rejection(
            row, self.columns, self.identifier_column, self.coordinate_columns, self.type_column
        )
        if reason:
            self.rejections[reason] += 1
            if reason == "wrong_column_count":
                self.malformed_row_count += 1
            return None

        fingerprint = _fingerprint(row.values)
        if fingerprint in self._seen:
            self.rejections["duplicate_record"] += 1
            return None
        self._seen.add(fingerprint)
        return dict(zip(self.columns, row.values, strict=True))

    def result(self, accepted: list[dict[str, str]]) -> ValidationResult:
        return ValidationResult(
            accepted=accepted,
            rejection_counts=dict(sorted(self.rejections.items())),
            duplicate_count=self.rejections["duplicate_record"],
            malformed_row_count=self.malformed_row_count,
            coordinate_columns=self.coordinate_columns,
            identifier_column=self.identifier_column,
            type_column=self.type_column,
        )


def clean_dataset(dataset: Dataset) -> ValidationResult:
    validator = RowValidator(dataset.columns)
    accepted = [
        values for row in dataset.rows if (values := validator.check(row)) is not None
    ]
    return validator.result(accepted)
