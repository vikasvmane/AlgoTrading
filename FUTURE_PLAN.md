# Future Plan: Zerodha Algo Trading Platform

**Status:** Planning document · **Last reviewed:** 2026-12-03

This roadmap describes a gradual path from the current local research dashboard toward a reliable, risk-controlled trading platform. It is a plan, not a statement that order execution or regulatory approval is already in place.

## Current baseline

The app currently provides:

- Local Kite Connect login, server-side access-token storage, and profile display.
- A Nifty 100 daily SMA crossover scanner with search, direction filters, sorting, progress, separate recent bullish/bearish shortlists, and data-quality provenance.
- A read-only My Signal page that scans current Kite NSE equity holdings and displays holding context with the same SMA/ATR research signals.
- Phase 1 research labels and ATR-based stop/target references. My Signal reads current settled NSE equity holdings, but the app does not fetch positions, orders, trades, or margin; it does not backtest a strategy, simulate orders, or place live orders.

Keep this distinction visible in the README and UI until those capabilities are actually implemented.

## Product and safety principles

1. Build and validate the research system before adding order placement.
2. A **signal** is a strategy output. An **order** is a separate action with validation, authorization, and an auditable lifecycle.
3. Do not present a technical signal or target as a guaranteed outcome or personalized recommendation.
4. Do not silently turn a historical candle close into an assumed execution price. Backtests and targets must state their entry/exit assumptions.
5. Keep credentials, tokens, and personal account data server side. Store only data that the applicable broker, exchange, and data-provider terms permit.
6. Keep a human approval step until strategy behavior, risk controls, broker rules, and failure handling have all been reviewed.

## Delivery roadmap

### Phase 0 — Define scope and clear data/regulatory gates (**Next**)

