from __future__ import annotations

import csv
import io
import json
import math
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import requests


NIFTY_100_CSV_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty100list.csv"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_DATA_DIR = PROJECT_ROOT / "backend" / ".local"
INSTRUMENT_CACHE = LOCAL_DATA_DIR / "nse_equities.json"
INSTRUMENT_CACHE_SECONDS = 24 * 60 * 60
HISTORICAL_REQUEST_INTERVAL = 0.36  # Kite documents a 3 requests/second historical limit.
MARKET_TIMEZONE = ZoneInfo("Asia/Kolkata")
STRATEGY_VERSION = "nifty100-sma-crossover-atr-v1"
ATR_PERIOD = 14
STOP_ATR_MULTIPLE = 1.5
TARGET_R_MULTIPLES = (1, 2)


def now_market_iso() -> str:
    return datetime.now(MARKET_TIMEZONE).isoformat(timespec="seconds")


def fetch_nifty100_constituents() -> tuple[list[dict[str, str]], dict[str, Any]]:
    response = requests.get(
        NIFTY_100_CSV_URL,
        timeout=20,
        headers={"User-Agent": "KiteConnectLocalDashboard/1.0"},
    )
    response.raise_for_status()
    retrieved_at = now_market_iso()
    reader = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
    if not reader.fieldnames:
        raise RuntimeError("The official Nifty Indices CSV was empty or unreadable.")

    headers = {str(value).strip().lower(): value for value in reader.fieldnames if value}
    symbol_header = headers.get("symbol")
    company_header = headers.get("company name") or headers.get("company")
    if not symbol_header:
        raise RuntimeError("The official Nifty Indices CSV did not contain a Symbol column.")

    constituents = []
    seen = set()
    for row in reader:
        symbol = (row.get(symbol_header) or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        constituents.append({
            "symbol": symbol,
            "company": (row.get(company_header) or symbol).strip() if company_header else symbol,
        })

    if len(constituents) < 80:
        raise RuntimeError("The official Nifty 100 constituent file returned too few symbols.")
    return constituents, {
        "source": NIFTY_100_CSV_URL,
        "retrieved_at": retrieved_at,
        "http_last_modified": response.headers.get("Last-Modified"),
        "http_etag": response.headers.get("ETag"),
    }


def load_nse_equities(kite: Any, force_refresh: bool = False) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    try:
        if not force_refresh and INSTRUMENT_CACHE.exists():
            cache_mtime = INSTRUMENT_CACHE.stat().st_mtime
            cache_age = max(0, time.time() - cache_mtime)
            if cache_age < INSTRUMENT_CACHE_SECONDS:
                cached = json.loads(INSTRUMENT_CACHE.read_text(encoding="utf-8"))
                if isinstance(cached, dict) and cached:
                    cached_at = datetime.fromtimestamp(cache_mtime, MARKET_TIMEZONE).isoformat(timespec="seconds")
                    return cached, {
                        "source": "Kite Connect NSE instrument master",
                        "retrieved_at": cached_at,
                        "cache_status": "cached",
                        "cache_age_seconds": round(cache_age),
                    }
    except (OSError, ValueError):
        pass

    instruments = kite.instruments("NSE")
    equities = {
        str(item.get("tradingsymbol", "")).upper(): {
            "instrument_token": int(item["instrument_token"]),
            "name": item.get("name") or item.get("tradingsymbol") or "",
        }
        for item in instruments
        if item.get("exchange") == "NSE"
        and item.get("instrument_type") == "EQ"
        and item.get("tradingsymbol")
        and item.get("instrument_token")
    }

    LOCAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = INSTRUMENT_CACHE.with_suffix(".tmp")
    try:
        temp_path.write_text(json.dumps(equities), encoding="utf-8")
        temp_path.replace(INSTRUMENT_CACHE)
        INSTRUMENT_CACHE.chmod(0o600)
    except OSError:
        temp_path.unlink(missing_ok=True)
    return equities, {
        "source": "Kite Connect NSE instrument master",
        "retrieved_at": now_market_iso(),
        "cache_status": "refreshed",
        "cache_age_seconds": 0,
    }


def validate_daily_candles(candles: list[dict[str, Any]], to_date: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Validate daily OHLC rows, remove invalid/future/duplicate dates, then sort."""
    counters = {"invalid": 0, "duplicate": 0, "out_of_order": 0, "future": 0, "large_gaps": 0}
    by_date: dict[Any, dict[str, Any]] = {}
    previous_date = None
    for candle in candles:
        try:
            candle_date = candle["date"].date() if isinstance(candle["date"], datetime) else candle["date"]
            if not hasattr(candle_date, "isoformat"):
                raise ValueError("Invalid candle date")
            if previous_date is not None and candle_date < previous_date:
                counters["out_of_order"] += 1
            previous_date = candle_date
            if candle_date > to_date:
                counters["future"] += 1
                continue
            values = {key: float(candle[key]) for key in ("open", "high", "low", "close")}
            if not all(math.isfinite(value) and value > 0 for value in values.values()):
                raise ValueError("Invalid OHLC values")
            if values["high"] < max(values["open"], values["close"], values["low"]) or values["low"] > min(values["open"], values["close"], values["high"]):
                raise ValueError("Inconsistent OHLC values")
            cleaned = {**candle, **values, "date": candle["date"]}
            if candle_date in by_date:
                counters["duplicate"] += 1
            by_date[candle_date] = cleaned
        except (KeyError, TypeError, ValueError, OverflowError):
            counters["invalid"] += 1

    ordered = [by_date[day] for day in sorted(by_date)]
    for previous, current in zip(ordered, ordered[1:]):
        previous_close = previous["close"]
        if previous_close > 0 and abs(current["close"] / previous_close - 1) >= 0.30:
            counters["large_gaps"] += 1
    return ordered, counters


def rolling_sma(values: list[float], period: int) -> list[float | None]:
    output: list[float | None] = [None] * len(values)
    rolling_sum = 0.0
    for index, value in enumerate(values):
        rolling_sum += value
        if index >= period:
            rolling_sum -= values[index - period]
        if index >= period - 1:
            output[index] = rolling_sum / period
    return output


def wilder_atr(candles: list[dict[str, Any]], period: int = ATR_PERIOD) -> list[float | None]:
    """Return Wilder-smoothed ATR aligned to each candle."""
    true_ranges: list[float] = []
    for index, candle in enumerate(candles):
        high = float(candle["high"])
        low = float(candle["low"])
        if index == 0:
            true_ranges.append(high - low)
            continue
        previous_close = float(candles[index - 1]["close"])
        true_ranges.append(max(
            high - low,
            abs(high - previous_close),
            abs(low - previous_close),
        ))

    output: list[float | None] = [None] * len(candles)
    if len(true_ranges) < period:
        return output

    current_atr = sum(true_ranges[:period]) / period
    output[period - 1] = current_atr
    for index in range(period, len(true_ranges)):
        current_atr = (current_atr * (period - 1) + true_ranges[index]) / period
        output[index] = current_atr
    return output


def scan_nifty100(
    kite: Any,
    short_period: int,
    long_period: int,
    lookback_days: int,
    max_stocks: int,
    on_progress: Callable[[int, int, str], None],
    portfolio_mode: bool = False,
) -> dict[str, Any]:
    portfolio_by_symbol: dict[str, dict[str, Any]] = {}
    portfolio_provenance = None
    unsupported_portfolio_holdings = 0
    if portfolio_mode:
        holdings = kite.holdings()
        portfolio_fetched_at = now_market_iso()
        for holding in holdings:
            symbol = str(holding.get("tradingsymbol") or "").strip().upper()
            exchange = str(holding.get("exchange") or "").upper()
            quantity = int(holding.get("quantity") or 0)
            if not symbol or quantity <= 0:
                continue
            if exchange != "NSE":
                unsupported_portfolio_holdings += 1
                continue
            previous = portfolio_by_symbol.get(symbol)
            average_price = float(holding.get("average_price") or 0)
            last_price = float(holding.get("last_price") or 0)
            pnl = float(holding.get("pnl") or 0)
            if previous:
                old_quantity = previous["holding_quantity"]
                combined_quantity = old_quantity + quantity
                previous["average_price"] = ((previous["average_price"] * old_quantity) + (average_price * quantity)) / combined_quantity
                previous["holding_quantity"] = combined_quantity
                previous["portfolio_pnl"] += pnl
                previous["last_price"] = last_price or previous["last_price"]
            else:
                portfolio_by_symbol[symbol] = {
                    "holding_quantity": quantity,
                    "average_price": average_price,
                    "last_price": last_price,
                    "portfolio_pnl": pnl,
                }
        constituents = [{"symbol": symbol, "company": symbol} for symbol in portfolio_by_symbol]
        universe_provenance = {
            "source": "Kite Connect portfolio holdings",
            "retrieved_at": portfolio_fetched_at,
        }
        portfolio_provenance = {
            "source": "Kite Connect long-term equity holdings",
            "retrieved_at": portfolio_fetched_at,
            "holding_count": len(portfolio_by_symbol),
            "nse_holding_count": len(portfolio_by_symbol),
            "unsupported_exchange_holdings": unsupported_portfolio_holdings,
        }
    else:
        constituents, universe_provenance = fetch_nifty100_constituents()
    instruments, instrument_provenance = load_nse_equities(kite)
    matched = [
        (constituent, instruments.get(constituent["symbol"]))
        for constituent in constituents
    ]
    matched = [(constituent, instrument) for constituent, instrument in matched if instrument]
    if not matched and not portfolio_mode:
        raise RuntimeError("No requested stocks matched Kite's NSE equity instrument list.")

    today = datetime.now(MARKET_TIMEZONE).date()
    from_date = today - timedelta(days=(max(long_period, ATR_PERIOD) + lookback_days) * 2 + 20)
    # Excluding today's candle makes the signal close-confirmed and avoids using
    # a still-forming daily bar during the market session.
    to_date = today - timedelta(days=1)
    last_started = 0.0
    signals_by_symbol: dict[str, dict[str, Any]] = {}
    failed = 0
    missing_instruments = len(constituents) - len(matched)
    unavailable_history = 0
    insufficient_history = 0
    invalid_candles = 0
    duplicate_candles = 0
    out_of_order_candles = 0
    future_candles = 0
    large_gaps = 0
    candles_received = 0
    latest_dates = []
    stale_symbols = 0
    instrument_refresh_attempted = False
    if portfolio_mode:
        for constituent in constituents:
            symbol = constituent["symbol"]
            portfolio = portfolio_by_symbol[symbol]
            signals_by_symbol[symbol] = {
                "ticker": symbol,
                "company": symbol,
                "crossover_type": None,
                "action_label": "No fresh crossover",
                "signal_state": "Awaiting valid history",
                "crossover_date": None,
                "close": None,
                "entry_reference": None,
                "atr": None,
                "stop_price": None,
                "target_1": None,
                "target_2": None,
                "levels_available": False,
                "sma_short": None,
                "sma_long": None,
                **portfolio,
            }
        for constituent in constituents:
            if constituent["symbol"] not in instruments:
                signals_by_symbol[constituent["symbol"]]["signal_state"] = "Instrument unavailable"

    for index, (constituent, instrument) in enumerate(matched, start=1):
        instrument = instruments.get(constituent["symbol"], instrument)
        wait_for = HISTORICAL_REQUEST_INTERVAL - (time.monotonic() - last_started)
        if wait_for > 0:
            time.sleep(wait_for)
        last_started = time.monotonic()

        retrieved_at = None
        try:
            candles = kite.historical_data(
                instrument["instrument_token"],
                from_date.strftime("%Y-%m-%d"),
                to_date.strftime("%Y-%m-%d"),
                "day",
            )
            retrieved_at = now_market_iso()
        except Exception as exc:
            if type(exc).__name__ in {"TokenException", "PermissionException"}:
                raise RuntimeError("The saved Kite session has expired. Log in again and rerun the scan.") from None
            if type(exc).__name__ == "InputException" and not instrument_refresh_attempted:
                instrument_refresh_attempted = True
                instruments, instrument_provenance = load_nse_equities(kite, force_refresh=True)
                refreshed_instrument = instruments.get(constituent["symbol"])
                if refreshed_instrument:
                    instrument = refreshed_instrument
                    retry_wait = HISTORICAL_REQUEST_INTERVAL - (time.monotonic() - last_started)
                    if retry_wait > 0:
                        time.sleep(retry_wait)
                    last_started = time.monotonic()
                    try:
                        candles = kite.historical_data(
                            instrument["instrument_token"],
                            from_date.strftime("%Y-%m-%d"),
                            to_date.strftime("%Y-%m-%d"),
                            "day",
                        )
                        retrieved_at = now_market_iso()
                    except Exception as retry_exc:
                        if type(retry_exc).__name__ in {"TokenException", "PermissionException"}:
                            raise RuntimeError("The saved Kite session has expired. Log in again and rerun the scan.") from None
                        failed += 1
                        if portfolio_mode:
                            signals_by_symbol[constituent["symbol"]]["signal_state"] = "History request failed"
                        on_progress(index, len(matched), constituent["symbol"])
                        continue
                else:
                    missing_instruments += 1
                    if portfolio_mode:
                        signals_by_symbol[constituent["symbol"]]["signal_state"] = "Instrument unavailable"
                    on_progress(index, len(matched), constituent["symbol"])
                    continue
            else:
                failed += 1
                if portfolio_mode:
                    signals_by_symbol[constituent["symbol"]]["signal_state"] = "History request failed"
                on_progress(index, len(matched), constituent["symbol"])
                continue

        candles_received += len(candles)
        candles, candle_checks = validate_daily_candles(candles, to_date)
        invalid_candles += candle_checks["invalid"]
        duplicate_candles += candle_checks["duplicate"]
        out_of_order_candles += candle_checks["out_of_order"]
        future_candles += candle_checks["future"]
        large_gaps += candle_checks["large_gaps"]
        if not candles:
            unavailable_history += 1
            if portfolio_mode:
                signals_by_symbol[constituent["symbol"]]["signal_state"] = "No usable history"
            on_progress(index, len(matched), constituent["symbol"])
            continue
        latest_candle_date = candles[-1]["date"].date() if isinstance(candles[-1]["date"], datetime) else candles[-1]["date"]
        latest_dates.append(latest_candle_date)
        if (to_date - latest_candle_date).days > 4:
            stale_symbols += 1
        if len(candles) < max(long_period, ATR_PERIOD) + 1:
            insufficient_history += 1
            if portfolio_mode:
                signals_by_symbol[constituent["symbol"]]["signal_state"] = "Insufficient indicator history"
            on_progress(index, len(matched), constituent["symbol"])
            continue
        closes = [float(candle["close"]) for candle in candles]
        short_sma = rolling_sma(closes, short_period)
        long_sma = rolling_sma(closes, long_period)
        atr_values = wilder_atr(candles)
        if portfolio_mode:
            latest_index = len(candles) - 1
            latest_atr = atr_values[latest_index]
            signals_by_symbol[constituent["symbol"]].update({
                "company": constituent["company"] or instrument["name"] or constituent["symbol"],
                "signal_state": "No crossover in lookback",
                "close": round(closes[latest_index], 2),
                "sma_short": round(float(short_sma[latest_index]), 2) if short_sma[latest_index] is not None else None,
                "sma_long": round(float(long_sma[latest_index]), 2) if long_sma[latest_index] is not None else None,
                "atr": round(latest_atr, 2) if latest_atr is not None else None,
                "data_source": "Kite Connect historical daily candles",
                "source_candle_timestamp": candles[latest_index]["date"].isoformat(),
                "candle_retrieved_at": retrieved_at,
            })
            if short_sma[latest_index] is not None and long_sma[latest_index] is not None:
                signals_by_symbol[constituent["symbol"]]["trend_state"] = "Short SMA above Long SMA" if short_sma[latest_index] >= long_sma[latest_index] else "Short SMA below Long SMA"
            else:
                signals_by_symbol[constituent["symbol"]]["signal_state"] = "Insufficient indicator history"

        for candle_index in range(1, len(candles)):
            previous_short = short_sma[candle_index - 1]
            previous_long = long_sma[candle_index - 1]
            current_short = short_sma[candle_index]
            current_long = long_sma[candle_index]
            if None in (previous_short, previous_long, current_short, current_long):
                continue

            crossover_type = None
            if previous_short <= previous_long and current_short > current_long:
                crossover_type = "Bullish"
            elif previous_short >= previous_long and current_short < current_long:
                crossover_type = "Bearish"
            if not crossover_type:
                continue

            candle_date = candles[candle_index]["date"].date()
            cutoff = latest_candle_date - timedelta(days=lookback_days)
            if candle_date < cutoff:
                continue
            atr_value = atr_values[candle_index]
            if atr_value is None or atr_value <= 0:
                continue

            entry_reference = closes[candle_index]
            risk_per_share = atr_value * STOP_ATR_MULTIPLE
            if crossover_type == "Bullish":
                stop_price = entry_reference - risk_per_share
                target_1 = entry_reference + risk_per_share * TARGET_R_MULTIPLES[0]
                target_2 = entry_reference + risk_per_share * TARGET_R_MULTIPLES[1]
                action_label = "BUY candidate"
            else:
                stop_price = entry_reference + risk_per_share
                target_1 = entry_reference - risk_per_share * TARGET_R_MULTIPLES[0]
                target_2 = entry_reference - risk_per_share * TARGET_R_MULTIPLES[1]
                action_label = "SELL / EXIT review"

            levels_are_positive = min(stop_price, target_1, target_2) > 0

            signals_by_symbol[constituent["symbol"]] = {
                "ticker": constituent["symbol"],
                "company": constituent["company"] or instrument["name"] or constituent["symbol"],
                "crossover_type": crossover_type,
                "action_label": action_label,
                "signal_state": "Fresh bullish crossover" if crossover_type == "Bullish" else "Fresh bearish crossover",
                "trend_state": "Short SMA above Long SMA" if crossover_type == "Bullish" else "Short SMA below Long SMA",
                "strategy_version": STRATEGY_VERSION,
                "crossover_date": candle_date.isoformat(),
                "close": round(closes[candle_index], 2),
                "entry_reference": round(entry_reference, 2),
                "atr": round(atr_value, 2),
                "stop_price": round(stop_price, 2) if levels_are_positive else None,
                "target_1": round(target_1, 2) if levels_are_positive else None,
                "target_2": round(target_2, 2) if levels_are_positive else None,
                "levels_available": levels_are_positive,
                "risk_per_share": round(risk_per_share, 2),
                "target_method": "ATR(14) Wilder · 1.5 ATR stop · 1R / 2R targets",
                "data_source": "Kite Connect historical daily candles",
                "source_candle_timestamp": candles[candle_index]["date"].isoformat(),
                "candle_retrieved_at": retrieved_at,
                "sma_short": round(float(current_short), 2),
                "sma_long": round(float(current_long), 2),
                **(portfolio_by_symbol.get(constituent["symbol"], {}) if portfolio_mode else {}),
            }

        on_progress(index, len(matched), constituent["symbol"])

    all_rows = list(signals_by_symbol.values())
    all_rows.sort(key=lambda row: (row["crossover_date"] is not None, row["crossover_date"] or "", row["ticker"]), reverse=True)
    signal_rows = [row for row in all_rows if row["crossover_type"] in {"Bullish", "Bearish"}]
    signals = all_rows if portfolio_mode else signal_rows
    top_bullish = [row.copy() for row in signal_rows if row["crossover_type"] == "Bullish"][:3]
    top_bearish = [row.copy() for row in signal_rows if row["crossover_type"] == "Bearish"][:3]
    for group in (top_bullish, top_bearish):
        for rank, signal in enumerate(group, start=1):
            signal["rank"] = rank

    selected = signals[:max_stocks]
    for rank, signal in enumerate(selected, start=1):
        signal["rank"] = rank

    latest_available_date = max(latest_dates).isoformat() if latest_dates else None
    calendar_age = (to_date - max(latest_dates)).days if latest_dates else None
    possibly_stale = calendar_age is None or calendar_age > 4 or stale_symbols > 0
    warnings = []
    if possibly_stale:
        warnings.append("Latest available daily candle is missing or more than four calendar days behind the requested date; market holidays may explain some delays.")
    if stale_symbols:
        warnings.append(f"{stale_symbols} mapped instruments have latest candles more than four calendar days behind the requested date; holidays may explain some delays.")
    if missing_instruments:
        missing_label = "current Kite holdings" if portfolio_mode else "current index constituents"
        warnings.append(f"{missing_instruments} {missing_label} could not be mapped to the current Kite NSE instrument list; renamed or removed symbols may be included.")
    if failed:
        warnings.append(f"{failed} historical requests failed, so this scan is incomplete.")
    if unavailable_history:
        warnings.append(f"{unavailable_history} mapped instruments returned no usable daily history.")
    if insufficient_history:
        warnings.append(f"{insufficient_history} instruments had too few valid candles for the selected SMA and ATR calculations.")
    if invalid_candles:
        warnings.append(f"{invalid_candles} invalid OHLC candles were excluded.")
    if duplicate_candles:
        warnings.append(f"{duplicate_candles} duplicate daily dates were collapsed to one candle each.")
    if out_of_order_candles:
        warnings.append(f"{out_of_order_candles} out-of-order candle rows were sorted before calculations.")
    if future_candles:
        warnings.append(f"{future_candles} candles after the requested completed-session cutoff were excluded.")
    if large_gaps:
        warnings.append(f"{large_gaps} close-to-close moves of 30% or more were detected; review possible corporate actions or source discontinuities.")
    data_quality = {
        "status": "partial" if warnings else "complete",
        "possibly_stale": possibly_stale,
        "latest_available_candle_date": latest_available_date,
        "requested_through_date": to_date.isoformat(),
        "calendar_days_behind": calendar_age,
        "symbols_with_history": len(latest_dates),
        "stale_symbols": stale_symbols,
        "unavailable_history": unavailable_history,
        "insufficient_history": insufficient_history,
        "missing_instruments": missing_instruments,
        "failed_requests": failed,
        "candles_received": candles_received,
        "invalid_candles_excluded": invalid_candles,
        "duplicate_candles_collapsed": duplicate_candles,
        "out_of_order_candles_sorted": out_of_order_candles,
        "future_candles_excluded": future_candles,
        "large_price_gaps": large_gaps,
        "warnings": warnings,
    }
    provenance = {
        "universe": universe_provenance,
        "instrument_master": instrument_provenance,
        "historical_candles": {
            "source": "Kite Connect historical daily candles",
            "interval": "day",
            "retrieved_at": now_market_iso(),
            "requested_from_date": from_date.isoformat(),
            "requested_through_date": to_date.isoformat(),
            "latest_available_date": latest_available_date,
            "candle_timestamp_semantics": "Daily candle date marker supplied by Kite; interpreted as the trading-session date.",
            "corporate_action_policy": "Provider adjustments may be applied; no independent corporate-action feed is used. Large close gaps are flagged for review.",
        },
        "universe_policy": ("Current Kite NSE equity holdings at scan time." if portfolio_mode else "Current official Nifty 100 membership at scan time; not a historical membership snapshot."),
        "historical_evaluation_supported": False,
    }

    return {
        "results": selected,
        "data_quality": data_quality,
        "data_provenance": provenance,
        "short_period": short_period,
        "long_period": long_period,
        "lookback_days": lookback_days,
        "max_stocks": max_stocks,
        "constituents": len(constituents),
        "matched": len(matched),
        "failed": failed,
        "signals_found": len(signal_rows),
        "portfolio": portfolio_provenance,
        "as_of": datetime.now(MARKET_TIMEZONE).isoformat(timespec="minutes"),
        "strategy_version": STRATEGY_VERSION,
        "atr_period": ATR_PERIOD,
        "stop_atr_multiple": STOP_ATR_MULTIPLE,
        "target_r_multiples": list(TARGET_R_MULTIPLES),
        "candle_policy": "latest completed daily candle; current date excluded",
        "ranking_method": "most recent crossover date first",
        "top_bullish": top_bullish,
        "top_bearish": top_bearish,
    }
