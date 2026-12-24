# Recorder

**Status:** in progress. `recorder/stream.py` is complete (connects and prints); nothing is recorded yet.
**Phase:** 1 (see `docs/ROADMAP.md`).

## Purpose
Record BTCUSDT spot market data from Binance continuously to disk, so that later phases have a clean,
gap-logged dataset. Every message gets a local receive timestamp; exchange timestamps come from the
trade and diff streams (`depth20` has none of its own, see D7). It is also the groundwork for the Phase 5
C++ feed handler.

## How it works (current design)
One WebSocket connection to Binance's market-data-only endpoint, subscribed to four streams through
the combined-stream URL:

```
wss://data-stream.binance.vision/stream?streams=btcusdt@depth20@100ms/btcusdt@trade/btcusdt@depth@100ms/btcusdt@bookTicker&timeUnit=MICROSECOND
```

Every message arrives wrapped as `{"stream": "<name>", "data": <payload>}`. The recorder reads the
`stream` field to tell the four message types apart.

Each message also gets two local receive times, `recv_wall_ns` and `recv_mono_ns` (D10).

Not designed yet: number representation (4), storage (5), concurrency (6),
reliability/reconnects (7), data quality checks (8), deployment (9).

## Files

| File | Status | Role |
|---|---|---|
| `recorder/stream.py` | Implemented 2026-12-22 | Opens the combined connection and yields parsed messages. See outline below. |
| `requirements.txt` (repo root) | Implemented | Pinned dependencies (see D6). |

### Environment
- Python 3.14.11 in `.venv/` at the repo root (created by the owner).

### `recorder/stream.py` — approved outline
- `WS_BASE_URL`, `STREAMS`: config constants at the top.
- `build_combined_url(base, streams) -> str` — **implemented**: builds `<base>/stream?streams=a/b`.
  Keeps Binance's URL format in one testable place.
  - Fails fast with `ValueError` on an empty list or an uppercase symbol (the part before `@`). Only the symbol must
    be lowercase: `bookTicker` has a capital T. The first version checked the whole name and wrongly
    rejected it (fixed 2026-12-23).
    A config typo should crash at startup, not produce a connection that silently receives nothing.
  - Names are joined raw with `/`, not URL-encoded. Rejected `urllib.parse.urlencode`: it would turn
    `@` and `/` into `%40` and `%2F`, which deviates from the format in Binance's docs.
- `async def stream_messages(url)` — **implemented**: async generator. Connects, then yields each message as a parsed
  dict, forever. Separates *receiving* from *what to do with a message*, so the consumer can change
  (print now, queue to disk writer in Concept 6) without touching connection code.
  Rejected: one function that connects and prints (would need rewriting for the recorder).
  - Rejected: collecting messages in a list or queue and returning it. The stream never ends, so it
    would never return, and memory would grow without limit.
  - Uses `while True: await ws.recv()`, not `async for raw in ws`. The loop form ends silently when the
    server closes normally; `recv()` always raises `ConnectionClosed`, so no disconnect goes unnoticed.
  - Doesn't validate the URL or count messages. `build_combined_url` checks names, `STREAMS` is the only
    list of what we record, and how many messages to take is the caller's decision.
  - No queue of its own. The library buffers 16 frames, then stops reading from the socket. The proper
    queue between receiving and writing comes in Concept 6, outside this function.
- `format_message(msg) -> str` — **implemented** (added to the outline 2026-12-22): one-line summary per
  stream type. Separate from `main` so it can be tested without a connection.
- `async def main(n)` — **implemented**: temporary runner for Concept 1. Prints the first `n` messages.
  - Wraps the generator in `contextlib.aclosing`: stopping early does not close an async generator
    immediately, so the socket would stay open until Python cleans it up.
  - A missing field is reported with the whole message, and the run continues. Only `KeyError` is
    caught. Any other error stops the program, and the connection is still closed.
- `if __name__ == "__main__": asyncio.run(main(20))`.

---

## Decisions

### D1. Record our own data instead of using public datasets
**Decided:** 2026-12-21
**Choice:** build the recorder and collect ≥ 5 days of BTCUSDT spot data ourselves.
**Why:**
- The recorder is itself part of what the project demonstrates for HFT applications (reconnects, gap
  logging, clock handling).
- Our own local receive timestamps are needed later for latency simulation.
- It is the foundation for the Phase 5 C++ feed handler.

**Rejected alternatives:**
- *Binance public archive (data.binance.vision):* spot has only trades, aggTrades and klines. No order
  book data at all.
