from __future__ import annotations

from typing import Any, Mapping, Protocol


class ProviderError(RuntimeError):
    """Base error raised by a provider adapter."""


class ProviderAuthenticationError(ProviderError):
    """The provider rejected or expired its authenticated session."""


class InstrumentUnavailableError(ProviderError):
    """The provider could not resolve an instrument for a requested symbol."""


class ProviderClient(Protocol):
    """Normalized account and market-data operations used by the application."""

    @property
    def provider_id(self) -> str: ...

    @property
    def display_name(self) -> str: ...

    @property
    def historical_request_interval(self) -> float: ...

    def profile(self) -> dict[str, Any]: ...

    def holdings(self) -> list[dict[str, Any]]: ...

    def list_instruments(self, exchange: str) -> list[dict[str, Any]]: ...

    def daily_candles(self, instrument_id: str | int, from_date: str, to_date: str) -> list[dict[str, Any]]: ...


class ProviderAdapter(Protocol):
    """Authentication and session factory for one broker/data provider."""

    provider_id: str
    display_name: str
    authorization_code_label: str

    def authenticate(self, credentials: Mapping[str, str]) -> dict[str, str]: ...

    def connect(self, session_data: Mapping[str, str]) -> ProviderClient: ...

    def authorization_url(self, api_key: str) -> str: ...
