from __future__ import annotations

from typing import Any

from django.apps import AppConfig
from django.core import checks
from django.core.exceptions import ImproperlyConfigured, ValidationError


def check_definitions(app_configs: Any = None, **kwargs: Any) -> list[checks.CheckMessage]:
    """Confere a declaração ``RUNTIME_SETTINGS`` e se cada padrão passa na própria validação."""
    from . import registry

    try:
        defs = registry.get_definitions()
    except (ImproperlyConfigured, ImportError) as exc:
        return [checks.Error(str(exc), id="django_runtime_settings.E001")]
    errors: list[checks.CheckMessage] = []
    for d in defs.values():
        try:
            d.validate(d.default)
        except ValidationError as exc:
            errors.append(
                checks.Error(
                    f"Padrão de {d.key!r} não passa na validação: {'; '.join(exc.messages)}",
                    id="django_runtime_settings.E002",
                )
            )
    return errors


class RuntimeSettingsConfig(AppConfig):
    name = "django_runtime_settings"
    verbose_name = "Configurações online"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        checks.register(check_definitions)
