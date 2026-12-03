from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import quote

from kiteconnect import KiteConnect

from backend.providers.base import (
    InstrumentUnavailableError,
    ProviderAuthenticationError,
    ProviderClient,
)


class ZerodhaClient(ProviderClient):
    provider_id = "zerodha"
    display_name = "Zerodha Kite Connect"
    historical_request_interval = 0.36  # Kite documents three historical requests per second.

    def __init__(self, kite: KiteConnect) -> None:
        self._kite = kite

    @staticmethod
    def _raise_if_auth_expired(exc: Exception) -> None:
        if type(exc).__name__ in {"TokenException", "PermissionException"}:
            raise ProviderAuthenticationError("The saved Zerodha session has expired.") from None

    def profile(self) -> dict[str, Any]:
        try:
            data = self._kite.profile()
        except Exception as exc:
            self._raise_if_auth_expired(exc)
            raise
        return {
            "user_name": data.get("user_name", ""),
            "user_id": data.get("user_id", ""),
            "products": data.get("products", []),
            "exchanges": data.get("exchanges", []),
        }

    def holdings(self) -> list[dict[str, Any]]:
        try:
            rows = self._kite.holdings()
        except Exception as exc:
            self._raise_if_auth_expired(exc)
            raise
        return [
            {
                "symbol": str(row.get("tradingsymbol") or "").upper(),
                "exchange": str(row.get("exchange") or "").upper(),
                "quantity": row.get("quantity", 0),
                "average_price": row.get("average_price", 0),
                "last_price": row.get("last_price", 0),
                "pnl": row.get("pnl", 0),
            }
            for row in rows
        ]

    def list_instruments(self, exchange: str) -> list[dict[str, Any]]:
        try:
            rows = self._kite.instruments(exchange)
        except Exception as exc:
            self._raise_if_auth_expired(exc)
            raise
        return [
            {
                "instrument_id": str(row["instrument_token"]),
                "symbol": str(row.get("tradingsymbol") or "").upper(),
                "company": row.get("name") or row.get("tradingsymbol") or "",
                "exchange": row.get("exchange", ""),
                "instrument_type": row.get("instrument_type", ""),
            }
            for row in rows
            if row.get("tradingsymbol") and row.get("instrument_token")
        ]

    def daily_candles(self, instrument_id: str | int, from_date: str, to_date: str) -> list[dict[str, Any]]:
        try:
            return self._kite.historical_data(int(instrument_id), from_date, to_date, "day")
        except Exception as exc:
            self._raise_if_auth_expired(exc)
            if type(exc).__name__ == "InputException":
                raise InstrumentUnavailableError("The provider rejected this instrument identifier.") from None
            raise


class ZerodhaProvider:
    provider_id = "zerodha"
    display_name = "Zerodha Kite Connect"
    authorization_code_label = "Request token"

    def authorization_url(self, api_key: str) -> str:
        return f"https://kite.zerodha.com/connect/login?v=3&api_key={quote(api_key, safe='')}"

    def authenticate(self, credentials: Mapping[str, str]) -> dict[str, str]:
        api_key = str(credentials.get("api_key") or "").strip()
        api_secret = str(credentials.get("api_secret") or "").strip()
        request_token = str(credentials.get("request_token") or "").strip()
        if not api_key or not api_secret or not request_token:
            raise ValueError("Zerodha login requires an API key, API secret, and request token.")

        kite = KiteConnect(api_key=api_key)
        try:
            session = kite.generate_session(request_token, api_secret=api_secret)
        except Exception:
            raise ProviderAuthenticationError("Zerodha could not validate this request token.") from None
        return {"api_key": api_key, "access_token": str(session["access_token"])}

    def connect(self, session_data: Mapping[str, str]) -> ZerodhaClient:
        api_key = str(session_data.get("api_key") or "")
        access_token = str(session_data.get("access_token") or "")
        if not api_key or not access_token:
            raise ProviderAuthenticationError("The saved Zerodha session is incomplete.")
        kite = KiteConnect(api_key=api_key)
        kite.set_access_token(access_token)
        return ZerodhaClient(kite)
