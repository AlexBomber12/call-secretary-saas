"""Check naming and the isolation boundary of the opt-in site build."""
import unittest
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Site(unittest.TestCase):
    def test_brand(self):
        for folder in ("web/src", "deploy/server"):
            for path in (ROOT / folder).rglob("*"):
                if path.is_file() and path.suffix in {".ts", ".svelte", ".yaml", ".html", ".json", ".md"}:
                    self.assertIsNone(re.search(r"(?i)\blocal[ ._-]*call\b", path.read_text(encoding="utf-8")), str(path))

    def test_commercial_identity(self):
        for name in ("web/src/routes/+page.svelte", "web/src/routes/pilot/+page.svelte",
                     "web/src/notices.ts", "src/mail.rs", "src/smtp.rs", "src/personal.rs",
                     "deploy/server/runtime/openapi.yaml", "openapi.json"):
            body = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("hellofor.me", body, name)
            self.assertNotIn("Call Secretary", body, name)

    def test_separate_site(self):
        overlay = (ROOT / "deploy/server/runtime/site.yaml").read_text()
        self.assertIn("https://hellofor.me", overlay)
        for option in ("external:", "ports:", "privileged:", "network_mode:", "internal: false", "sandbox"):
            self.assertNotIn(option, overlay)
        self.assertNotIn("MODE: site", (ROOT / "deploy/server/runtime/compose.yaml").read_text())
        self.assertIn("VITE_SERVER_PREP=1", (ROOT / "deploy/server/Dockerfile").read_text())


if __name__ == "__main__":
    unittest.main()
