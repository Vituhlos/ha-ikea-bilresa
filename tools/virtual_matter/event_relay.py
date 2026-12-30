"""Isolated test relay. Replay one genuine frame at the server WebSocket boundary."""

import asyncio
import json
from pathlib import Path

from aiohttp import ClientSession, WSMsgType, web

UPSTREAM = "ws://matter:5580/ws"
CACHE = Path("/tmp/bilresa-stage4-replay-frame.json")
CLIENTS = web.AppKey("replay_clients", set)


async def connect(request):
    """Only HA in this container can reach the loopback server."""
    client = web.WebSocketResponse()
    async with ClientSession() as session, session.ws_connect(UPSTREAM) as upstream:
        await client.prepare(request)

        async def forward(source, destination, capture=False):
            async for message in source:
                if message.type != WSMsgType.TEXT:
                    continue
                await destination.send_str(message.data)
                frame = json.loads(message.data)
                if not capture and frame.get("command") == "start_listening":
                    request.app[CLIENTS].add(client)
                if capture:
                    data = frame.get("data")
                    if (
                        frame.get("event") == "node_event"
                        and isinstance(data, dict)
                        and data.get("cluster_id") == 59
                        and data.get("event_id") == 6
                        and data.get("endpoint_id") == 1
                        and (data.get("data") or {}).get("totalNumberOfPressesCounted")
                        == 2
                    ):
                        CACHE.write_text(message.data, encoding="utf-8")

        tasks = [
            asyncio.create_task(forward(client, upstream)),
            asyncio.create_task(forward(upstream, client, capture=True)),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            request.app[CLIENTS].discard(client)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await client.close()
    return client


async def replay(request):
    if not CACHE.is_file():
        return web.json_response({"sent": False, "reason": "no event was captured"})
    clients = list(request.app[CLIENTS])
    if len(clients) != 1:
        return web.json_response(
            {"sent": False, "reason": "expected exactly one HA subscriber"}
        )
    frame = CACHE.read_text(encoding="utf-8")
    await clients[0].send_str(frame)
    event = json.loads(frame)["data"]
    return web.json_response(
        {
            "sent": True,
            "event_number": event["event_number"],
            "endpoint_id": event["endpoint_id"],
            "event_id": event["event_id"],
        }
    )


if __name__ == "__main__":
    app = web.Application()
    app[CLIENTS] = set()
    app.router.add_get("/ws", connect)
    app.router.add_post("/replay", replay)
    web.run_app(app, host="127.0.0.1", port=5581)
