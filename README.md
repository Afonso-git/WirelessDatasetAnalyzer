# Wireless Dataset Analyzer

[![Tests](https://github.com/Afonso-git/WirelessDatasetAnalyzer/actions/workflows/tests.yml/badge.svg)](https://github.com/Afonso-git/WirelessDatasetAnalyzer/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.14-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A Python command-line pipeline that cleans, validates and analyses [WiGLE](https://wigle.net) wardriving exports, and produces an aggregate JSON report and charts.
It combines data-engineering basics (ingestion, validation, deduplication, profiling) with my interest in wardriving, and it is built to be **privacy-conscious**: it never exports MAC addresses, SSIDs or exact coordinates.

## Example

The repository ships a synthetic export ([`examples/sample_wigle.csv.gz`](examples/sample_wigle.csv.gz), 1,507 rows made by [`examples/generate_sample.py`](examples/generate_sample.py), no real data). Running the analyzer on it:

```text
$ wireless-analyzer --input examples/sample_wigle.csv.gz --output examples/sample-report
Analysis complete: 1500 accepted, 7 rejected, 2 duplicates.
Aggregate report: examples/sample-report/report.json
HTML report: examples/sample-report/report.html
Charts generated: 4
```

| Wi-Fi security (unique networks) | Wi-Fi channels by band |
|---|---|
| ![Wi-Fi security](examples/sample-report/wifi_security.png) | ![Channels](examples/sample-report/channels.png) |
| **Wi-Fi signal strength** | **Coarse geographic density** |
| ![Signal strength](examples/sample-report/signal_strength.png) | ![Geographic density](examples/sample-report/geographic_density.png) |

The same results as a single HTML page ([`report.html`](examples/sample-report/report.html), charts embedded, no external requests):

![HTML report](docs/html-report.png)

Excerpt of [`report.json`](examples/sample-report/report.json):

```json
{
  "input_rows": 1507,
  "accepted_rows": 1500,
  "rejected_rows": 7,
  "unique_networks": {
    "by_type": {
      "BLE": 35,
      "BT": 12,
      "GSM": 3,
      "LTE": 13,
      "WIFI": 344
    },
    "mean_observations_per_network": 3.69,
    "total": 407
  },
  "wifi_security": {
    "Enterprise": 30,
    "Open": 40,
    "WEP": 8,
    "WPA2": 216,
    "WPA2/WPA3": 28,
    "WPA3": 22
  },
  "wifi_bands": {
    "2.4 GHz": 188,
    "5 GHz": 140,
    "6 GHz": 16
  }
}
```

## Features

- Reads CSV and gzip-compressed CSV (`.csv.gz`).
- Detects the delimiter (`,` `;` tab `|`), and handles a UTF-8 BOM and the WiGLE metadata row.
- Validates the schema (a MAC/BSSID column is required; latitude and longitude come as a pair), numeric fields and coordinate ranges.
- Checks that Wi-Fi BSSIDs are real MAC addresses (cell-tower and Bluetooth identifiers follow other formats and are left alone).
- Counts and drops exact duplicate rows, keeping the first one.
- Counts **unique networks** per record type (Wi-Fi, BLE, Bluetooth, LTE, GSM) and the average number of observations per network.
- Groups Wi-Fi networks by **security** (Open, WEP, WPA, WPA2, WPA2/WPA3, WPA3, Enterprise) from WiGLE capability strings such as `[WPA2-PSK-CCMP][ESS]`, and by **band** (2.4, 5 and 6 GHz) from the frequency.
- Profiles every column (filled and missing values) and summarises numeric fields (count, min, max, mean, median).
- Streams the file in one pass, so memory depends on the number of networks rather than the file size (1,000,007 rows: about 290 MB peak, down from 1.4 GB in 0.1).
- Writes `report.json`, a self-contained `report.html`, and up to four charts: Wi-Fi security, Wi-Fi channels by band, Wi-Fi signal strength and a coarse geographic heatmap.

## Install

Requires Python 3.10 or newer. Either install the wheel from the [latest release](https://github.com/Afonso-git/WirelessDatasetAnalyzer/releases/latest) (`python -m pip install wireless_dataset_analyzer-*.whl`) or work from a clone:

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
| `report.html` | The same report as one web page, charts embedded |
| `report.json` | Row counts, rejection reasons, column completeness, numeric summaries, record types, unique networks, Wi-Fi security and bands, list of charts |
| `wifi_security.png` | Unique Wi-Fi networks per security category |
| `channels.png` | Wi-Fi observations per channel, coloured by band |
| `signal_strength.png` | Wi-Fi RSSI distribution |
| `geographic_density.png` | Density heatmap on a coarse grid (only when coordinates exist) |

Re-running into the same folder removes charts that no longer apply.

## Validation rules

| Rule | Rejection reason |
|---|---|
| Row has a different number of fields than the header | `wrong_column_count` |
| MAC/BSSID is blank | `missing_network_identifier` |
| A Wi-Fi row's BSSID is not six hex pairs (`aa:bb:cc:dd:ee:ff` or with `-`) | `invalid_mac_address` |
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

Releases: bump the version in `pyproject.toml` and `__init__.py`, update [CHANGELOG.md](CHANGELOG.md), then run **Actions > Release > Run workflow** (or push a `v*` tag). It tests, builds the sdist and wheel and attaches them to a GitHub release.

GitHub Actions runs lint, `mypy --strict`, and the tests with coverage (minimum 90%) on Python 3.10 and 3.14, and runs the analyzer on the example file.

### Project structure

```text
src/wireless_analyzer/
  ingest.py       CSV/gzip parsing, delimiter and metadata detection
  validation.py   schema checks, row validation, deduplication, profiling
  wifi.py         MAC format, security categories, frequency bands
  reports.py      streaming aggregation, report.json and charts
  html_report.py  self-contained report.html
  pipeline.py     ingest -> validate -> report
  cli.py          command-line interface
examples/         synthetic export, its generator and its report
tests/            unittest suite with synthetic data
```

## Limitations

Rows are streamed, but one 16-byte digest per accepted row is kept for duplicate detection and numeric columns are kept as floats for the medians, so very large exports (tens of millions of rows) still need a few GB. The analyzer does not geocode, publish or store data in a database.
Unique networks are counted by BSSID; when one network appears with different settings, its last observation decides its security and band. Exports without a `Type` column are treated as Wi-Fi only, as in older WiGLE versions.

## License

MIT, see [LICENSE](LICENSE).