- *Tardis.dev free CSVs:* BTCUSDT spot book data (`incremental_book_L2`, `book_snapshot_25`), but free
  only for the first day of each month. Non-consecutive days; paid key for anything else.
- *Hybrid (Tardis free days now + recorder in parallel):* offered so Phase 3 could start without
  waiting. Owner chose to keep the original sequential plan.
- *FI-2010 / LOBSTER:* equities, not crypto; FI-2010 is pre-normalized.

### D2. Push (WebSocket streams), not pull (REST polling)
**Decided:** 2026-12-21 (Concept 1)
**Why:** polling only sees the book at the moments we ask; everything between polls is lost, each
request costs a network round trip (timestamp = when the response came back, not when the book
changed), and frequent polling burns rate limits. A recorder must capture every message of the
streams it subscribes to.
**Known limitation:** `depth20@100ms` is itself a snapshot taken every 100 ms by Binance. Orders that
appear and disappear within one window are never seen. Full book reconstruction from the diff stream
is deliberately deferred to Phase 5 (see D3).

### D3. Version-1 scope: `depth20@100ms` + `trade`, no full book reconstruction
**Partly superseded by D7:** the diff stream is now recorded too. Still no reconstruction in Python.
**Decided:** before Concept 1 (in `docs/ROADMAP.md`)
**Choice:** two streams: top-20 snapshots every 100 ms, and every individual trade.
**Why:** enough for top-of-book imbalance, deeper-level features, microprice and trade flow in
Phases 3–4, with much simpler code than a reconstructed book.
**Rejected (for now):** REST snapshot + diff stream with sequence checks. Becomes the C++ feed handler
in Phase 5.

### D4. One combined connection, not two raw connections
**Decided:** 2026-12-21 (Concept 1)
**Choice:** all streams on one WebSocket using the combined-stream URL.
**Why:**
- **One receive order** across both streams, which gives a consistent local timeline for depth and
  trades. Caveat: this is the order *we received* messages, not the order events happened at the
  exchange. Binance documents no cross-stream ordering guarantee, and a depth snapshot may or may not
  already include a trade received just after it. So alignment becomes easier, not unnecessary.
  Local timestamps alone can't fix this; the diff stream supplies the missing exchange time (D7).
- **Gaps hit both streams together.** One drop = one gap interval to log and exclude. With two
  connections, one stream can keep recording while the other is down, leaving a window with trades
  but no book (or the reverse). That would corrupt any feature combining both, unless trimmed by hand.
- One reconnect loop and one gap log instead of two.

**Rejected:** two raw connections (`/ws/btcusdt@depth20@100ms` and `/ws/btcusdt@trade`). Independent
failures create one-sided gaps; two receive orders must be merged by timestamp; twice the
reconnect/gap code.
**Accepted cost:** head-of-line blocking. A burst of trades can delay depth messages on the shared
TCP connection. Acceptable because this is not a trading system, but the delay is **not measured yet**.
A 4-minute sample peaked at 1,464 trades in one second, so Concept 6 must measure it.

### D5. Market-data-only endpoint
**Decided:** 2026-12-21
**Choice:** `wss://data-stream.binance.vision`.
**Why:** documented as serving only market data, which is all the recorder needs.
**Alternative:** `wss://stream.binance.com:9443` (or `:443`). Also works; keep as a fallback if the
data-stream endpoint misbehaves.

### D6. Pin exact dependency versions
**Decided:** 2026-12-21
**Choice:** `requirements.txt` pins exact versions (`websockets==17.4`, latest on PyPI that day).
**Why:** the recorder runs unattended for days. A library upgrade between restarts must not silently
change behaviour (keepalive defaults, exceptions) in the middle of a dataset. Upgrades are deliberate:
bump the pin, re-check the docs, update the facts section below.
**Rejected:** unpinned (`websockets`) or loose (`websockets>=14`). Convenient, but not reproducible.

### D7. Also record the diff stream `btcusdt@depth@100ms`
**Decided:** 2026-12-22
**Choice:** a third stream on the same connection, stored but not processed in Python. Also save REST
book snapshots, since replaying diffs needs a starting book. A new one is needed after every gap, because a
missed diff leaves the rebuilt book wrong (details: Concept 7).
**Why:**
- `depth20` has no exchange timestamp; diffs have event time `E`. Joining `depth20.lastUpdateId` to the
  diff's final update ID `u` recovers it.
