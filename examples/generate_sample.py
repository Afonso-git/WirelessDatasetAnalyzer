"""Generate a synthetic WiGLE-style export for demos and CI.

Every value is random: MAC addresses use the locally administered bit, SSIDs are made up
and the route is a random walk. Nothing here comes from a real capture.

    python examples/generate_sample.py            # writes examples/sample_wigle.csv.gz
"""

from __future__ import annotations

import csv
import gzip
import io
import random
from pathlib import Path

HEADER = [
    "MAC", "SSID", "AuthMode", "FirstSeen", "Channel", "Frequency", "RSSI",
    "CurrentLatitude", "CurrentLongitude", "AltitudeMeters", "AccuracyMeters",
    "RCOIs", "MfgrId", "Type",
]

# (WiGLE capabilities string, weight)
WIFI_SECURITY = [
    ("[WPA2-PSK-CCMP][RSN-PSK-CCMP][ESS]", 46),
    ("[WPA2-PSK-CCMP][RSN-PSK-CCMP][ESS][WPS]", 14),
    ("[RSN-PSK-CCMP][RSN-SAE-CCMP][ESS][MFPC]", 9),
    ("[RSN-SAE-CCMP][ESS][MFPR]", 5),
    ("[WPA2-EAP-CCMP][RSN-EAP-CCMP][ESS]", 6),
    ("[WPA-PSK-TKIP][WPA2-PSK-CCMP][ESS]", 6),
    ("[WEP][ESS]", 2),
    ("[ESS]", 12),
]
SSID_WORDS = ["Home", "Office", "Cafe", "Guest", "Studio", "Lab", "Shop", "Library", "Flat"]
START = (38.7223, -9.1393)  # synthetic route start
SEED = 42


def fake_mac(rng: random.Random) -> str:
    first = (rng.randrange(256) | 0x02) & 0xFE  # locally administered, unicast
    rest = [rng.randrange(256) for _ in range(5)]
    return ":".join(f"{b:02x}" for b in [first, *rest])


def wifi_channel(rng: random.Random) -> tuple[int, int]:
    band = rng.choices(["2.4", "5", "6"], weights=[58, 38, 4])[0]
    if band == "2.4":
        channel = rng.choice([1, 6, 11, 1, 6, 11, 3, 9, 13])
        return channel, 2407 + 5 * channel
    if band == "5":
        channel = rng.choice([36, 40, 44, 48, 52, 100, 108, 116, 149, 157])
        return channel, 5000 + 5 * channel
    channel = rng.choice([5, 21, 37, 53, 69])
    return channel, 5950 + 5 * channel


def generate(rows_target: int = 1500) -> list[list[str]]:
    rng = random.Random(SEED)
    lat, lon = START
    route: list[tuple[float, float]] = []
    for _ in range(rows_target):
        lat += rng.uniform(-0.0009, 0.0011)
        lon += rng.uniform(-0.0008, 0.0013)
        route.append((lat, lon))

    networks: list[dict[str, str]] = []
    for i in range(420):
        kind = rng.choices(["WIFI", "BLE", "BT", "LTE", "GSM"], weights=[86, 8, 3, 2, 1])[0]
        if kind == "WIFI":
            channel, freq = wifi_channel(rng)
            hidden = rng.random() < 0.06
            ssid = "" if hidden else f"Synthetic-{rng.choice(SSID_WORDS)}-{i:03d}"
            security = rng.choices(*zip(*WIFI_SECURITY, strict=True))[0]
            networks.append({"MAC": fake_mac(rng), "SSID": ssid, "AuthMode": security,
                             "Channel": str(channel), "Frequency": str(freq), "Type": "WIFI"})
        elif kind in {"BLE", "BT"}:
            networks.append({"MAC": fake_mac(rng), "SSID": f"Synthetic-Device-{i:03d}",
                             "AuthMode": "Misc [LE]" if kind == "BLE" else "Uncategorized;10",
                             "Channel": "0", "Frequency": "", "Type": kind})
        else:
            networks.append({"MAC": f"999_99_{rng.randrange(10_000, 99_999)}", "SSID": "Synthetic",
                             "AuthMode": f"{kind};999", "Channel": str(rng.choice([1300, 6300])),
                             "Frequency": "", "Type": kind})

    rows: list[list[str]] = []
    for step, (lat, lon) in enumerate(route):
        net = rng.choice(networks)
        rssi = max(-95, min(-30, round(rng.gauss(-71, 11))))
        minute, second = divmod(step * 2, 60)
        hour, minute = divmod(minute, 60)
        seen = f"2026-01-15 {10 + hour:02d}:{minute:02d}:{second:02d}"
        rows.append([
            net["MAC"], net["SSID"], net["AuthMode"], seen,
            net["Channel"], net["Frequency"], str(rssi), f"{lat:.6f}", f"{lon:.6f}",
            str(rng.randint(20, 110)), f"{rng.uniform(3, 25):.1f}", "", "", net["Type"],
        ])

    # A few broken rows, so the validation summary has something to show
    rows.append(list(rows[10]))  # exact duplicate
    rows.append(list(rows[20]))  # exact duplicate
    rows.append(["", *rows[30][1:]])  # missing MAC
    rows.append([*rows[40][:7], "123.0", "-9.1", *rows[40][9:]])  # latitude out of range
    rows.append([*rows[50][:6], "strong", *rows[50][7:]])  # RSSI not numeric
    rows.append(rows[60][:5])  # wrong column count
    wifi_row = next(row for row in rows if row[-1] == "WIFI")
    rows.append(["not-a-mac", *wifi_row[1:]])  # Wi-Fi row with a malformed BSSID
    return rows


def write(path: Path, rows: list[list[str]]) -> None:
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(["WigleWifi-1.6", "appRelease=synthetic", "model=generator", "release=1"])
    writer.writerow(HEADER)
    writer.writerows(rows)
    # mtime=0 keeps the file byte-for-byte reproducible
    with path.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        gz.write(text.getvalue().encode("utf-8"))


if __name__ == "__main__":
    target = Path(__file__).with_name("sample_wigle.csv.gz")
    write(target, generate())
    print(f"Wrote {target}")
