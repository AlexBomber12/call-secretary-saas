import os, socket, sys


def canary():
    try:
        socket.create_connection(("192.0.2.1", 443), timeout=0.1)
    except OSError:
        return
    raise AssertionError("egress")


if __name__ == "__main__":
    assert os.listdir("/sys/class/net") == ["lo"]
    assert not any(
        k.startswith(
            ("OPENAI", "GOOGLE", "AWS", "TELEGRAM", "PGPASSWORD", "DATABASE_URL")
        )
        for k in os.environ
    )
    canary()
    print("PASS NIC-less canary")
