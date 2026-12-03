from __future__ import annotations

from typing import Any

ATR_PERIOD = 14
STOP_ATR_MULTIPLE = 1.5
TARGET_R_MULTIPLES = (1, 2)


def rolling_sma(values: list[float], period: int) -> list[float | None]:
    """Return a simple moving average aligned with the input values."""
    if period < 1:
        raise ValueError("SMA period must be at least 1.")
    output: list[float | None] = [None] * len(values)
    rolling_sum = 0.0
    for index, value in enumerate(values):
        rolling_sum += float(value)
        if index >= period:
            rolling_sum -= float(values[index - period])
        if index >= period - 1:
            output[index] = rolling_sum / period
    return output


def wilder_atr(candles: list[dict[str, Any]], period: int = ATR_PERIOD) -> list[float | None]:
    """Return Wilder-smoothed ATR aligned to daily OHLC candles."""
    if period < 1:
        raise ValueError("ATR period must be at least 1.")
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


def detect_crossover(
    previous_short: float | None,
    previous_long: float | None,
    current_short: float | None,
    current_long: float | None,
) -> str | None:
    """Return Bullish/Bearish only when the moving averages cross on this bar."""
    if None in (previous_short, previous_long, current_short, current_long):
        return None
    if previous_short <= previous_long and current_short > current_long:
        return "Bullish"
    if previous_short >= previous_long and current_short < current_long:
        return "Bearish"
    return None


def calculate_reference_levels(
    crossover_type: str,
    entry_reference: float,
    atr: float,
    stop_atr_multiple: float = 1.5,
    target_r_multiples: tuple[int, ...] = (1, 2),
) -> dict[str, Any]:
    """Calculate the scanner's ATR-based stop and R-multiple target references."""
    if crossover_type not in {"Bullish", "Bearish"}:
        raise ValueError("Crossover type must be Bullish or Bearish.")
    if atr <= 0 or stop_atr_multiple <= 0 or not target_r_multiples or any(r <= 0 for r in target_r_multiples):
        raise ValueError("ATR, stop multiple, and target R multiples must be positive.")

    risk_per_share = atr * stop_atr_multiple
    direction = 1 if crossover_type == "Bullish" else -1
    stop_price = entry_reference - direction * risk_per_share
    targets = [entry_reference + direction * risk_per_share * multiple for multiple in target_r_multiples]
    levels_available = min([stop_price, *targets]) > 0
    return {
        "stop_price": round(stop_price, 2) if levels_available else None,
        "targets": [round(target, 2) if levels_available else None for target in targets],
        "risk_per_share": round(risk_per_share, 2),
        "levels_available": levels_available,
    }


