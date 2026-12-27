"""One Telegram Bot API origin. No webhook, content logs, redirects or retries."""

import asyncio
import logging
import os
import re


def validate(method, data):
    if not isinstance(data, dict):
        raise TypeError()
    if method == "sendMessage" and (
        set(data) == {"chat_id", "text", "link_preview_options"}
        and type(data["chat_id"]) is int
        and data["chat_id"] > 0
        and isinstance(data["text"], str)
        and 0 < len(data["text"]) <= 4096
        and data["link_preview_options"] == {"is_disabled": True}
    ):
        return
    if method == "getMe" and not data:
        return
    if (
        method == "getUpdates"
        and type(data.get("offset")) is int
        and data["offset"] >= 0
        and data
        == {
            "offset": data["offset"],
            "timeout": 5,
            "limit": 20,
            "allowed_updates": ["message"],
        }
    ):
        return
    raise ValueError("invalid operation")


async def transport(method, key, data):
    import aiohttp

    async with (
        aiohttp.ClientSession(
            trust_env=False, timeout=aiohttp.ClientTimeout(total=9)
        ) as session,
        session.post(
            "https://api.telegram.org/bot" + key + "/" + method,
            json=data,
            allow_redirects=False,
        ) as response,
    ):
        if response.status not in (200, 400, 401, 403, 404, 409, 429):
            raise ValueError()
        result = await response.json()
        if (response.status == 200 and result["ok"] is True) or (
            result["ok"] is False and result["error_code"] == response.status
        ):
            return result
        raise ValueError()


async def serve(post):
    from aiohttp import ClientError, web

    async def accept(request):
        try:
            key = request.headers["X-Bot"]
            if not re.fullmatch(r"[1-9][0-9]{4,15}:[A-Za-z0-9_-]{20,128}", key):
                raise ValueError()
            data = await request.json()
            method = request.match_info["method"]
            validate(method, data)
            result = await post(method, key, data)
            if result["ok"] is True:
                if method == "getMe":
                    info = result["result"]
                    if (
                        info["is_bot"] is not True
                        or str(info["id"]) != key.split(":")[0]
                        or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", info["username"])
                    ):
                        raise ValueError()
                    result = {"ok": True, "result": {"username": info["username"]}}
                elif method == "sendMessage":
                    msg = result["result"]
                    if (
                        msg["chat"]["id"] != data["chat_id"]
                        or msg["chat"]["type"] != "private"
                        or type(msg["message_id"]) is not int
                        or msg["message_id"] <= 0
                    ):
                        raise ValueError()
                    result = {"ok": True, "result": {"message_id": msg["message_id"]}}
            return web.json_response(result)
        except (ValueError, TypeError, KeyError, OSError, ClientError):
            raise web.HTTPBadGateway() from None

    app = web.Application(client_max_size=32768)
    app.router.add_post("/{method}", accept)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    path = "/bot/bot.sock"
    await web.UnixSite(runner, path).start()
    os.chmod(path, 0o666)
    await asyncio.Event().wait()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    asyncio.run(serve(transport))
