"""Run from the checkout. No network or PBX is needed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gateway"))
from control import language_prefix

for allowed in ("0", "1", "2", "3"):
    assert language_prefix("+15145550123", allowed) == "1514"
    assert language_prefix("0015145550123", allowed) == "1514"
for hidden in ("32", "33", "64", "unknown", "", None):
    assert language_prefix("+15145550123", hidden) is None
for bad in ("anonymous", "+1514", "15145550123", "+015145550123",
            "+15145550123;foo", "+15145550123\n", "+1514555012312345", "+1514０00"):
    assert language_prefix(bad, "0") is None
print("PASS presentation restrictions, international format and four-digit minimization")