- The Phase 5 C++ feed handler gets real data to replay, with `depth20` as the check.
- It can't be added to data that is already recorded.

**Rejected:** staying with two streams (simpler, but loses both benefits for good); reconstructing the
book in Python (that is the C++ component's job).
**Cost:** about 0.8 GB/day of raw JSON, on top of about 2 GB/day for the other two streams.

### D8. Detect lost trades with trade IDs
**Decided:** 2026-12-22
**Choice:** treat any jump in trade ID `t` as lost trades, log it, and refill from Binance's public
archive if needed.
**Why:** IDs are consecutive, so this finds losses that a quiet market would hide from a time-gap check.
**Rejected:** time gaps alone. No trades for a while can be normal.
**Limit:** only trades can be refilled. Lost book data stays lost.

### D9. Also record `btcusdt@bookTicker`
**Decided:** 2026-12-23 (Concept 2)
**Choice:** a fourth stream on the same connection.
**Why:** it sends every change of the best bid/ask, about 13 per `depth20` snapshot in the first sample.
Order flow imbalance (OFI) is defined on those changes, and they can't be added to recorded data later.
**Rejected:** approximating OFI from 100 ms snapshots. It misses everything between two snapshots.
**Cost:** about 1.7 GB/day of raw JSON, the largest stream.
**Limitation:** no exchange timestamp. Its update ID `u` falls inside one diff's `U..u` range, which
places it within about 100 ms.

### D10. Two local receive times per message, taken right after `recv()`
**Decided:** 2026-12-23 (Concept 3)
**Choice:** save the wall clock (`time.time_ns()`) and the monotonic clock (`time.monotonic_ns()`), both
at full precision, before parsing.
**Why:**
- Wall clock: gives the date and can be compared with exchange time.
- Monotonic clock: the only safe way to measure time between two messages, because the wall clock
  jumps (2.3 s forward and 1.35 s backward seen on this PC).
- Right after `recv()`: parsing and disk writes would add their own delay to the timestamp.

**Rejected:** wall clock only (jumps); monotonic only (no date, arbitrary zero); stamping after parsing
or at write time; a rounded wall clock (it couldn't be compared with exchange time).
**Limits:**
- Monotonic times are only comparable within one boot of the PC.
- `recv()` returns when our code reads the message. If our code falls behind, messages wait in buffers
  first and the timestamp is late.
- Exchange-to-local delay includes the error of the PC clock.

### D11. Exchange times in microseconds
**Decided:** 2026-12-23 (Concept 3)
**Choice:** `timeUnit=MICROSECOND` in the URL.
**Why:** finer times cost only three more digits and can't be added later. The gain is small so far: in
24 quiet seconds, 205 trades had 89 distinct microsecond times and 88 distinct millisecond times.
Trades from one taker order share the exact same time; use the trade ID for their order. Binance's public spot archive also uses microseconds since 2025, so refilled trades (D8) match.
**Rejected:** the default milliseconds.
**Watch out:** exchange times are in microseconds, local times in nanoseconds.

### D12. Keep the PC clock synced, and measure its error
**Decided:** 2026-12-23 (Concept 3)
**Choice:** the Windows Time service runs automatically (done), and the clock's error against a public
time server is measured and saved regularly (to build in Concept 8).
**Why:** syncing keeps errors small and avoids multi-second jumps. Measuring lets us correct delays
afterwards: `true delay = recv_wall - exchange time - clock error` (error positive = PC ahead).
**Rejected:** syncing only (Windows still leaves an unknown error); measuring only (big jumps stay).
**Status:** right after the first sync the PC still measured 50-100 ms ahead of a public time server, so
don't trust single delay values to better than about 100 ms yet.

---

## Verified external facts
Checked against the official Binance Spot WebSocket Streams docs on **2026-12-21**. Re-check before
relying on them; the API changes.

- **URL formats:** raw `/ws/<streamName>`; combined `/stream?streams=<a>/<b>/<c>`. Symbols lowercase.
- **Combined wrapper:** `{"stream": "<streamName>", "data": <rawPayload>}`.
- **Connection lifetime:** a single connection is valid for at most 24 hours.
- **Keepalive:** the server sends a ping every 20 s. If no pong arrives within 1 minute, it disconnects.
  The pong must carry the ping's payload.
- **Incoming message limit:** 5 messages/second per connection (pings, pongs and JSON control messages
  such as SUBSCRIBE count). Exceeding it disconnects; repeat offenders may be banned.
- **Max streams per connection:** 1024.
- **Connection attempts:** 300 per 5 minutes per IP.
- **Shutdown notice:** a `serverShutdown` event is sent before disconnect.
- **Live subscribe:** `{"method": "SUBSCRIBE", "params": [...], "id": 1}` works over an open
  connection (UNSUBSCRIBE and LIST_SUBSCRIPTIONS too). We use the URL instead.
- **Partial book depth:** `<symbol>@depth<5|10|20>[@100ms]`. Spot payload fields: `lastUpdateId`,
  `bids`, `asks`. **No exchange event timestamp.**
- **Trade stream:** `<symbol>@trade`, real-time. Payload includes trade time `T` and buyer-is-maker
  flag `m`.
- **Timestamps:** milliseconds by default. `timeUnit=MICROSECOND` in the URL switches to microseconds.

### Field meanings
Checked against Binance's docs on **2026-12-23**.
- Trade `m`: "Is the buyer the market maker?" `true` = the seller was the taker (seller-initiated),
  `false` = buyer-initiated. `M`: ignore. `T` = trade time, `E` = event time.
- One taker order that matches several resting orders produces several trades.
- Diff quantities are the **new total** at that price, not the change. `0` = remove the level.
- `lastUpdateId` / `u` = the last book change included in the message.
- `bookTicker`: `u` update ID, `b`/`B` best bid price/quantity, `a`/`A` best ask price/quantity.

### Measured on the live feed
4-minute sample on **2026-12-22**. Rough numbers from one short window, not long-run statistics.
- `depth20`: median interval 100 ms, max 319 ms. All 2,382 `lastUpdateId` values matched a diff `u`.
- Diff stream: keys `e, E, s, U, u, b, a`; no breaks in the `U`/`u` sequence.
- Trades: 55 per second on average, peak 1,464 in one second; no breaks in trade ID.
- Spread: 1 tick (0.01 USDT) in 100% of snapshots. The 20 levels together span about 1 bp of price.
- Mid unchanged: 95% of 100 ms steps, 78% over 1 s, 16% over 10 s.
- An uppercase stream name (`BTCUSDT@trade`) connects without error and delivers nothing.

- 2026-12-22, during a large download on the same network: delays up to about 5.8 s, silences of 4-8 s
  and one keepalive disconnect, but no breaks in diff IDs. All normal once the download finished.
- 2026-12-23: messages appear to arrive about 270 ms *before* their event time, so the PC clock runs
  behind by at least that much (Concept 3).

### Clocks on the recording PC
Measured on **2026-12-23** (Windows 11, Python 3.14.11).
- Windows moved the clock **forward by 2.3 s** in one step at 12:19 local time. Before that it ran
  behind (the 270 ms effect above). Afterwards it was about 25 ms ahead of two public time servers, and
  diffs arrived at least 138 ms after their event time.
- After sleep, Windows resets the time from the hardware clock. One such step went **backward by 1.35 s**.
- The Windows Time service was stopped (start type: manual) when checked.
- `time.time_ns()` is the wall clock and can jump. `time.monotonic_ns()` never goes backward, but its
  zero point is arbitrary. Both have a smallest step of 100 ns here.
- `&timeUnit=MICROSECOND` works on the combined URL: `E` and `T` then arrive in microseconds.

### Instrument and fees
Checked on **2026-12-22** (`exchangeInfo` and Binance's fee page).
- BTCUSDT tick size 0.01, lot step 0.00001.
- Base spot fee 0.100% maker / 0.100% taker (0.075% if paid in BNB).

### Library: `websockets` (Python)
Checked against the official docs on **2026-12-21**.
- Use the modern asyncio API: `from websockets.asyncio.client import connect`. Many tutorials still
  show the older `websockets.legacy` API.
- `connect(...)` works as an async context manager (`async with connect(url) as ws:`), as an infinite
  async iterator for automatic reconnection, or awaited directly.
- `await ws.recv()` returns the next message; it raises `ConnectionClosed` (`ConnectionClosedOK` or
  `ConnectionClosedError`) when the connection ends.
- The library answers protocol-level server pings with pongs automatically ("websockets handles
  them for you"), which covers Binance's 20 s ping.
- It also sends its own keepalive pings: by default every 20 s, expecting a pong within 20 s, else it
  closes the connection and our code gets `ConnectionClosed`. Controlled by `ping_interval` /
  `ping_timeout`. Note: our pings count toward Binance's 5 incoming messages/second limit (1 per 20 s
  is far below it).
