from __future__ import annotations

from backend.providers.base import ProviderAdapter
from backend.providers.upstox import UpstoxProvider
from backend.providers.zerodha import ZerodhaProvider


_PROVIDERS: dict[str, ProviderAdapter] = {}


def register_provider(provider: ProviderAdapter) -> None:
    """Register an adapter during application startup."""
    provider_id = provider.provider_id.strip().lower()
    if not provider_id:
        raise ValueError("A provider adapter must define a provider_id.")
    if provider_id in _PROVIDERS:
        raise ValueError(f"Provider '{provider_id}' is already registered.")
    _PROVIDERS[provider_id] = provider


def get_provider(provider_id: str) -> ProviderAdapter | None:
    return _PROVIDERS.get(provider_id.strip().lower())


register_provider(ZerodhaProvider())
register_provider(UpstoxProvider())


def available_providers() -> list[dict[str, str]]:
    return [
        {"id": provider.provider_id, "name": provider.display_name}
        for provider in _PROVIDERS.values()
    ]
