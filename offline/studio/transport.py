"""Operator-side OpenAI adapters for an already admitted experiment.
No CLI, credentials, retry loop or installation in the Studio controller.
"""

import asyncio
import json
import time
from contextlib import AsyncExitStack, asynccontextmanager
from http.client import HTTPSConnection

import review
from studio import check, frame_limit


def socket(key):
    return _voice(key, realtime=False)


@asynccontextmanager
async def _voice(key, *, realtime):
    from websockets.asyncio.client import connect

    class Direct(connect):
        def process_redirect(self, exc):
            return exc

    async with Direct(
        "wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1"
        if realtime
        else "wss://api.openai.com/v1/live/sessions",
        additional_headers={"Authorization": "Bearer " + key},
        proxy=None,
        compression=None,
        max_size=1048576,
        open_timeout=10,
        close_timeout=3,
    ) as ws:
        yield ws


def exchange(key, body):
    check(body.get("model") == review.MODEL and body.get("store") is False)
    return _responses(key, body)


def _responses(key, body, *, timeout=60):
    payload = json.dumps(body).encode()
    check(len(payload) < 24 * 1024 * 1024)
    conn = HTTPSConnection("api.openai.com", timeout=timeout)
    try:
        conn.request(
            "POST",
            "/v1/responses",
            payload,
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        check(response.status == 200)
        data = response.read(262145)
        check(len(data) <= 262144)
        return json.loads(data, object_pairs_hook=review.unique)
    finally:
        conn.close()


async def run(
    db,
    revision,
    case,
    language,
    models,
    key,
    frames=None,
    *,
    on_capture=None,
    checkpoint=None,
):
    """The owner must reserve for both sockets and both reviews before entry.
    Never retry after an error. Read the archive and reconcile the reservation.
    """
    mark = checkpoint or (lambda stage: None)
    async with (
        asyncio.timeout(frame_limit(case) * 0.04 + 40),
        AsyncExitStack() as stack,
    ):
        peers = []
        for phase in ("socket_peer", "socket_secretary"):
            mark(phase)
            peers.append(await stack.enter_async_context(socket(key)))
        mark("live")
        recording = await review.capture(
            db, revision, case, language, peers, models, frames, checkpoint=mark
        )
        mark("link_audio")
        if on_capture is not None:
            on_capture(recording)
        mark("socket_close")

    def send(body):
        name = body["text"]["format"]["name"]
        check(name in ("call_review_peer", "call_review_owner"))
        mark("review_peer" if name == "call_review_peer" else "review_owner")
        reply = exchange(key, body)
        mark("validate_peer" if name == "call_review_peer" else "validate_owner")
        return reply

    mark("prepare_review")
    await asyncio.to_thread(review.assess, db, recording, int(time.time()), send)
    return recording
