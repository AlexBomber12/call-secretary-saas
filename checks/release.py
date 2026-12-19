import os, subprocess, sys
from pathlib import Path

for binary in ["api", "voice"]:
    for key in [
        "MODE",
        "TEST_ISSUER",
        "BOT_WEBHOOK",
        "CONTROL_KEY",
        "OPENAI_KEY",
        "PEER",
        "SSL_CERT_FILE",
        "DATABASE_URL",
    ]:
        env = {k: os.environ[k] for k in ["PATH", "SystemRoot"] if k in os.environ}
        env[key] = "synthetic"
        p = subprocess.run(
            [str(Path(sys.argv[1]).resolve() / binary)],
            env=env,
            capture_output=True,
            timeout=4,
        )
        assert p.returncode != 0 and b"release locked" in p.stderr
print("PASS release interlock 16 startup probes")
