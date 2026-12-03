from __future__ import annotations

import gzip
import json
import os
from datetime import datetime
from typing import Any, Mapping
from urllib.parse import quote, urlencode

import requests

from backend.providers.base import (
    InstrumentUnavailableError,
    ProviderAuthenticationError,
    ProviderError,
    ProviderClient,
)


API_BASE = "https://api.upstox.com"
NSE_INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"


class UpstoxClient(ProviderClient):
    provider_id = "upstox"
    display_name = "Upstox"
    historical_request_interval = 0.06

    def __init__(self, access_token: str) -> None:
        self._http = requests.Session()
        self._http.headers.update({
            "Accept": "application/json",
            "Authorization": f"Bearer {access_token}",
        })

    def _request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._http.request(method, url, timeout=30, **kwargs)
        except requests.RequestException as exc:
            raise ProviderError("Could not reach the Upstox API.") from exc

        if response.status_code in {401, 403}:
            raise ProviderAuthenticationError("The saved Upstox session has expired.")
        if not response.ok:
            try:
                error_data = response.json()
            except ValueError:
                error_data = {}
            errors = error_data.get("errors", []) if isinstance(error_data, dict) else []
            first_error = errors[0] if isinstance(errors, list) and errors and isinstance(errors[0], dict) else {}
            error_code = str(first_error.get("errorCode") or first_error.get("error_code") or "")
            if error_code in {"UDAPI100011", "UDAPI1021"}:
                raise InstrumentUnavailableError("Upstox rejected this instrument key.")
            raise ProviderError(f"Upstox API request failed with HTTP {response.status_code}.")

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError("Upstox returned an unreadable response.") from exc
        if not isinstance(payload, dict):
            raise ProviderError("Upstox returned an unexpected response format.")
        if payload.get("status") == "error":
            raise ProviderError("Upstox reported an API error.")
        return payload

    def profile(self) -> dict[str, Any]:
        payload = self._request("GET", f"{API_BASE}/v2/user/profile")
        data = payload.get("data") or {}
        return {
            "user_name": data.get("user_name", ""),
            "user_id": data.get("user_id", ""),
            "products": data.get("products", []),
            "exchanges": data.get("exchanges", []),
        }

    def holdings(self) -> list[dict[str, Any]]:
        payload = self._request("GET", f"{API_BASE}/v2/portfolio/long-term-holdings")
        return [
            {
                "symbol": str(row.get("trading_symbol") or row.get("tradingsymbol") or "").upper(),
                "exchange": str(row.get("exchange") or "").upper(),
                "quantity": row.get("quantity", 0),
                "average_price": row.get("average_price", 0),
                "last_price": row.get("last_price", 0),
                "pnl": row.get("pnl", 0),
            }
            for row in payload.get("data", [])
        ]

    def list_instruments(self, exchange: str) -> list[dict[str, Any]]:
        if exchange.upper() != "NSE":
            return []
        try:
            response = requests.get(NSE_INSTRUMENTS_URL, timeout=60)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ProviderError("Could not download the Upstox NSE instrument master.") from exc

        try:
            content = response.content
            if content.startswith(b"\x1f\x8b"):
                content = gzip.decompress(content)
            records = json.loads(content.decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise ProviderError("The Upstox NSE instrument master was unreadable.") from exc
        if not isinstance(records, list):
            raise ProviderError("The Upstox NSE instrument master had an unexpected format.")

        return [
            {
                "instrument_id": str(row.get("instrument_key") or ""),
                "symbol": str(row.get("trading_symbol") or "").upper(),
                "company": row.get("name") or row.get("trading_symbol") or "",
                "exchange": row.get("exchange") or "",
                "instrument_type": row.get("instrument_type") or "",
            }
            for row in records
            if row.get("segment") == "NSE_EQ"
            and row.get("instrument_type") == "EQ"
            and row.get("trading_symbol")
            and row.get("instrument_key")
        ]

    def daily_candles(self, instrument_id: str | int, from_date: str, to_date: str) -> list[dict[str, Any]]:
        encoded_key = quote(str(instrument_id), safe="")
        url = f"{API_BASE}/v3/historical-candle/{encoded_key}/days/1/{quote(to_date)}/{quote(from_date)}"
        payload = self._request("GET", url)
        candles = (payload.get("data") or {}).get("candles", [])
        normalized = []
        for candle in candles:
            try:
                normalized.append({
                    "date": datetime.fromisoformat(str(candle[0])),
                    "open": candle[1],
                    "high": candle[2],
                    "low": candle[3],
                    "close": candle[4],
                })
            except (IndexError, TypeError, ValueError) as exc:
                raise ProviderError("Upstox returned an invalid daily candle.") from exc
        return normalized


class UpstoxProvider:
    provider_id = "upstox"
    display_name = "Upstox"
    authorization_code_label = "Authorization code"

    def __init__(self, redirect_uri: str | None = None) -> None:
        self._redirect_uri = (redirect_uri or os.getenv("UPSTOX_REDIRECT_URI", "")).strip()

    def authorization_url(self, api_key: str) -> str:
        if not self._redirect_uri:
            raise ValueError("Set UPSTOX_REDIRECT_URI to the exact redirect URI registered for your Upstox app.")
        query = urlencode({
            "response_type": "code",
            "client_id": api_key.strip(),
            "redirect_uri": self._redirect_uri,
        })
        return f"{API_BASE}/v2/login/authorization/dialog?{query}"

    def authenticate(self, credentials: Mapping[str, str]) -> dict[str, str]:
        client_id = str(credentials.get("api_key") or "").strip()
        client_secret = str(credentials.get("api_secret") or "").strip()
        code = str(credentials.get("request_token") or "").strip()
        if not self._redirect_uri:
            raise ValueError("Set UPSTOX_REDIRECT_URI to the exact redirect URI registered for your Upstox app.")
        if not client_id or not client_secret or not code:
            raise ValueError("Upstox login requires an API key, API secret, and authorization code.")

        try:
            response = requests.post(
                f"{API_BASE}/v2/login/authorization/token",
                headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": self._redirect_uri,
                    "grant_type": "authorization_code",
                },
                timeout=30,
            )
        except requests.RequestException as exc:
            raise ProviderError("Could not reach the Upstox token service.") from exc
        if not response.ok:
            raise ProviderAuthenticationError("Upstox could not validate this authorization code. It may be expired or already used.")
        try:
            access_token = response.json()["access_token"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderAuthenticationError("Upstox returned an invalid token response.") from exc
        return {"access_token": str(access_token)}

    def connect(self, session_data: Mapping[str, str]) -> UpstoxClient:
        access_token = str(session_data.get("access_token") or "")
        if not access_token:
            raise ProviderAuthenticationError("The saved Upstox session is incomplete.")
        return UpstoxClient(access_token)
