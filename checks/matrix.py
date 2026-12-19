from pathlib import Path
import re

spec = (Path(__file__).resolve().parents[1] / "docs/SPEC.md").read_text(
    encoding="utf-8"
)
rows = dict(re.findall(r"^\| (T\d\d) \| (.*) \|$", spec, re.M))
assert list(rows) == [f"T{i:02}" for i in range(1, 18)]
for key, condition in rows.items():
    print(key, condition)
