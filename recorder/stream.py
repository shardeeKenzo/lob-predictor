"""Binance combined-stream connection: opens one WebSocket and yields parsed messages.

Design and decisions: docs/components/recorder.md
"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing

from websockets.asyncio.client import connect

WS_BASE_URL = "wss://data-stream.binance.vision"
STREAMS = [
    "btcusdt@depth20@100ms",
    "btcusdt@trade",
    "btcusdt@depth@100ms",
    "btcusdt@bookTicker",
]


def build_combined_url(base: str, streams: list[str]) -> str:
    """Return the combined-stream URL, e.g. <base>/stream?streams=a/b."""
    if not streams:
        raise ValueError("streams must not be empty")
    symbols = [s.split("@")[0] for s in streams]
    if any(symbol != symbol.lower() for symbol in symbols):
        raise ValueError(f"symbols must be lowercase: {streams}")

    joined = "/".join(streams)
    return f"{base}/stream?streams={joined}"


async def stream_messages(url: str) -> AsyncIterator[dict]:
    """Connect and yield each message as {"stream": ..., "data": ...}.

    Never ends quietly: raises ConnectionClosed when the connection ends.
    """
    async with connect(url) as ws:
        while True:
            raw = await ws.recv()
            yield json.loads(raw)


def format_message(msg: dict) -> str:
    """Return a one-line summary. Raises KeyError if an expected field is missing."""
    stream, data = msg["stream"], msg["data"]
    if stream.endswith("@trade"):
        return f"TRADE  id={data['t']} price={data['p']} qty={data['q']} time={data['T']}"
    if "@depth20" in stream:
        return f"BOOK   id={data['lastUpdateId']} bids={data['bids'][:3]} asks={data['asks'][:3]}"
    if "@depth" in stream:
        return (f"DIFF   ids={data['U']}..{data['u']} time={data['E']} "
                f"changed: {len(data['b'])} bids, {len(data['a'])} asks")
    if stream.endswith("@bookTicker"):
        return f"BEST   id={data['u']} bid={data['b']} x {data['B']} ask={data['a']} x {data['A']}"
    raise ValueError(f"unexpected stream: {stream}")


async def main(n: int) -> None:
    """Print the first n messages, then close the connection."""
    url = build_combined_url(WS_BASE_URL, STREAMS)
    async with aclosing(stream_messages(url)) as messages:
        for _ in range(n):
            msg = await anext(messages)
            try:
                print(format_message(msg))
            except KeyError as missing:
                print(f"MISSING FIELD {missing} in {msg}")


if __name__ == "__main__":
    asyncio.run(main(20))
