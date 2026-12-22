# Roadmap — LOB mid-price prediction

Goal: predict whether BTCUSDT's mid-price moves up, down or stays flat over the next *k* order book snapshots.
Start simple: get a working baseline before attempting any deep learning.

---

## Phase 1 — Data recorder (Python)  ← CURRENT
Record about one week of data while reading the theory (Phase 2).

**Scope (version 1):** three Binance spot streams for BTCUSDT
- `btcusdt@depth20@100ms`: top-20 bid/ask levels, pushed every 100 ms
- `btcusdt@trade`: every individual trade
- `btcusdt@depth@100ms`: order book changes (diff stream). Gives `depth20` its missing exchange timestamp and gives the C++ feed handler real data to replay. Recorded only, not processed in Python.
- *Undecided:* `btcusdt@bookTicker`, every best bid/ask update (needed for exact OFI). Decide in Concept 2, before recording starts.

Full order book reconstruction (REST snapshot + diff stream + sequence checks) is deliberately **out of scope** for the Python recorder.
It becomes the C++ feed handler in Phase 5. The recorder does save REST snapshots, because replaying the diffs needs a starting book.

### Concept walkthrough (one at a time, decide → implement → review)
- [x] **1. Push vs pull.** WebSocket streams vs REST polling. Why a recorder must use push. Single vs combined streams.
- [ ] **2. Message anatomy.** What fields the depth20, trade and diff payloads contain (check the docs). Decide on `bookTicker`. What `lastUpdateId` and the buyer-is-maker flag mean.
- [ ] **3. Timestamps.** Exchange time vs local receive time. Wall clock vs monotonic clock. Why both matter for later latency simulation. Clock sync on Windows.
- [ ] **4. Number representation.** Prices and quantities arrive as strings. Floats vs Decimal vs integer ticks. Tick size and lot size from `exchangeInfo`.
- [ ] **5. Storage schema.** Wide (bid_px_0..19, bid_qty_0..19…) vs long format. Parquet vs CSV. One file per hour per stream. File naming. Flushing buffers.
- [ ] **6. Concurrency.** asyncio + `websockets`. Producer/consumer queue so disk writes never block receiving. What happens if the queue grows. Measure how much trade bursts delay depth messages.
- [ ] **7. Reliability.** Ping/pong, forced disconnect after 24h, reconnecting with exponential backoff. Log every gap to a gap log file. Never lose data silently.
- [ ] **8. Data quality checks.** Crossed books (best bid ≥ best ask), duplicate or non-increasing `lastUpdateId`, time gaps, jumps in trade ID (lost trades, refillable from Binance's public archive), breaks in the diff `U`/`u` sequence. A daily summary script.
- [ ] **9. Running 24/7.** Laptop vs cheap VPS, logging, process restart. Disk usage estimate per day.
- [ ] **10. Validation.** Load the **first hour** into pandas and plot mid-price and spread to prove the pipeline works end to end. Do this before starting the long recording, so a schema bug costs an hour and not a week.

**Milestone 1:** recorder running continuously, ≥ 5 clean days of data, gap log reviewed.

---

## Phase 2 — Theory (in parallel with Phase 1)
- [ ] Cont, Kukanov & Stoikov (2014), *The Price Impact of Order Book Events* (order flow imbalance, OFI)
- [ ] Cartea, Jaimungal & Penalva, *Algorithmic and High-Frequency Trading*, first chapters (microstructure basics: mid, spread, microprice, queues)
- [ ] Gould & Bonart (2015), [*Queue Imbalance as a One-Tick-Ahead Price Predictor in a Limit Order Book*](https://arxiv.org/abs/1512.03492). This is the Phase 3 baseline; read it before starting Phase 3.
- [ ] Skim: Zhang, Zohren & Roberts (2019), *DeepLOB*

---

## Phase 3 — First real result
- [ ] Exploratory analysis: mid-price, spread distribution, how often the mid actually changes (class imbalance)
- [ ] Label definition: up/down/flat over next *k* snapshots with a flat threshold. Write it down. A label must never span a recording gap.
- [ ] Baseline: one feature, top-of-book imbalance `I = (bid_qty − ask_qty) / (bid_qty + ask_qty)` → logistic regression
- [ ] Time-ordered split into train / validation / test (e.g. days 1–3 / 4 / 5). Tune on validation only; use the test set once, at the end. Drop the last *k* rows before each boundary, because their labels look into the next period. One test day is one market regime, so keep recording and re-test on later days.
- [ ] Metrics: log loss and per-class precision/recall, compared with the majority class. Accuracy alone misleads: in a 4-minute sample (2026-12-22) the mid was unchanged over 95% of 100 ms steps. Report results separately when |I| is large.

**Milestone 2:** a notebook showing whether imbalance predicts the next mid move better than the majority-class baseline on log loss, on unseen days.

---

## Phase 4 — Better models
- [ ] More features: OFI, deeper levels, microprice, trade flow
- [ ] LightGBM with walk-forward validation
- [ ] DeepLOB. Does it really beat the baseline out of sample?
- [ ] Event-driven backtest with fees, executable prices and simulated latency. **Goal: measure the signal and explain whether it survives costs, not show a profit.** A taker round trip costs about 20 bps at the base fee; the median 10-second mid move in a 4-minute sample was 0.65 bps.

## Phase 5 — C++
The feed handler **starts as soon as the recorder is collecting diff data**, alongside Phase 3 and before LightGBM and DeepLOB. C++ matters most for HFT roles, so it shouldn't wait for the models. Inference waits for a trained model.

- [ ] C++ feed handler: full order book from REST snapshot + diff stream, with sequence and gap handling. Replay recorded diffs and check the top 20 levels against the recorded `depth20` snapshots
- [ ] C++ inference for the trained model (hand-written vs ONNX Runtime / Treelite), median and 99th-percentile latency benchmarks
