# Changelog

## 0.2.0 (2026-12-12)

### Added
- Unique networks per record type and average observations per network (`unique_networks`).
- Wi-Fi security categories from WiGLE capability strings (`wifi_security`, `wifi_security.png`): Open, WEP, WPA, WPA2, WPA2/WPA3, WPA3, Enterprise.
- Record types (`record_types`) and Wi-Fi bands (`wifi_bands`: 2.4, 5 and 6 GHz).
- Self-contained `report.html` with the charts embedded.
- Validation of Wi-Fi BSSIDs as MAC addresses (`invalid_mac_address`).
- `python -m wireless_analyzer` and `--version`.
- Synthetic example export with its report in `examples/`.
- Lint (ruff), strict type checking (mypy) and coverage in CI.

### Changed
- The file is streamed once instead of loaded into memory: on a 1,000,007-row export, peak memory fell from about 1.4 GB to about 290 MB.
- Duplicate detection keeps a 16-byte digest per row instead of the whole row.
- RSSI and channel charts only use Wi-Fi rows; channels are grouped and coloured by band.
- `wifi_security.png` replaces `authentication_modes.png`, which listed raw capability strings and mixed Bluetooth and cell records.

## 0.1.0 (2026-10-26)

- First version: CSV and gzip ingestion, validation, deduplication, aggregate JSON report and four charts.
