"""End-to-end dataset analysis orchestration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from wireless_analyzer.ingest import DatasetError, open_dataset
from wireless_analyzer.reports import Aggregate, write_report
from wireless_analyzer.validation import ColumnProfiler, RowValidator


def run_pipeline(input_path: Path, output_dir: Path) -> dict[str, Any]:
    """Stream the file once: profile, validate and aggregate each row, then write the report.

    Rows are not kept, so memory depends on the number of unique networks, not on file size.
    """
    if not input_path.is_file():
        raise DatasetError("Input path does not point to a file.")
    with open_dataset(input_path) as stream:
        validator = RowValidator(stream.columns)
        profiler = ColumnProfiler(stream.columns)
        aggregate = Aggregate(
            stream.columns,
            validator.identifier_column,
            validator.coordinate_columns,
            validator.type_column,
        )
        for row in stream.rows:
            profiler.add(row.values)
            accepted = validator.check(row)
            if accepted is not None:
                aggregate.add(accepted)
        profile = profiler.result(stream.metadata_row_present)
    return write_report(profile, validator.result([]), aggregate, output_dir)
