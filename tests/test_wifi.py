from __future__ import annotations

import unittest

from wireless_analyzer import reports
from wireless_analyzer.ingest import Dataset, ParsedRow
from wireless_analyzer.validation import clean_dataset
from wireless_analyzer.wifi import (
    is_valid_mac,
    is_wifi,
    record_type,
    security_category,
    wifi_band,
)


class MacTests(unittest.TestCase):
    def test_accepts_colon_and_dash_formats_in_any_case(self) -> None:
        self.assertTrue(is_valid_mac("00:11:22:aa:BB:cc"))
        self.assertTrue(is_valid_mac("00-11-22-AA-BB-CC"))
        self.assertTrue(is_valid_mac(" 02:00:00:00:00:01 "))

    def test_rejects_other_shapes(self) -> None:
        for text in ["", "00:11:22:33:44", "00:11:22:33:44:55:66", "00:11-22:33:44:55",
                     "001122334455", "zz:11:22:33:44:55", "268_01_12345"]:
            with self.subTest(text=text):
                self.assertFalse(is_valid_mac(text))


class SecurityTests(unittest.TestCase):
    def test_categories_from_wigle_capabilities(self) -> None:
        cases = {
            "[ESS]": "Open",
            "[ESS][WPS]": "Open",
            "[RSN-OWE-CCMP][ESS]": "Open",
            "[WEP][ESS]": "WEP",
            "[WPA-PSK-TKIP][ESS]": "WPA",
            "[WPA-PSK-TKIP][WPA2-PSK-CCMP][ESS]": "WPA2",
            "[WPA2-PSK-CCMP][RSN-PSK-CCMP][ESS][WPS]": "WPA2",
            "[RSN-PSK-CCMP][RSN-SAE-CCMP][ESS][MFPC]": "WPA2/WPA3",
            "[RSN-SAE-CCMP][ESS][MFPR]": "WPA3",
            "[WPA2-EAP-CCMP][RSN-EAP-CCMP][ESS]": "Enterprise",
            "": "Unknown",
            "Misc [LE]": "Unknown",
        }
        for capabilities, expected in cases.items():
            with self.subTest(capabilities=capabilities):
                self.assertEqual(security_category(capabilities), expected)


class BandAndTypeTests(unittest.TestCase):
    def test_bands_from_frequency(self) -> None:
        self.assertEqual(wifi_band("2437"), "2.4 GHz")
        self.assertEqual(wifi_band("5180"), "5 GHz")
        self.assertEqual(wifi_band("6135"), "6 GHz")
        self.assertEqual(wifi_band(""), "Unknown")
        self.assertEqual(wifi_band("abc"), "Unknown")
        self.assertEqual(wifi_band(None), "Unknown")

    def test_record_type_normalisation(self) -> None:
        self.assertEqual(record_type(" wifi "), "WIFI")
        self.assertEqual(record_type(""), "UNKNOWN")
        self.assertTrue(is_wifi("WIFI", True))
        self.assertFalse(is_wifi("BLE", True))
        self.assertTrue(is_wifi(None, False))


COLUMNS = ["MAC", "AuthMode", "Frequency", "RSSI", "Type"]


def dataset(rows: list[list[str]]) -> Dataset:
    return Dataset(
        columns=COLUMNS,
        rows=[ParsedRow(i, row) for i, row in enumerate(rows, start=1)],
        metadata_row_present=False,
    )


class NetworkSummaryTests(unittest.TestCase):
    def test_invalid_wifi_mac_is_rejected_but_cell_ids_are_kept(self) -> None:
        result = clean_dataset(dataset([
            ["not-a-mac", "[ESS]", "2412", "-60", "WIFI"],
            ["268_01_12345", "LTE;268", "", "-90", "LTE"],
        ]))
        self.assertEqual(result.rejection_counts, {"invalid_mac_address": 1})
        self.assertEqual(len(result.accepted), 1)

    def test_counts_unique_networks_security_and_bands(self) -> None:
        rows = [
            ["02:00:00:00:00:01", "[WPA2-PSK-CCMP][ESS]", "2412", "-60", "WIFI"],
            ["02-00-00-00-00-01", "[WPA2-PSK-CCMP][ESS]", "2412", "-62", "WIFI"],  # same network
            ["02:00:00:00:00:02", "[ESS]", "5180", "-70", "WIFI"],
            ["02:00:00:00:00:03", "[RSN-SAE-CCMP][ESS]", "6135", "-75", "WIFI"],
            ["0a:00:00:00:00:04", "Misc [LE]", "", "-80", "BLE"],
            ["268_01_12345", "LTE;268", "", "-95", "LTE"],
        ]
        data = dataset(rows)
        summary = reports.network_summary(data, clean_dataset(data))

        self.assertEqual(summary["record_types"], {"BLE": 1, "LTE": 1, "WIFI": 4})
        self.assertEqual(
            summary["unique_networks"],
            {"total": 5, "by_type": {"BLE": 1, "LTE": 1, "WIFI": 3},
             "mean_observations_per_network": 1.2},
        )
        self.assertEqual(summary["wifi_security"], {"Open": 1, "WPA2": 1, "WPA3": 1})
        self.assertEqual(summary["wifi_bands"], {"2.4 GHz": 1, "5 GHz": 1, "6 GHz": 1})

    def test_exports_without_type_column_are_treated_as_wifi(self) -> None:
        data = Dataset(
            columns=["MAC", "AuthMode"],
            rows=[ParsedRow(1, ["02:00:00:00:00:01", "[WEP][ESS]"])],
            metadata_row_present=False,
        )
        summary = reports.network_summary(data, clean_dataset(data))
        self.assertEqual(summary["record_types"], {"WIFI": 1})
        self.assertEqual(summary["wifi_security"], {"WEP": 1})
        self.assertEqual(summary["wifi_bands"], {"Unknown": 1})


if __name__ == "__main__":
    unittest.main()
