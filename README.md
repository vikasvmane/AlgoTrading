# Algo Trading Dashboard

A local trading account dashboard built with **React + Vite** and **Python + FastAPI**. It connects to Zerodha Kite Connect or Upstox through interchangeable provider adapters, displays the signed-in account profile, and scans Nifty 100 stocks for daily simple moving average (SMA) crossovers.

The scanner is informational. It does not place orders or make investment decisions.

## Contents

- [What the app does](#what-the-app-does)
- [App screenshots](#app-screenshots)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Setup and run](#setup-and-run)
- [Sign in](#sign-in)
- [Use the dashboard](#use-the-dashboard)
- [Understand Signals](#understand-signals)
- [My Signal](#my-signal)
- [Backend API](#backend-api)
- [Business logic and unit tests](#business-logic-and-unit-tests)
- [Browser UI tests](#browser-ui-tests)
- [Security and local data](#security-and-local-data)
- [Configuration and customization](#configuration-and-customization)
- [Development roadmap](#development-roadmap)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)
- [Keeping this guide current](#keeping-this-guide-current)

## What the app does

- **Appearance:** choose Dark, Light, or Colorful from the dashboard header. The selected theme is saved as a local browser preference and restored on your next visit.
- **Overview:** shows the connection state and a small account summary.
- **User:** retrieves the selected provider’s profile and shows the account name, user ID, enabled products, and exchanges.
- **Signals:** reads the current Nifty 100 constituents from the official NSE Indices CSV, maps them to the selected provider’s NSE equity instruments, fetches completed daily candles, detects SMA crossovers, and ranks the latest signals by crossover date. Rows clearly label a **BUY candidate** or **SELL / EXIT review**, show formula-based stop and target reference prices. Search and filter by ticker/company or crossover direction, click table headings to sort, and review separate Top 3 bullish and bearish shortlists.
- **My Signal:** reads long-term NSE equity holdings from the selected provider and applies the same SMA crossover and ATR reference logic. It places holdings, provider-reported last price/P&L, and recent signal context together, with separate Top 5 BUY MORE and SELL / EXIT review lists and clickable table sorting. It is read-only; it does not place orders or provide a personalized recommendation.
- **Local session reuse:** keeps the access token in a backend-only file so a browser reload, Vite refresh, or local app restart does not require another login while the provider token remains valid.

## App screenshots

These screenshots use synthetic account and scan data from the UI tests. They do not contain live broker account details.

<table>
  <tr><th>Secure login</th><th>Overview</th></tr>
  <tr>
    <td><img src="docs/screenshots/login.png" alt="Provider-based trading dashboard login page" width="100%"></td>
    <td><img src="docs/screenshots/overview-dark.png" alt="Dark theme dashboard overview" width="100%"></td>
  </tr>
  <tr><th>User profile</th><th>Signals scanner</th></tr>
  <tr>
    <td><img src="docs/screenshots/user-profile-dark.png" alt="Kite account profile with products and exchanges" width="100%"></td>
    <td><img src="docs/screenshots/signals-dark.png" alt="Nifty 100 SMA signals scanner with sample result" width="100%"></td>
  </tr>
  <tr><th>My Signal portfolio review</th><th>Light theme</th></tr>
  <tr>
    <td><img src="docs/screenshots/my-signal-dark.png" alt="My Signal holdings and crossover review" width="100%"></td>
    <td><img src="docs/screenshots/theme-light.png" alt="Dashboard in the Light theme" width="100%"></td>
  </tr>
  <tr><th colspan="2">Colorful theme</th></tr>
  <tr><td colspan="2"><img src="docs/screenshots/theme-colorful.png" alt="Dashboard in the Colorful theme" width="100%"></td></tr>
</table>

Mobile Overview preview:

![Dashboard Overview on a phone](docs/screenshots/overview-mobile.png)

## Architecture

The React app talks only to the local FastAPI service. FastAPI routes account and market-data work through a provider registry. Zerodha and Upstox adapters return the same normalized profile, holdings, instrument list, and daily OHLC candle shape. The scanner consumes that provider-neutral contract and does not import or call a broker SDK. The browser receives profile fields and scanner results, never an access token.

```mermaid
flowchart LR
    Browser[React + Vite browser app]
    API[FastAPI local backend]
    Session[(Local session file)]
    Instruments[(24 hour NSE instrument cache)]
    Indices[NSE Indices official Nifty 100 CSV]
    Registry[Provider registry]
    Zerodha[Zerodha adapter]
    Upstox[Upstox adapter]
    Kite[Kite Connect API]
    UpstoxAPI[Upstox API]
    Scanner[Provider-neutral SMA scanner]

    Browser -->|Login fields / profile / scans / portfolio review| API
    API -->|Authenticate and query account/data| Registry
    Registry -->|TRADING_DATA_PROVIDER| Zerodha
    Registry -->|TRADING_DATA_PROVIDER| Upstox
    Zerodha -->|Provider SDK calls| Kite
    Upstox -->|HTTPS API calls| UpstoxAPI
    API -->|Save provider ID + session material| Session
    Session -->|Reuse session| API
    API -->|Fetch current constituents| Indices
    API -->|Load or refresh provider instrument IDs| Instruments
    Kite -->|Profile, holdings, instruments, candles| Zerodha
    UpstoxAPI -->|Profile, holdings, instruments, candles| Upstox
    Zerodha -->|Normalized provider data| API
    Upstox -->|Normalized provider data| API
    API --> Scanner
    Scanner -->|Ranked crossovers| API
    API -->|Status, profile fields, scan results| Browser
```

### What each part is responsible for

| Part | Responsibility |
| --- | --- |
| React frontend (`frontend/`) | Login form, dashboard tabs, scanner controls, progress, scan results, and My Signal portfolio review. It does not store or calculate with the access token. |
| FastAPI backend (`backend/main.py`) | Provider discovery, generic login/session routing, profile access, and background scan job endpoints. |
| Provider contract and registry (`backend/providers/`) | Normalizes login, profile, holdings, NSE instruments, daily candles, provider-specific request pacing, and provider errors. Zerodha and Upstox adapters are registered. |
| Scanner (`backend/signals.py`) | Loads the Nifty 100 CSV or provider holdings, then calculates SMAs/ATR, validates candles, and ranks crossovers using the common provider contract. |
| Zerodha adapter (`backend/providers/zerodha.py`) | Wraps the Kite SDK and maps Kite instruments, account values, and daily candles into the normalized provider shape. |
| Upstox adapter (`backend/providers/upstox.py`) | Exchanges the OAuth authorization code, downloads Upstox’s [NSE instrument master](https://upstox.com/developer/api-documentation/instruments/), and maps [profile](https://upstox.com/developer/api-documentation/get-profile/), [holdings](https://upstox.com/developer/api-documentation/get-holdings/), and [V3 daily candles](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/) into the normalized provider shape. |
| NSE Indices CSV | Current Nifty 100 symbols and company names. |

### Adding another provider

`GET /api/providers` lists adapters registered in `backend/providers/registry.py`. Zerodha and Upstox are supported. To add another provider, implement the adapter and client contracts in `backend/providers/base.py`, translate authentication, profile, holdings, NSE instrument identifiers, daily OHLC candles, rate pacing, and provider errors into the normalized shape, then register it in `registry.py`. The scanner then uses the new adapter without knowing its SDK or API. The login page reads the active provider’s name and authorization-code label from the backend; provider selection stays in backend environment configuration. Never persist API secrets; persist only the minimum provider session material needed for local reuse.

The adapter contract has two parts:

- **Provider adapter:** `provider_id`, `display_name`, `authorization_code_label`, `authorization_url(api_key)`, `authenticate(credentials)`, and `connect(session_data)`.
- **Connected client:** `profile()` returns `user_name`, `user_id`, `products`, and `exchanges`; `holdings()` returns `symbol`, `exchange`, `quantity`, `average_price`, `last_price`, and `pnl`; `list_instruments(exchange)` returns `instrument_id`, `symbol`, `company`, `exchange`, and `instrument_type`; `daily_candles(instrument_id, from_date, to_date)` returns rows with `date`, `open`, `high`, `low`, and `close`. Set `historical_request_interval` to respect that provider’s request limit. Map expired-login and invalid-instrument errors to the shared provider exceptions so the API and scanner can handle them consistently.

## Prerequisites

1. **Python 3.11 or newer.** The project virtual environment is named `.venv`.
2. **Node.js 20.19+ or 22.12+** and npm. These versions support the Vite version used by the project.
3. **A Zerodha Kite Connect app or Upstox Developer app**, with its API key and API secret.
4. **A short-lived authorization value:** a Kite request token or Upstox authorization code.
5. Internet access from the machine running the backend, for the selected provider and the official Nifty Indices CSV.

## Setup and run

Open two terminal windows. In the commands below, replace `/path/to/Zerodha` with the folder containing this project.

### 1. Create and prepare the Python environment

From the project root:

```bash
cd /path/to/Zerodha
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

If `.venv` already exists, activate it and install requirements as shown. On Windows, activate with `.venv\Scripts\activate` instead of `source .venv/bin/activate`.

### 2. Select the provider and start the backend

The backend defaults to Zerodha. To use Upstox, set its registered redirect URI and provider in the first terminal, from the project root with `.venv` active:

```bash
export TRADING_DATA_PROVIDER=upstox
export UPSTOX_REDIRECT_URI='https://your-registered-redirect-uri'
```

For Zerodha, use `export TRADING_DATA_PROVIDER=zerodha` or leave the default. Start FastAPI in the same terminal so it inherits the settings:

```bash
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

The local API is at `http://127.0.0.1:8000`. The interactive API reference is at `http://127.0.0.1:8000/docs`.

### 3. Start the frontend

In the second terminal:

```bash
cd /path/to/Zerodha/frontend
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). If dependencies have changed and npm reports that the lockfile is out of sync, use `npm install` once to update it, then use `npm ci` for later installs.

To create a production build of the frontend:

```bash
npm run build
```

## Sign in

The same login page works for both providers. It shows the active provider and labels the last field **Request token** for Zerodha or **Authorization code** for Upstox. `TRADING_DATA_PROVIDER` selects the provider; there is no provider selector in the UI. The page does not collect or store your broker account password.

### Zerodha

1. Find the API key and API secret in your Kite Connect developer app settings. See Kite’s [login flow documentation](https://kite.trade/docs/connect/v3/user/#login-flow) for the official sequence.
2. Start both local services and open the app.
3. Open the Kite Connect login URL in a browser, replacing `YOUR_API_KEY` with your API key:

   ```text
   https://kite.zerodha.com/connect/login?v=3&api_key=YOUR_API_KEY
   ```

4. Sign in to Zerodha and authorize the Kite Connect app. Kite redirects to the redirect URL configured for the app. Copy the `request_token` query parameter from that redirect URL.
5. In the local app, enter the API key, API secret, and request token, then select **Connect to Kite**.
6. On success, the app opens the dashboard and the backend saves the session locally.

If the request token has expired or already been exchanged, open a fresh provider login and get a new one. When the profile request shows that the saved session has expired, the app returns to login. If a later scanner request reports an expired session, select **Sign out** and log in again.

### Upstox

1. Create an app in [Upstox Developer Apps](https://account.upstox.com/developer/apps) and configure its redirect URI. Set `UPSTOX_REDIRECT_URI` to that exact registered URI before starting FastAPI.
2. Set `TRADING_DATA_PROVIDER=upstox`, restart FastAPI, and open the app. Enter your Upstox API key and select **Open Upstox login**; the backend builds the official authorization URL using the key and configured redirect URI.
3. Sign in and authorize at Upstox. Copy the `code` query parameter from the redirect URL and paste it into the **Authorization code** field. Enter the API secret and select **Connect to Upstox**.

Upstox authorization codes are single-use and must be exchanged with the exact redirect URI, API key, and API secret. Its access token expires at 3:30 AM the following day, so repeat the login flow after expiry. The app stores that token only in the backend’s local session file. See Upstox’s [authentication guide](https://upstox.com/developer/api-documentation/authentication/) and [Get Token API](https://upstox.com/developer/api-documentation/get-token/) for the official flow.

## Use the dashboard

### Overview

Shows whether a local broker session is saved, a small account summary, and a shortcut to the User tab. It is a workspace overview, not a market quote screen.

### User

The User tab calls `GET /api/profile` and displays:

- User name
- User ID
- Products enabled for the account
- Exchanges enabled for the account

The data is fetched from the selected provider when the dashboard loads. Use **Try again** if the provider is temporarily unavailable.

### Sign out

Select **Sign out** in the dashboard header to delete the local session file and return to login. Signing out does not log out of the broker website.

## Understand Signals

The Signals tab scans the **full Nifty 100 universe** each time **Generate signals** is selected. The Max Stocks setting limits how many ranked rows are shown; it does not reduce the number of constituents scanned.

### Scanner controls

| Control | Default | Valid range | Meaning |
| --- | ---: | ---: | --- |
| Short SMA | 6 | 2–100 days | Faster average, calculated from the most recent daily closes. |
| Long SMA | 30 | 3–250 days | Slower average. It must be greater than Short SMA. |
| Lookback Days | 90 | 1–365 calendar days | How far back from each stock’s latest available daily candle to include a crossover. |
| Max Stocks | 25 | 1–100 rows | Maximum number of ranked signals displayed after the scan. |

The table headings follow the selected periods (for example, **SMA 6** and **SMA 30** with the defaults).

### What is an SMA crossover?

A **simple moving average** is the arithmetic average of the closing prices over a selected number of daily candles. For a 6 day SMA, the backend averages the latest 6 closes; for a 30 day SMA, it averages the latest 30 closes. The crossover is confirmed from consecutive daily candles:

- **Bullish:** the short SMA was at or below the long SMA on the previous candle, then moves above it on the current candle.
- **Bearish:** the short SMA was at or above the long SMA on the previous candle, then moves below it on the current candle.

The result’s date, close, ATR, stop, target, and SMA values are taken from the candle where the crossover occurred. If a stock has multiple crossovers in the lookback window, only its most recent one is kept. Results are sorted newest date first; the rank reflects that order. If there is no crossover in the selected window, the scanner shows an empty state.

### Signal labels and reference levels

The current research view combines **SMA crossover + ATR reference levels**:

- A bullish crossover is labeled **BUY candidate**. It means the configured long-entry crossover rule fired; it is not an order or a personalized instruction to buy.
- A bearish crossover in the Nifty 100 Signals tab is labeled **SELL / EXIT review**. That scanner does not read holdings. In the separate My Signal tab, the same bearish crossover is shown beside held-stock context to support a review of existing exposure; it is not an automatic sell or a short-entry prompt.
- **Entry reference** is the close of the crossover candle. The scan uses completed daily candles only and excludes the current calendar date, so an unfinished daily bar cannot create a signal.
- **ATR(14)** uses Wilder smoothing of True Range. True Range is the maximum of high minus low, the absolute high minus prior close, and the absolute low minus prior close. See [QuantConnect’s ATR reference](https://www.quantconnect.com/docs/v2/writing-algorithms/indicators/supported-indicators/average-true-range) for the indicator definition.
- The stop distance is `1.5 × ATR(14)`. **1R** is that per-share distance. For a bullish signal, Stop = reference close − 1R, Target 1 = reference close + 1R, and Target 2 = reference close + 2R. For a bearish signal, the stop and target reference levels are mirrored above/below the close to show a downside scenario.

Kite Connect does not provide fundamental ratios such as stock P/E, so the app does not display P/E. A future fundamentals feature needs a reliable supported data source before it can be shown or used as a signal.

These are formula-based research references, not tested trading levels, actual order prices, or guarantees. Bearish downside targets are not short recommendations or required exit prices. A displayed **SELL / EXIT review** does not confirm that the user owns the stock. No orders are sent. If a mathematically calculated level is non-positive, the table shows `—` for those levels.

### Filters, sorting, and Top 3 shortlists

After a scan completes, use the controls above the table to:

- Search ticker symbols or company names.
- Show all signals, only bullish crossovers, or only bearish crossovers.
- Sort by the preset options or click any table heading to sort that column in ascending/descending order.

**Max Stocks** selects the newest signals returned for the main table. Search, direction filters, and table sorting then apply to those displayed rows. The two **Top 3 to review** cards are separate: each shows the three most recent bullish or bearish signals from the full scan, even if those rows fall outside Max Stocks. Their ranks are independent for each direction and are based on crossover date, not a prediction of return.

### Generate and read a scan

1. Open **Signals**.
2. Set the SMA periods, lookback, and maximum number of rows. Keep Short SMA lower than Long SMA.
3. Select **Generate signals**. A progress indicator shows how many symbols have been checked. Use **Refresh** at the top of Signals to run the same scan settings again; the last successful refresh time is shown beside it.
4. Review the BUY candidate and SELL / EXIT review labels and the reference levels, then use the table filters and sorting to explore the returned results. The table’s Rank column reflects the original crossover-date order even when the visible rows are filtered or sorted differently. Close, ATR, stop, targets, and SMAs are displayed in INR.

### Using a signal in a decision

The Signals tab is a research aid, not a buy/sell instruction. A bullish crossover can be a prompt to research a possible entry; a bearish crossover can prompt a review of an existing position or a planned exit. The ATR stop and targets show the selected formula around the crossover close; they have not been validated by backtesting and do not account for an actual fill, costs, or an individual’s goals and risk tolerance.

Before deciding, a user may independently review the broader price trend, trading volume, company information, the reason for entering or exiting, position size, and an exit or risk plan. A technical signal and historical market behavior cannot guarantee future results; see the SEC’s [Investor Bulletin on performance claims](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-47). The app does not know a user’s financial circumstances and does not place trades.

The scanner intentionally excludes the current calendar date from each request, so it works from completed daily candles. On a market holiday or before a new candle is available, the latest signal date may be older than the current date. The result panel reports the latest candle date, requested-through date, and whether inputs may be stale or incomplete.

### Scan duration and data handling

- Constituents are fetched from the [official Nifty 100 CSV](https://www.niftyindices.com/IndexConstituent/ind_nifty100list.csv) for each scan.
- Provider NSE equity instruments are cached separately under `backend/.local/` for 24 hours and refreshed after the cache expires.
- Historical candles are requested one instrument at a time and paced according to the selected adapter. Zerodha is paced to its documented [3 historical requests per second](https://kite.trade/docs/connect/v3/exceptions/#api-rate-limit) limit; Upstox’s daily history uses its [V3 historical candle API](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/). A full scan usually takes around 35 seconds, depending on network response time.
- A background job reports progress so the user can move between dashboard tabs while the scan continues. The most recent completed derived scan result is retained in the browser tab’s `sessionStorage`, so it can be restored after a page reload in that tab. This temporary browser session cache contains the displayed summary and signals, not raw candle history; it is cleared when the tab session ends or browser storage is cleared. Scan jobs and progress remain in backend memory until the backend restarts.
- Each result includes its source candle timestamp and retrieval timestamp. The scan summary records constituent CSV, instrument-master, and historical-candle provenance without storing raw candle history.
- Daily candle checks remove invalid and future-dated rows, collapse duplicate dates, sort out-of-order rows, count unavailable/insufficient history, and flag large close gaps for review. The Signals tab marks partial or possibly stale scans and explains the warnings. A stale warning is based on calendar-day age; holidays can make it conservative.
- Provider instrument identifiers are refreshed from the current instrument master after the first invalid-instrument response. Symbols that still cannot be mapped are omitted and counted. Historical request failures are counted; available signals are still returned with a partial-data warning.

## My Signal

Open **My Signal** to review the signed-in provider account’s long-term **NSE equity holdings**. It does not call the backend when opened. Use **Refresh** to fetch holdings and signals; the completed scan is cached in the current browser tab’s `sessionStorage`, so tab changes and reloads can restore it without another API call. The cache clears when the tab session ends, browser storage is cleared, you sign out, or a new login succeeds. The page shows shares, average cost, provider-reported last price and P&L, SMA alignment, the most recent crossover within the selected lookback, and ATR stop/target references. Holdings without a fresh crossover stay in the list with a “No crossover in lookback” status. Separate Top 5 lists show the newest bullish (BUY MORE review) and bearish (SELL / EXIT review) crossover dates among your holdings. Click any table heading to sort that column.

The page uses the selected provider’s long-term holdings API: [Kite holdings](https://kite.trade/docs/connect/v3/portfolio/#holdings) or [Upstox holdings](https://upstox.com/developer/api-documentation/get-holdings/). It excludes BSE-only holdings and does not include derivatives, mutual funds, or intraday positions. The derived holdings scan is cached in this tab’s session storage; the access token remains backend-only. A **BUY MORE REVIEW** label means the same bullish crossover appeared in a stock currently held. **SELL / EXIT REVIEW** means the same bearish crossover appeared. Neither label is personalized advice, a trade instruction, or an order. Levels use the historical crossover candle and do not account for average cost or portfolio risk.


The My Signal scan uses the same default 6/30 SMA periods, 90-day crossover lookback, completed daily candles, data-quality checks, and source provenance as Signals. Holdings and signal results are fetched when **Refresh** is selected; opening or returning to the page restores the last completed scan without a backend call.

## Backend API

The frontend uses these local endpoints:

| Method and path | Purpose | Browser response |
| --- | --- | --- |
| `GET /api/health` | Check whether FastAPI is responding. | Service status. |
| `GET /api/providers` | List registered provider adapters. | Zerodha and Upstox IDs and display names. |
| `GET /api/providers/active` | Read the provider selected by backend configuration. | Provider ID, display name, and authorization-code field label. |
| `GET /api/auth/authorize-url?api_key=...` | Build the active provider’s broker authorization URL. | URL only; Upstox requires `UPSTOX_REDIRECT_URI`. |
| `GET /api/auth/status` | Check whether a local provider session exists. | `authenticated` boolean only. |
| `POST /api/auth/login` | Authenticate the provider selected by `TRADING_DATA_PROVIDER` using the form values in `credentials`. Legacy top-level Zerodha fields are still accepted. | Success status only; never a provider access token. |
| `DELETE /api/auth/session` | Sign out and remove the saved session. | Empty success response. |
| `GET /api/profile` | Fetch the profile through the saved provider adapter. | User name, ID, products, and exchanges. |
| `POST /api/signals/scans` | Start a Nifty 100 scan. | A scan job ID. |
| `POST /api/signals/my-stocks/scans` | Read current provider holdings and scan their NSE equity symbols. | A scan job ID. |
| `GET /api/signals/scans/{job_id}` | Poll scan progress and retrieve its results. | Status, progress, summary, data-quality counts/warnings, source provenance, ranked signal rows with source-candle dates/retrieval timestamps, and the separate Top 3 bullish/bearish highlights for Signals and Top 5 highlights for My Signal. |

The interactive schema is available at `http://127.0.0.1:8000/docs` while the backend is running.

## Business logic and unit tests

Business rules that can be evaluated without a broker or network access live in `backend/strategy.py`: rolling SMA, Wilder ATR, bullish/bearish crossover detection, and ATR stop/target reference levels. `backend/signals.py` works with the provider-neutral client contract; SDK-specific calls stay in provider adapters under `backend/providers/`. The FastAPI route and account/session logic stays in `backend/main.py`.

The unit tests use Python’s built-in `unittest`; no test-only package install is required. From the project root, with Python 3.11+ available, run:

```bash
python3 -m unittest discover -s tests -v
```

The current suite has **14 unit tests**. To run the same tests and print current statement-line coverage for `backend/strategy.py`, use:

```bash
python3 tests/coverage_report.py
```

Current coverage is **100% (57/57) of executable statement lines in `backend/strategy.py`** (docstrings excluded; branch coverage is not measured). This percentage is intentionally limited to the pure strategy module; it does not describe coverage of API routes, NSE/Kite data retrieval, or scan orchestration. The report script uses Python’s built-in `trace` module and adds no dependency.

Run the suite after changing an indicator, crossover, or target rule and before treating the change as complete. Add a focused case for the new rule, its boundary conditions, and missing/invalid inputs. These tests do not call Kite, NSE, or place orders. They verify calculations, not strategy profitability or trading suitability.

## Browser UI tests

The browser UI tests use Playwright with a local Chromium browser and mock FastAPI responses, so they do not need broker credentials or live market data. They check provider-aware login labels and submission, My Signal’s no-auto-refresh behavior and cached results across tab changes and reloads, the Overview, User, Signals, and My Signal screens at desktop (1440 px) and phone (390 px) widths for horizontal overflow, surfaces that escape the viewport, consistent section gaps, readable card gutters, separated number steppers and units, centered scanner button labels, populated signal tables, all three themes across dashboard tabs, and preference persistence after reload.

Install frontend dependencies once, then run from `frontend/`:

```bash
npm install
npx playwright install chromium
npm run test:ui
```

Use `npm run test:ui:headed` to watch the browser while the tests run. Add or update these checks whenever a screen or interaction changes, and run them before treating a UI change as complete. The suite checks layout bounds; it does not replace a visual review of typography, color, or accessibility.

## Security and local data

- Provider login secrets are sent from the local browser form to the local FastAPI backend only for the exchange. It is not written to disk by this app.
- Provider session material is saved in `backend/.local/broker_session.json` with owner-only file permissions where the operating system supports them. Existing `kite_session.json` files remain readable so the current user does not need to log in again; sign out removes both formats. The `.local` folder is ignored by Git. Provider access tokens are stored locally, not encrypted by the app.
- The access token is never included in a frontend response, React state, URL, or browser storage. The browser gets an authenticated/unauthenticated status and the specific profile or signal data it requested. My Signal’s completed derived scan is cached in tab-scoped `sessionStorage` at the user’s request; it is cleared when the tab session ends, storage is cleared, the user signs out, or a new login succeeds. The authorization code is entered into the login form; it is not put into the URL by this app.
- `credentials.txt`, local `.env.local` files, `.venv/`, `node_modules/`, build output, and backend local data are excluded by `.gitignore`. Do not commit or share local credentials or session files.
- The FastAPI CORS allowlist is restricted to the local Vite origins `http://localhost:5173` and `http://127.0.0.1:5173`. Keep this app on a trusted local machine; do not expose the development servers to the public internet.

## Configuration and customization

- **Provider:** set backend `TRADING_DATA_PROVIDER=zerodha` or `TRADING_DATA_PROVIDER=upstox`; it defaults to `zerodha`. For Upstox, also set `UPSTOX_REDIRECT_URI` to the exact URI registered in the Upstox Developer app. Restart FastAPI after changing either setting. The choice is intentionally not exposed as a UI toggle.
- **Backend URL:** the frontend defaults to `http://127.0.0.1:8000`. To change it, create `frontend/.env.local` with `VITE_API_BASE_URL=http://127.0.0.1:8000` (replace the value as needed), then restart Vite. Update the FastAPI CORS allowlist in `backend/main.py` if the frontend origin changes.
- **Colors, spacing, typography, responsive layout, and dashboard themes:** `frontend/src/styles.css`; Playwright checks: `frontend/tests/ui/layout.spec.js`; gallery images: `docs/screenshots/`.
- **Login and dashboard screens, tabs, scanner controls, and tables:** `frontend/src/App.jsx`.
- **API behavior, session storage, profile/portfolio access, and API routes:** `backend/main.py`.
- **Provider contracts and adapters:** `backend/providers/base.py`, `backend/providers/zerodha.py`, `backend/providers/upstox.py`, and `backend/providers/registry.py`.
- **Market-data validation, scan orchestration, and ranking:** `backend/signals.py`.
- **Pure business rules:** `backend/strategy.py`; unit tests: `tests/test_strategy.py`.
- **Python dependencies:** `backend/requirements.txt`.
- **Frontend dependencies and scripts:** `frontend/package.json` and `frontend/package-lock.json`.

## Development roadmap

The Signals tab and My Signal tab show crossover labels and ATR-based stop/target references as research prompts. My Signal reads current long-term NSE equity holdings to provide portfolio context, but no screen submits orders or gives personalized advice. Backtesting, permitted simulation, broader portfolio risk controls, and broker execution remain in [FUTURE_PLAN.md](FUTURE_PLAN.md).

## Project structure

```text
Zerodha/
├── backend/
│   ├── main.py                 # Provider-neutral API routes and local session handling
│   ├── providers/
│   │   ├── base.py             # Normalized provider contracts and errors
│   │   ├── registry.py         # Registered provider adapters
│   │   ├── zerodha.py          # Kite Connect implementation
│   │   └── upstox.py           # Upstox OAuth and market-data implementation
│   ├── signals.py              # Provider-neutral scan orchestration
│   ├── strategy.py             # Pure SMA, ATR, crossover, and target rules
│   ├── requirements.txt        # Python dependencies
│   └── .local/                 # Local session and provider instrument caches; ignored by Git
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── playwright.config.js  # Browser UI test runner
│   ├── tests/ui/layout.spec.js # Responsive screen layout checks
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx             # Login and dashboard UI
│       ├── main.jsx            # React entry point
│       └── styles.css          # Dark visual theme and responsive styles
├── docs/
│   └── screenshots/           # Synthetic UI examples embedded above
├── tests/
│   ├── test_strategy.py        # Unit tests for deterministic strategy rules
│   └── coverage_report.py      # Run unit tests and report statement-line coverage
├── .gitignore
├── AGENTS.md                   # Project contribution guidance
├── FUTURE_PLAN.md              # Staged roadmap and trading/compliance gates
└── README.md
```

## Data definitions and known limitations

- The scanner uses the official Nifty 100 constituent CSV fetched at scan time. It does not have a historical constituent archive, so it does not support survivorship-safe historical evaluation or backtesting.
- The selected provider supplies daily candles. The app uses the candle date marker as the trading-session date, excludes today, and records both that date and the request retrieval time with each signal.
- Corporate-action handling is provider-managed and is not independently validated by this app. The app does not use a separate corporate-actions feed. A close-to-close move of 30% or more is flagged for review; this is only an anomaly check, not proof of a bad candle or a corporate action.
- A partial scan may still show available signals. Check the quality panel’s mapped-symbol, history, invalid-row, and request-failure counts before relying on the output. The current-member universe can omit renamed or delisted symbols and is unsuitable for historical membership analysis.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Frontend says the backend is unavailable | Confirm the backend terminal is running at port `8000`; open `http://127.0.0.1:8000/api/health`. |
| Login fails | Authorization values expire quickly and are single-use. Start a fresh provider login flow. For Upstox, confirm `UPSTOX_REDIRECT_URI` exactly matches the URI registered in the developer app. |
| User profile says the session expired | Sign in again with a fresh provider authorization value. Upstox access tokens expire at 3:30 AM the following day. |
| Signals results disappear after a page reload | Restore is limited to the same browser tab session. Check that browser session storage is enabled; a new tab or cleared browser data starts without the temporary result. Select **Refresh** to fetch a new scan. |
| Signals scan reports a network or data error | Check internet access to the selected provider and `niftyindices.com`, confirm the provider session is valid, then retry. |
| Signals scan takes a while | A full Nifty 100 scan makes roughly 100 daily-history requests and is paced to respect the selected provider’s API limit. |
| Vite cannot use port `5173` | Stop the process already using it or change the Vite port and the FastAPI CORS allowlist together. |
| Python packages fail to install | Confirm Python 3.11+ is active and that `.venv` is activated before installing `backend/requirements.txt`. |

## Keeping this guide current

This README is the project’s user-facing source of truth. When the app changes, update this guide in the same change if the update affects features, screens, defaults, calculations, data sources, API routes, security behavior, dependencies, setup, or run instructions. When roadmap work is implemented, move its user-facing details into the relevant README sections in the same change and update its status in `FUTURE_PLAN.md`. Keep the architecture diagram, project tree, and troubleshooting notes aligned with the code.
