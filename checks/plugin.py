"""Build a portable plugin ZIP locally. No discovery, uploads or credentials."""

from pathlib import Path
import argparse
import json
import re
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "integrations" / "chatgpt"
PLACEHOLDER = "https://secretary.example.invalid"


def build(origin, destination):
    if not re.fullmatch(
        r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", origin
    ):
        raise ValueError("HTTPS origin required")
    with ZipFile(destination, "w") as archive:
        for path in ["plugin.json", "mcp.json", "skills/secretary-task/SKILL.md"]:
            data = (TEMPLATE / path).read_text(encoding="utf-8-sig")
            if path == "mcp.json":
                data = data.replace(PLACEHOLDER, origin)
            archive.writestr(ZipInfo(path), data)
    with ZipFile(destination) as archive:
        assert archive.testzip() is None
        skill = archive.read("skills/secretary-task/SKILL.md").decode()
        for rule in ("materially change", "minimum facts", "new user request",
                     "Do not redial automatically", "task.result", "get_task"):
            assert rule in skill, rule
        assert (
            json.loads(archive.read("plugin.json"))["name"] == "family-call-secretary"
        )
        server = json.loads(archive.read("mcp.json"))["mcpServers"]["secretary"]
        assert server["url"] == origin + "/api/v1/mcp/rpc"
        assert server["type"] == "streamable-http"
        auth = server["extensions"]["com.openai"]["auth"]
        assert auth["authorizationUrl"] == origin + "/api/v1/oauth/authorize"
        assert auth["tokenUrl"] == origin + "/api/v1/oauth/token"
        assert auth["client"] == dict(
            mode="provided",
            clientId="https://chatgpt.com/oauth/client.json",
            tokenEndpointAuthMethod="none",
        )
        assert auth["baseScopes"] == ["secretary"] and auth["type"] == "oauth"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", default=PLACEHOLDER)
    args = parser.parse_args()
    directory = ROOT / ".run" / "chatgpt"
    directory.mkdir(parents=True, exist_ok=True)
    build(args.origin, directory / "family-call-secretary.zip")
    print("PASS local plugin archive with public OAuth client, no publication")
