# Wireless Dataset Analyzer

[![Tests](https://github.com/Afonso-git/WirelessDatasetAnalyzer/actions/workflows/tests.yml/badge.svg)](https://github.com/Afonso-git/WirelessDatasetAnalyzer/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.14-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A Python command-line pipeline that cleans, validates and analyses [WiGLE](https://wigle.net) wardriving exports, and produces an aggregate JSON report and charts.
It combines data-engineering basics (ingestion, validation, deduplication, profiling) with my interest in wardriving, and it is built to be **privacy-conscious**: it never exports MAC addresses, SSIDs or exact coordinates.

## Example

The repository ships a synthetic export ([`examples/sample_wigle.csv.gz`](examples/sample_wigle.csv.gz), 1,506 rows made by [`examples/generate_sample.py`](examples/generate_sample.py), no real data). Running the analyzer on it:

```text
$ wireless-analyzer --input examples/sample_wigle.csv.gz --output examples/sample-report
Analysis complete: 1500 accepted, 6 rejected, 2 duplicates.
Aggregate report: examples/sample-report/report.json
Charts generated: 4
```

| Signal strength | Authentication modes |
|---|---|
| ![Signal strength](examples/sample-report/signal_strength.png) | ![Authentication modes](examples/sample-report/authentication_modes.png) |
| **Channels** | **Coarse geographic density** |
| ![Channels](examples/sample-report/channels.png) | ![Geographic density](examples/sample-report/geographic_density.png) |

Excerpt of [`report.json`](examples/sample-report/report.json):

```json
{
  "input_rows": 1506,
  "accepted_rows": 1500,
  "rejected_rows": 6,
  "rejection_counts": {
    "duplicate_record": 2,
    "invalid_coordinate": 1,
    "invalid_numeric_value": 1,
    "missing_network_identifier": 1,
    "wrong_column_count": 1
  },
  "valid_coordinate_rows": 1500
}
```

## Features

- Reads CSV and gzip-compressed CSV (`.csv.gz`).
- Detects the delimiter (`,` `;` tab `|`), and handles a UTF-8 BOM and the WiGLE metadata row.
- Validates the schema (a MAC/BSSID column is required; latitude and longitude come as a pair), numeric fields and coordinate ranges.
- Counts and drops exact duplicate rows, keeping the first one.
- Profiles every column (filled and missing values) and summarises numeric fields (count, min, max, mean, median).
- Draws up to four charts: signal strength, authentication modes, channels and a coarse geographic heatmap.

## Install

Requires Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -e .
```

## Usage

```bash
wireless-analyzer --input path/to/export.csv.gz --output output
# or
python -m wireless_analyzer --input path/to/export.csv.gz
```

`--output` defaults to `./output`. The exit code is `0` on success and `2` when the input cannot be read or has no usable schema.

### Output

| File | Contents |
|---|---|
| `report.json` | Row counts, rejection reasons, column completeness, numeric summaries, list of charts |
| `signal_strength.png` | RSSI distribution |
| `authentication_modes.png` | Most common authentication modes |
| `channels.png` | Observations per channel |
| `geographic_density.png` | Density heatmap on a coarse grid (only when coordinates exist) |

Re-running into the same folder removes charts that no longer apply.

## Validation rules

| Rule | Rejection reason |
|---|---|
| Row has a different number of fields than the header | `wrong_column_count` |
| MAC/BSSID is blank | `missing_network_identifier` |
| A known numeric column (Channel, Frequency, RSSI, AltitudeMeters, AccuracyMeters) is not a finite number | `invalid_numeric_value` |
| Only one of latitude/longitude is present | `incomplete_coordinate_pair` |
| Latitude outside ±90 or longitude outside ±180 | `invalid_coordinate` |
| Exact copy of an earlier row | `duplicate_record` |

Rows with both coordinates blank are kept. A CSV that cannot be parsed at all (bad quoting, no header) stops the run instead of being counted as rejected rows.

## Privacy

All processing is local: no uploads, telemetry or external calls. The report holds aggregates only, never row-level records.
The heatmap uses coarse bins (at least 0.025°, about 2.8 km of latitude), which lowers precision but does not guarantee anonymity, so keep raw exports and outputs private and review them before sharing.

## Development

```bash
python -m pip install -e ".[dev]"
ruff check src tests examples      # lint
mypy                               # strict type check
coverage run -m unittest discover -s tests && coverage report
```

GitHub Actions runs lint, `mypy --strict`, and the tests with coverage (minimum 90%) on Python 3.10 and 3.14, and runs the analyzer on the example file.

### Project structure

```text
src/wireless_analyzer/
  ingest.py       CSV/gzip parsing, delimiter and metadata detection
  validation.py   schema checks, row validation, deduplication, profiling
  reports.py      report.json and charts
  pipeline.py     ingest -> validate -> report
  cli.py          command-line interface
examples/         synthetic export, its generator and its report
tests/            unittest suite with synthetic data
```

## Limitations

The whole file is kept in memory, which suits exports of up to a few hundred thousand rows. The analyzer does not geocode, publish or store data in a database.

## License

MIT, see [LICENSE](LICENSE).