- Confirm intended use: private single-user research, personal automated trading, or a product for other users. The requirements differ materially.
- Confirm instruments, exchanges, products, trading hours, holding period, and whether the system will only generate signals, request approval for orders, or submit unattended orders.
- Before building order execution, verify the current SEBI, NSE, and Zerodha requirements for the intended setup. Check broker onboarding, API/static-IP requirements, order tagging, registration or identification thresholds, order types, monitoring, recordkeeping, and what changes require review. SEBI’s published implementation timeline says the retail-algo framework applies to all brokers from **2026-04-01**; confirm the broker’s current implementation and later updates rather than treating this roadmap as compliance clearance. See the [SEBI circular](https://www.sebi.gov.in/legal/circulars/feb-2025/safer-participation-of-retail-investors-in-algorithmic-trading_91614.html), [SEBI implementation timeline update](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2025/1759232056254.pdf), and [NSE implementation standards](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf).
- Confirm Kite Connect data rights before designing durable backtests or paper trading. Kite’s terms restrict some uses of live data; a Kite support response also says permanent storage and paper trading with live Kite market data are restricted. Do not build those flows around Kite data unless current terms or written permission allow them. Consider a licensed historical-data provider or synthetic fixtures where appropriate. See [Kite Connect terms](https://kite.trade/terms/) and [Kite support clarification](https://kite.trade/forum/discussion/16304/written-clarification-for-self-built-kite-connect-trading-system).
- Confirm whether a broker sandbox is currently available for this account and which endpoints it supports. The [Kite sandbox guide](https://kite.trade/docs/connect/v3/sandbox/) is useful reference material, but availability and permissions should be checked with Zerodha before relying on it.

**Exit criteria:** a short written scope and a source-linked checklist of the broker, exchange, regulatory, and data-use requirements for the chosen deployment model.

### Phase 1 — Specify signals, BUY/SELL meaning, and targets (**Done: research display v1**)

This phase defines deterministic research references; it is not a backtested or execution-ready strategy.

- **Strategy ID:** `nifty100-sma-crossover-atr-v1`.
- **Universe and bars:** the latest Nifty 100 constituents mapped to NSE equity instruments; daily candles. The request ends on the prior calendar date, excluding the current day’s potentially incomplete candle.
- **Signal rule:** Short SMA crosses above Long SMA = bullish; crosses below = bearish. Short/Long periods remain scanner inputs (defaults 6/30). Lookback filters crossover dates; ranking remains newest crossover first.
- **BUY candidate:** shown for a bullish crossover as a possible long-entry research setup. It is not an order.
- **SELL / EXIT review:** the Nifty 100 scanner shows this for a bearish crossover without checking whether the user owns the stock. My Signal separately places the same crossover beside current long-term NSE holdings as context; it does not turn the signal into a personal recommendation. This is not a short-entry signal and no sell order is placed.
- **Entry reference:** close of the completed crossover candle, not an assumed fill.
- **ATR method:** True Range is the maximum of high-low, absolute high-prior-close, and absolute low-prior-close. ATR(14) uses the initial average of the first 14 True Ranges and then Wilder smoothing. Reference: [QuantConnect ATR documentation](https://www.quantconnect.com/docs/v2/writing-algorithms/indicators/supported-indicators/average-true-range).
- **Stop/targets:** stop distance = 1.5 × ATR(14); 1R = that per-share distance. Bullish levels: Stop = reference − 1R, Target 1 = reference + 1R, Target 2 = reference + 2R. Bearish levels are mirrored as downside scenario references; they do not imply a short trade or a required exit price. Non-positive calculated price levels are omitted as `—`.
- The UI displays direction/action, crossover date, reference close, ATR, stop, targets, selected SMAs, strategy explanation, and the fact that no order is sent. The Signals page shows Top 3 and My Signal shows Top 5 bullish/bearish holding reviews, ranked by crossover recency.
- The deterministic rules in `backend/strategy.py` have isolated unit tests in `tests/test_strategy.py` for SMA, ATR, crossover boundaries, and stop/targets (14 tests; current statement-line coverage is reported in the README). Run `python3 -m unittest discover -s tests -v` before accepting changes to these rules.
- These values are **not backtested or validated** and do not account for actual fills, slippage, costs, positions, or personal circumstances. Do not interpret them as a recommendation or expected return. Tune or replace these defaults only through a documented research process and backtesting in a permitted data environment.

**Phase 1 exit criteria met:** the universe, candle policy, crossover conditions, action-label meanings, entry reference, ATR calculation, target formula, and ranking behavior are documented and reflected in the app. Position-aware execution, short selling, backtesting, and live orders remain out of scope for this phase.

### Phase 2 — Improve market data quality and provenance (**Done: scan quality v1**)

- Signal rows now carry the Kite daily-candle source, source candle timestamp, and retrieval timestamp. Scan summaries include when the official constituent CSV and Kite instrument master were retrieved, the instrument cache state, and the historical request window. Raw candle histories are not retained.
- Daily candle inputs are checked for invalid OHLC values, future dates, duplicate dates, out-of-order rows, missing history, and insufficient history. Rows are normalized to sorted unique session dates; detected conditions appear as scan counts and human-readable warnings.
- The UI marks potentially stale data and partial scans. Freshness uses a conservative calendar-day threshold because the app does not maintain an exchange holiday calendar. Large close-to-close gaps (30% or more) are flagged for review.
- The app documents Kite as the historical source and does not independently validate its corporate-action adjustments. No separate corporate-actions feed or automatic correction is applied.
- A failed instrument lookup can trigger one current NSE instrument-master refresh and retry. Remaining unmapped symbols and unavailable history are counted instead of silently disappearing.
- The scanner identifies that its universe is the current official Nifty 100 membership at scan time. Historical constituent membership is not available here, and the app does not perform historical evaluation or claim survivorship-free results. Obtain an allowed historical universe source before Phase 3 backtesting.

**Phase 2 exit criteria met for the current scan workflow:** provenance is surfaced, malformed/stale/incomplete inputs are flagged, and limitations around corporate actions and current-universe membership are explicit. Historical constituent sourcing remains a prerequisite for Phase 3 and is not claimed as completed by this phase.

### Phase 3 — Build a reproducible backtester (**Planned**)

- Separate the strategy engine from FastAPI and the Kite SDK so the same rules can be run against historical bars, previewed in the UI, or connected to an execution adapter later.
- Make calculations deterministic and prevent look-ahead bias. A daily-close signal cannot fill at that same close unless the strategy and execution model justify that assumption.
- Include realistic execution assumptions: brokerage, exchange and statutory charges, spread, slippage, partial fills, rejected orders, holidays, and order timing. Keep charge schedules configurable and sourced from current broker/exchange terms.
- Evaluate out-of-sample and walk-forward periods. Report drawdown, exposure, turnover, win/loss distribution, and costs in addition to returns. Keep parameter selection separate from evaluation data to reduce overfitting.
- Store strategy version and run configuration with each backtest. Do not present backtest performance as a forecast.
- Evaluate additional confirmation factors independently before combining them: relative volume/liquidity, RSI or ADX momentum/trend strength, a broad-market regime/breadth filter, sector-relative strength, and earnings growth/quality. Prefer one factor at a time with explicit data dates, missing-data rules, and out-of-sample validation.
- Kite Connect does not expose fundamental P/E. Add valuation only after a reliable, permitted data source is selected; compare sector/industry peers and earnings quality rather than using a universal threshold. Keep valuation separate from technical triggers until evidence supports a tested combination.

**Exit criteria:** reproducible runs on a permitted dataset with documented assumptions, costs, validation periods, and limitations.

### Phase 4 — Test without risking live orders (**Planned**)

- Add a **signal-only / shadow** mode that records decision events only when the market-data source terms allow that use.
- For simulated fills, use a broker sandbox only after confirming it is available and authorized, or use a licensed/synthetic dataset and a local simulated broker. Do not simulate fills against live Kite data unless current terms or written permission explicitly allow it.
- Compare expected fills with available market observations, and account for slippage, gaps, and rejected or partially filled orders.
- Require a meaningful observation period and documented acceptance thresholds before moving to a real account.

**Exit criteria:** strategy behavior and operational failure modes are understood without unattended live orders.

### Phase 5 — Add portfolio awareness and pre-trade risk controls (**In progress: read-only holdings view**)

- **Done (read-only holdings slice):** My Signal reads long-term NSE equity holdings through Kite and places quantity, average price, Kite last price/P&L, and crossover context together. It is not a reconciled portfolio ledger and does not include positions, orders, trades, or margin.
- Read positions, orders, trades, and available margin through the supported broker APIs; reconcile local state against broker state.
- Define controls before any order endpoint is enabled: maximum quantity/notional, per-position and portfolio exposure, concentration, daily loss limit, maximum open orders, duplicate-order prevention, price collars, stale-data checks, and a global kill switch.
- Separate “sell to exit” from “sell to open short.” Validate product, exchange, instrument eligibility, holdings, margin, and market hours for the chosen action.
- Make every rejected or blocked trade explainable in the UI. Fail closed when required account, price, or risk data is missing.

**Exit criteria:** each proposed order is checked against fresh account state and deterministic limits; all blocks, approvals, and decisions are auditable.

### Phase 6 — Add broker execution behind an approval gate (**Planned; gated by Phase 0**)

- Add an execution adapter with preview, manual approval, submission, order-status tracking, cancellation, and reconciliation as separate steps.
- Start with explicit per-order confirmation; do not add unattended execution until the user separately opts in and all legal, broker, strategy, and risk gates are satisfied.
- Use idempotency and duplicate detection so retries cannot create repeated orders. Treat timeouts as unknown order state until the broker is reconciled.
- Enforce current Kite and exchange rate limits and supported order-type rules. Never assume an API call’s success means an order filled.
- Keep a durable, tamper-evident audit trail of strategy version, signal, input snapshot permitted by data terms, risk checks, user approval, order request, broker response, fills, and errors—without logging credentials or tokens.

**Exit criteria:** broker-approved configuration, tested order lifecycle/recovery, functioning kill switch, and explicit human approval for the pilot.

### Phase 7 — Operational hardening and controlled rollout (**Planned**)

- Move secrets out of a plaintext local session file for any shared or hosted deployment. Use an OS keychain or managed secret store, access controls, encryption where appropriate, and rotation/revocation procedures.
- Add health checks for authentication, market-data freshness, scheduled tasks, and broker connectivity; add alerts for stale data, rejected orders, repeated failures, exposure limits, and disconnects.
- Define recovery behavior for process restarts, network outages, rate limits, duplicate callbacks, clock/time-zone issues, and partial fills.
- Keep development, test, and production credentials/configurations separate. Use least privilege and bind local development services to localhost.
- Roll out to a tightly limited, supervised pilot only after the previous gates pass. Review logs and actual execution against the strategy before changing limits.

**Exit criteria:** documented runbook, incident/kill-switch procedure, reconciliation, monitoring, and a reviewed limited pilot.

## Cross-cutting engineering practice — unit tests (**Done: initial strategy suite; ongoing**)

- Pure business rules stay in `backend/strategy.py`; provider calls and scan orchestration stay in `backend/signals.py`, and API/session behavior stays in `backend/main.py`.
- Every new or changed indicator, crossover condition, target formula, or valuation rule gets unit cases for expected behavior, boundaries, and missing/invalid inputs.
- Run `python3 -m unittest discover -s tests -v` from the repository root before considering a business-rule change complete. Unit tests must use deterministic local inputs and never require Kite credentials, network data, or live orders.
- These tests establish calculation behavior only. Separate backtesting, source validation, and shadow evaluation remain necessary before treating a strategy as effective.

## Cross-cutting engineering practice — browser UI tests (**Done: responsive layout checks; ongoing**)

- Playwright checks the Login, Overview, User, Signals, and My Signal screens at desktop and phone widths using mocked API responses. It checks viewport fit, section gaps, card gutters, and populated signal tables.
- Add or update UI checks whenever a visible page or interaction changes; run `cd frontend && npm run test:ui` before considering UI work complete. Keep visual review in the loop for spacing, typography, and accessibility that geometry assertions cannot evaluate.

## Suggested milestone order

1. Complete Phase 0 scope and compliance/data review.
2. Harden data provenance and implement the backtester (Phases 2–3).
3. Evaluate the v1 levels and any proposed revisions on permitted data; do not optimize them against the same evaluation period.
4. Evaluate in permitted shadow/simulation mode (Phase 4).
5. Add account-aware controls before any order capability (Phase 5).
6. Implement approved manual broker execution, then supervised rollout (Phases 6–7).

Do not skip ahead to live automation because a signal or target is displayed.

## BUY/SELL and target display

The current research UI distinguishes a **signal candidate** from an action:

| Display label | Intended meaning |
| --- | --- |
| **BUY candidate** | A configured long-entry condition fired; user review is required. |
| **SELL / EXIT review** | A bearish crossover asks the user to review long exposure. The app does not check whether the user owns the stock. |
| **SHORT candidate** | Not implemented. It needs a separate short-entry rule and explicit scope/compliance review. |

Each current row shows **Entry reference**, **ATR(14)**, **Stop**, **Target 1 (1R)**, and **Target 2 (2R)**. The user approved a stop distance of 1.5 × ATR(14); 1R is that distance. The levels are referenced to the completed crossover candle close and have not been backtested. Bullish targets project upward; bearish targets are downside scenario references, not short entries or required exits. This strategy produces no orders.

## Sources to re-check before live trading

- [SEBI retail algo trading circular](https://www.sebi.gov.in/legal/circulars/feb-2025/safer-participation-of-retail-investors-in-algorithmic-trading_91614.html)
- [SEBI implementation timeline update](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2025/1759232056254.pdf)
- [NSE implementation standards](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf)
- [Kite Connect terms](https://kite.trade/terms/)
- [Kite Connect order and rate-limit documentation](https://kite.trade/docs/connect/v3/exceptions/#api-rate-limit)
- [Kite Connect sandbox guide](https://kite.trade/docs/connect/v3/sandbox/)

Requirements can change. Re-check the current broker/exchange documents and obtain clarification from Zerodha for any unclear personal-account, data-retention, sandbox, or order-execution use before enabling those flows.

## Roadmap maintenance

When a phase starts, mark it **In progress** here. When a feature is implemented and checked, update the relevant README sections in the same change, mark only the completed sub-step **Done**, and leave remaining steps in this plan. The README should describe what a user can do today; this file should describe future work and its gates.
