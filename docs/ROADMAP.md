# Roadmap — LOB mid-price prediction

Goal: predict whether BTCUSDT's mid-price moves up, down or stays flat over the next *k* order book snapshots.
Start simple: get a working baseline before attempting any deep learning.

---

## Phase 1 — Data recorder (Python)  ← CURRENT
Record about one week of data while reading the theory (Phase 2).

**Scope (version 1):** two Binance spot streams for BTCUSDT
- `btcusdt@depth20@100ms`: top-20 bid/ask levels, pushed every 100 ms
- `btcusdt@trade`: every individual trade

Full order book reconstruction (REST snapshot + diff stream + sequence checks) is deliberately **out of scope** for now.
It becomes the C++ feed handler in Phase 5.

### Concept walkthrough (one at a time, decide → implement → review)
- [ ] **1. Push vs pull.** WebSocket streams vs REST polling. Why a recorder must use push. Single vs combined streams.
- [ ] **2. Message anatomy.** What fields the depth20 and trade payloads contain (check the docs). What `lastUpdateId` and the buyer-is-maker flag mean.
- [ ] **3. Timestamps.** Exchange time vs local receive time. Wall clock vs monotonic clock. Why both matter for later latency simulation. Clock sync on Windows.
- [ ] **4. Number representation.** Prices and quantities arrive as strings. Floats vs Decimal vs integer ticks. Tick size and lot size from `exchangeInfo`.
- [ ] **5. Storage schema.** Wide (bid_px_0..19, bid_qty_0..19…) vs long format. Parquet vs CSV. One file per hour per stream. File naming. Flushing buffers.
- [ ] **6. Concurrency.** asyncio + `websockets`. Producer/consumer queue so disk writes never block receiving. What happens if the queue grows.
- [ ] **7. Reliability.** Ping/pong, forced disconnect after 24h, reconnecting with exponential backoff. Log every gap to a gap log file. Never lose data silently.
- [ ] **8. Data quality checks.** Crossed books (best bid ≥ best ask), duplicate or non-increasing `lastUpdateId`, time gaps. A daily summary script.
- [ ] **9. Running 24/7.** Laptop vs cheap VPS, logging, process restart. Disk usage estimate per day.
- [ ] **10. Validation.** Load one hour into pandas and plot mid-price and spread to prove the pipeline works end to end.

**Milestone 1:** recorder running continuously, ≥ 5 clean days of data, gap log reviewed.

---

## Phase 2 — Theory (in parallel with Phase 1)
- [ ] Cont, Kukanov & Stoikov (2014), *The Price Impact of Order Book Events* (order flow imbalance, OFI)
- [ ] Cartea, Jaimungal & Penalva, *Algorithmic and High-Frequency Trading*, first chapters (microstructure basics: mid, spread, microprice, queues)
- [ ] Skim: Zhang, Zohren & Roberts (2019), *DeepLOB*

---

## Phase 3 — First real result
- [ ] Exploratory analysis: mid-price, spread distribution, how often the mid actually changes (class imbalance)
- [ ] Label definition: up/down/flat over next *k* snapshots with a flat threshold. Write it down.
- [ ] Baseline: one feature, top-of-book imbalance `I = (bid_qty − ask_qty) / (bid_qty + ask_qty)` → logistic regression
- [ ] Time-ordered split (e.g. train days 1–4, test day 5). Compare with the majority class. Check accuracy separately when |I| is large.

**Milestone 2:** a notebook showing imbalance predicts the next mid move better than chance.

---

## Phase 4 — Better models
- [ ] More features: OFI, deeper levels, microprice, trade flow
- [ ] LightGBM with walk-forward validation
- [ ] DeepLOB. Does it really beat the baseline out of sample?
- [ ] Event-driven backtest with fees, executable prices and simulated latency

## Phase 5 — C++
- [ ] C++ feed handler: full order book from REST snapshot + diff stream, with sequence and gap handling
- [ ] C++ inference for the trained model (hand-written vs ONNX Runtime / Treelite), median and 99th-percentile latency benchmarks
