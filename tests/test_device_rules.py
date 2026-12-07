import pandas as pd

from frauddw.device_rules import conform, conform_frame


def test_samsung_android_chrome():
    c = conform("mobile", "SAMSUNG SM-G960U Build/R16NW", "Android 8.0.0", "chrome 65.0 for android")
    assert (c.manufacturer, c.device_model, c.os_family, c.os_version, c.browser_family) == \
        ("Samsung", "SM-G960U", "Android", "8", "Chrome")
    assert c.conform_confidence == 1.0


def test_iphone_and_mac():
    assert conform("mobile", "iOS Device", "iOS 11.2.1", "mobile safari 11.0").manufacturer == "Apple"
    mac = conform("desktop", "MacOS", "Mac OS X 10_13_2", "safari generic")
    assert (mac.manufacturer, mac.device_model, mac.os_family, mac.os_version) == ("Apple", "Desktop", "macOS", "10")


def test_windows_desktop():
    c = conform("desktop", "Windows", "Windows 10", "edge 16.0")
    assert (c.manufacturer, c.device_model, c.os_family, c.browser_family) == ("PC", "Desktop", "Windows", "Edge")


def test_unrecognised_and_missing():
    c = conform("mobile", "XYZ-123 Build/ABC", None, "weird browser")
    assert c.manufacturer == "Other" and c.os_family == "Unknown" and c.browser_family == "Other"
    assert c.conform_confidence == 0.0
    empty = conform(None, None, None, None)
    assert empty.manufacturer == "Unknown" and empty.conform_confidence == 0.0


def test_conform_frame_keeps_rows():
    raw = pd.DataFrame({"natural_key": ["a", "b"], "device_type": ["mobile", None],
                        "device_info_raw": ["moto e5 play Build/OPGS28.54-53-8", None],
                        "os_raw": ["Android 7.0", None], "browser_raw": [None, None]})
    out = conform_frame(raw)
    assert len(out) == 2 and out.loc[0, "manufacturer"] == "Motorola"
