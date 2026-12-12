"""CSV and gzip ingestion for WiGLE-style exports."""

from __future__ import annotations

import csv
import gzip
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO


class DatasetError(ValueError):
    """Raised when an input cannot be interpreted as a supported dataset."""


@dataclass(frozen=True)
class ParsedRow:
    """A row and its CSV record number, without exposing its contents in logs."""

    record_number: int
    values: list[str]


@dataclass(frozen=True)
class Dataset:
    """Parsed header and rows from a CSV input."""

    columns: list[str]
    rows: list[ParsedRow]
    metadata_row_present: bool


def _open_text(path: Path) -> TextIO:
    if path.suffix.casefold() == ".gz":
        return gzip.open(path, "rt", encoding="utf-8-sig", newline="")
    return path.open("rt", encoding="utf-8-sig", newline="")


def _is_wigle_metadata(row: list[str] | None) -> bool:
    return bool(row and row[0].strip().casefold().startswith("wiglewifi-"))


@dataclass(frozen=True)
class DatasetStream:
    """Header of a CSV input and a one-pass iterator over its rows."""

    columns: list[str]
    rows: Iterator[ParsedRow]
    metadata_row_present: bool


def _read_error(exc: BaseException) -> DatasetError:
    return DatasetError(f"Unable to read CSV input ({type(exc).__name__}).")


def _rows(reader: Iterator[list[str]]) -> Iterator[ParsedRow]:
    try:
        for index, row in enumerate(reader, start=1):
            yield ParsedRow(record_number=index, values=row)
    except (OSError, UnicodeError, csv.Error) as exc:
        raise _read_error(exc) from exc


@contextmanager
def open_dataset(path: Path) -> Iterator[DatasetStream]:
    """Open a CSV or gzip CSV and stream its rows, so large files are not held in memory.

    Handles the optional WiGLE metadata row. Rows are only valid inside the ``with`` block.
    """
    try:
        stream = _open_text(path)
    except OSError as exc:
        raise _read_error(exc) from exc
    with stream:
        try:
            sample = stream.read(8192)
            stream.seek(0)
            sample_lines = sample.splitlines()
            if sample_lines and sample_lines[0].lstrip().casefold().startswith("wiglewifi-"):
                sample_lines = sample_lines[1:]
            sample = sample_lines[0] if sample_lines else sample
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error as exc:
                raise DatasetError("Unable to detect a supported CSV delimiter.") from exc
            reader = csv.reader(stream, dialect=dialect, strict=True)
            first_row = next(reader, None)
            if not first_row:
                raise DatasetError("Input is empty or has no CSV header.")

            metadata_present = _is_wigle_metadata(first_row)
            columns = next(reader, None) if metadata_present else first_row
        except (OSError, UnicodeError, csv.Error) as exc:
            raise _read_error(exc) from exc
        if not columns or not any(column.strip() for column in columns):
            raise DatasetError("Input is missing a usable CSV header.")

        cleaned_columns = [column.strip() for column in columns]
        normalized = [column.casefold() for column in cleaned_columns]
        if any(not column for column in cleaned_columns):
            raise DatasetError("CSV header contains an empty column name.")
        if len(set(normalized)) != len(normalized):
            raise DatasetError("CSV header contains duplicate column names.")

        yield DatasetStream(
            columns=cleaned_columns,
            rows=_rows(reader),
            metadata_row_present=metadata_present,
        )


def parse_csv(path: Path) -> Dataset:
    """Read a whole CSV or gzip CSV into memory (handy for small files and tests)."""
    with open_dataset(path) as stream:
        rows = list(stream.rows)
    return Dataset(
        columns=stream.columns,
        rows=rows,
        metadata_row_present=stream.metadata_row_present,
    )
