"""Configurações Django alteráveis online."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

__version__ = "0.1.0"

if TYPE_CHECKING:
    from .core import LiveConfig

    config: LiveConfig


def __getattr__(name: str) -> Any:
    # Import tardio: permite ``from django_live_settings import config`` em settings/urls sem carregar models cedo.
    if name == "config":
        from .core import config

        return config
    raise AttributeError(name)


__all__ = ["config", "__version__"]
