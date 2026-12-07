"""Rule-based conforming of raw device, OS and browser strings into dim_device attributes.

IEEE-CIS stores devices as free text (DeviceInfo, id_30, id_31) with thousands of spellings,
e.g. "SM-G930V Build/NRD90M", "SAMSUNG SM-G960U Build/R16NW", "mobile safari 11.0".
These regex rules map them to a small set of manufacturers, OS families and browser families.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import pandas as pd

UNKNOWN = "Unknown"

# (pattern on DeviceInfo, manufacturer) — first match wins
MANUFACTURER_RULES: list[tuple[str, str]] = [
    (r"^(iOS Device|iPhone|iPad)", "Apple"),
    (r"^MacOS", "Apple"),
    (r"(SAMSUNG|^SM-|^GT-|^SCH-|^SGH-)", "Samsung"),
    (r"(^moto|^Moto|^XT\d)", "Motorola"),
    (r"(^LG|^LM-|^VS\d{3})", "LG"),
    (r"(^Pixel|^Nexus)", "Google"),
    (r"(HUAWEI|^ALE-|^CAM-|^VNS-|^PRA-|^ANE-)", "Huawei"),
    (r"(^Redmi|^MI |^Mi )", "Xiaomi"),
    (r"^HTC", "HTC"),
    (r"(^ZTE|^Z\d{3})", "ZTE"),
    (r"^KF", "Amazon"),
    (r"(^Windows|^Trident|^rv:)", "PC"),
    (r"^Linux", "PC"),
]

OS_RULES: list[tuple[str, str]] = [
    (r"^Windows", "Windows"),
    (r"^iOS", "iOS"),
    (r"^Android", "Android"),
    (r"^Mac OS X", "macOS"),
    (r"^Linux", "Linux"),
    (r"^(func|other)", "Other"),
]

BROWSER_RULES: list[tuple[str, str]] = [
    (r"samsung", "Samsung Internet"),
    (r"(mobile safari|^safari)", "Safari"),
    (r"(^chrome|chromium|google)", "Chrome"),
    (r"firefox", "Firefox"),
    (r"edge", "Edge"),
    (r"^ie ", "Internet Explorer"),
    (r"opera", "Opera"),
    (r"android", "Android WebView"),
]


@dataclass
class Conformed:
    manufacturer: str
    device_model: str
    os_family: str
    os_version: str | None
    browser_family: str
    browser_version: str | None
    conform_method: str
    conform_confidence: float


def _first_match(rules, text: str | None, flags=0) -> str | None:
    if not text:
        return None
    for pattern, label in rules:
        if re.search(pattern, text, flags):
            return label
    return None


def _major_version(text: str | None) -> str | None:
    if not text:
        return None
    m = re.search(r"(\d+)(?:[._]\d+)?", text)
    return m.group(1) if m else None


def device_model(info: str | None) -> str:
    if not info:
        return UNKNOWN
    model = re.split(r"\s+Build/", info)[0]
    model = re.sub(r"^SAMSUNG\s+", "", model).strip()
    return model or UNKNOWN


def conform(device_type: str | None, device_info: str | None, os_raw: str | None,
            browser_raw: str | None) -> Conformed:
    manufacturer = _first_match(MANUFACTURER_RULES, device_info)
    os_family = _first_match(OS_RULES, os_raw)
    # fall back on OS to infer manufacturer (e.g. iOS without DeviceInfo)
    if manufacturer is None and os_family in ("iOS", "macOS"):
        manufacturer = "Apple"
    browser_family = _first_match(BROWSER_RULES, browser_raw, re.IGNORECASE)
    hits = sum(x is not None for x in (manufacturer, os_family, browser_family))
    present = sum(x is not None for x in (device_info, os_raw, browser_raw))
    return Conformed(
        manufacturer=manufacturer or (UNKNOWN if not device_info else "Other"),
        device_model=("Desktop" if manufacturer == "PC" or (device_type or "").lower() == "desktop"
                      else device_model(device_info)),
        os_family=os_family or (UNKNOWN if not os_raw else "Other"),
        os_version=_major_version(os_raw),
        browser_family=browser_family or (UNKNOWN if not browser_raw else "Other"),
        browser_version=_major_version(browser_raw),
        conform_method="rule",
        conform_confidence=round(hits / present, 3) if present else 0.0,
    )


def conform_frame(raw: pd.DataFrame) -> pd.DataFrame:
    """raw has columns natural_key, device_type, device_info_raw, os_raw, browser_raw."""
    def none(v):
        return None if pd.isna(v) else str(v)

    rows = [asdict(conform(none(r.device_type), none(r.device_info_raw), none(r.os_raw), none(r.browser_raw)))
            for r in raw.itertuples(index=False)]
    return pd.concat([raw.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
