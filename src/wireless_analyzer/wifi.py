"""Wi-Fi specific helpers: MAC format, security category and frequency band.

All functions are pure, so they are easy to test and never touch identifiers beyond the
value they are given.
"""

from __future__ import annotations

import re

MAC_PATTERN = re.compile(r"^[0-9a-f]{2}([:-])[0-9a-f]{2}(\1[0-9a-f]{2}){4}$", re.IGNORECASE)

SECURITY_CATEGORIES = (
    "Open",
    "WEP",
    "WPA",
    "WPA2",
    "WPA2/WPA3",
    "WPA3",
    "Enterprise",
    "Unknown",
)

WIFI_TYPES = {"WIFI", "WIFI6", "WLAN"}


def is_valid_mac(text: str) -> bool:
    """True for six hex pairs separated consistently by ':' or '-'."""
    return bool(MAC_PATTERN.match(text.strip()))


def record_type(value: str | None) -> str:
    """Normalised WiGLE record type (WIFI, BT, BLE, GSM, LTE, ...); blank becomes UNKNOWN."""
    text = (value or "").strip().upper()
    return text or "UNKNOWN"


def is_wifi(type_value: str | None, has_type_column: bool) -> bool:
    """Exports without a Type column (older WiGLE versions) only contain Wi-Fi."""
    return not has_type_column or record_type(type_value) in WIFI_TYPES


def security_category(capabilities: str) -> str:
    """Map a WiGLE/Android capabilities string such as ``[WPA2-PSK-CCMP][ESS]`` to a category.

    The best protection the network offers decides the category. Networks that accept both
    WPA2 passwords and WPA3 SAE are "WPA2/WPA3", because WPA2 clients can still join.
    """
    caps = capabilities.strip().upper()
    if not caps:
        return "Unknown"
    if "EAP" in caps or "802.1X" in caps:
        return "Enterprise"
    has_sae = "SAE" in caps or "WPA3" in caps
    has_psk = "PSK" in caps
    if has_sae and has_psk:
        return "WPA2/WPA3"
    if has_sae:
        return "WPA3"
    if "OWE" in caps:
        # Opportunistic Wireless Encryption ("Enhanced Open"): no password
        return "Open"
    if "WPA2" in caps or "RSN" in caps:
        return "WPA2"
    if "WPA" in caps:
        return "WPA"
    if "WEP" in caps:
        return "WEP"
    if caps.startswith("["):
        # Only flags such as [ESS] or [WPS], or OWE (encrypted but no password)
        return "Open"
    return "Unknown"


def wifi_band(frequency_mhz: str | None) -> str:
    """Band from the frequency in MHz: 2.4 GHz, 5 GHz or 6 GHz."""
    try:
        frequency = float((frequency_mhz or "").strip())
    except ValueError:
        return "Unknown"
    if 2400 <= frequency <= 2500:
        return "2.4 GHz"
    if 4900 <= frequency < 5925:
        return "5 GHz"
    if 5925 <= frequency <= 7125:
        return "6 GHz"
    return "Unknown"
