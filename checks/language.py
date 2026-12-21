"""Run from the checkout. No network or PBX is needed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gateway"))
from control import language_prefix, presented_number

for allowed in ("0", "1", "2", "3"):
    assert language_prefix("+15145550123", allowed) == "1514"
    assert presented_number("0015145550123",allowed)=="+15145550123"
    assert language_prefix("0015145550123", allowed) == "1514"
for raw, canonical in (("3331234567", "+393331234567"), ("0321123456", "+390321123456")):
    assert presented_number(raw, "0", "+390600001") == canonical
    for did in (None, "+15145550123"):
        assert presented_number(raw, "0", did) is None
    assert presented_number(raw, "32", "+390600001") is None
for hidden in ("32", "33", "64", "unknown", "", None):
    assert presented_number("+15145550123",hidden) is None
    assert language_prefix("+15145550123", hidden) is None
for bad in ("anonymous", "+1514", "15145550123", "+015145550123",
            "+15145550123;foo", "+15145550123\n", "+1514555012312345", "+1514０00"):
    assert presented_number(bad,"0") is None
    assert language_prefix(bad, "0") is None
print("PASS presentation restrictions, international format and four-digit minimization")
