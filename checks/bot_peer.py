"""No Internet. Only private synthetic updates and classified captures."""

import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "/offline")
from bot_transport import serve

root = Path("/fixture")


async def post(method, key, data):
    assert key == "123456:" + ("x" * 35)
    if method == "getMe":
        return {
            "ok": True,
            "result": {"is_bot": True, "id": 123456, "username": "DemoSaaSBot"},
        }
    if method == "getUpdates":
        return (
            {
                "ok": True,
                "result": [
                    o
                    for o in json.loads((root / "input").read_text())
                    if o["update_id"] >= data["offset"]
                ],
            }
            if (root / "input").exists()
            else {"ok": True, "result": []}
        )
    text = data["text"]
    chat = data["chat_id"]
    match = re.fullmatch(r"hellofor.me · ([0-9]{6})", text)
    if match:
        (root / str(chat)).write_text(match[1])
        kind = "code"
    elif text == "hellofor.me · Telegram ✓":
        kind = "test"
    elif re.fullmatch(r"Новое сообщение · [0-9a-f-]{10} https://hellofor.me", text):
        kind = "generic"
    elif courier := re.fullmatch(
        r"Курьер оставит посылку в пункте выдачи в пятнадцать часов\. · ([0-9a-f]{8}-[0-9a-f]) https://hellofor\.me",
        text,
    ):
        kind = "courier " + courier[1]
    elif text.startswith("Мастер сообщил, что велосипед") and text.endswith(
        " https://hellofor.me"
    ):
        kind = "full"
    else:
        kind = "unexpected"
    with (root / "received").open("a") as f:
        print(chat, kind, file=f)
    if kind == "generic" and not (root / "limited").exists():
        (root / "limited").touch()
        return {"ok": False, "error_code": 429, "parameters": {"retry_after": 2}}
    if kind == "full":
        raise ConnectionError("accepted, acknowledgement lost")
    return {
        "ok": True,
        "result": {"message_id": 12, "chat": {"type": "private", "id": chat}},
    }


asyncio.run(serve(post))
