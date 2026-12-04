from typing import Any

import pytest
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from django_runtime_settings import config
from django_runtime_settings.apps import check_definitions
from django_runtime_settings.core import invalidate_cache
from django_runtime_settings.models import Setting, SettingChange
from django_runtime_settings.registry import get_definitions
from django_runtime_settings.signals import setting_changed

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    invalidate_cache()


def test_default() -> None:
    assert config.LIMIAR == 0.7
    assert config.get("PESOS")["cidade"] == 0.25
    assert config.resolve("ATIVO").source == "default"


def test_default_is_copy() -> None:
    config.PESOS["cursos"] = 99
    assert config.PESOS["cursos"] == 1.0


def test_unknown_key() -> None:
    with pytest.raises(KeyError):
        config.get("NAO_EXISTE")
    with pytest.raises(AttributeError):
        config.NAO_EXISTE
    with pytest.raises(AttributeError):
        config._privado
    assert "LIMIAR" in dir(config)


def test_env_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_PESOS", '{"cursos": 2}')
    monkeypatch.setenv("MAX_SUGESTOES", "5")
    assert config.PESOS == {"cursos": 2}
    assert config.resolve("PESOS").source == "env"
    assert config.MAX_SUGESTOES == 5
    config.set("PESOS", {"cursos": 3})
    assert config.PESOS == {"cursos": 3}
    assert config.resolve("PESOS").source == "db"


def test_env_invalid_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_PESOS", '{"cursos": -1}')
    assert config.resolve("PESOS").source == "default"
    monkeypatch.setenv("MAX_SUGESTOES", "texto")
    assert config.MAX_SUGESTOES == 10


def test_set_and_history(django_user_model: Any) -> None:
    user = django_user_model.objects.create(username="kelson")
    config.set("LIMIAR", 0.5, user=user, reason="teste")
    assert config.LIMIAR == 0.5
    change = SettingChange.objects.get()
    assert (change.old_value, change.new_value, change.changed_by, change.reason) == (0.7, 0.5, user, "teste")
    assert Setting.objects.get(key="LIMIAR").updated_by == user
    config.set("LIMIAR", 0.6)
    assert config.history("LIMIAR").count() == 2
    assert config.history().first().old_value == 0.5


def test_set_validation() -> None:
    with pytest.raises(ValidationError):
        config.set("LIMIAR", 2)
    with pytest.raises(ValidationError):
        config.set("LIMIAR", "x")
    with pytest.raises(ValidationError):
        config.set("MAX_SUGESTOES", 0)
    with pytest.raises(ValidationError):
        config.set("PESOS", {"cursos": "alto"})
    with pytest.raises(ValidationError):
        config.set("MODO", "lento")
    with pytest.raises(ValidationError):
        config.set("ATIVO", 1)
    with pytest.raises(KeyError):
        config.set("NAO_EXISTE", 1)
    assert not SettingChange.objects.exists()


def test_reset() -> None:
    config.set("NOME", "Outro")
    item = config.reset("NOME", reason="volta")
    assert item.value == "Sabiá" and item.source == "default"
    change = config.history("NOME").first()
    assert change.action == "reset" and change.old_value == "Outro" and change.new_value == "Sabiá"
    config.reset("NOME")  # sem valor no banco: nada registrado
    assert config.history("NOME").count() == 2


def test_cache_one_query_then_invalidated() -> None:
    config.get("LIMIAR")
    with CaptureQueriesContext(connection) as ctx:
        config.get("LIMIAR")
        config.all()
    assert len(ctx.captured_queries) == 0
    Setting.objects.create(key="LIMIAR", value=0.1)  # escrita direta não invalida
    assert config.LIMIAR == 0.7
    config.set("LIMIAR", 0.2)
    assert config.LIMIAR == 0.2


@override_settings(RUNTIME_SETTINGS_CACHE={"timeout": 0})
def test_cache_disabled() -> None:
    Setting.objects.create(key="LIMIAR", value=0.1)
    assert config.LIMIAR == 0.1


def test_signal(django_capture_on_commit_callbacks: Any) -> None:
    received: list[dict[str, Any]] = []

    def handler(**kwargs: Any) -> None:
        received.append(kwargs)

    setting_changed.connect(handler)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            config.set("ATIVO", False)
    finally:
        setting_changed.disconnect(handler)
    assert received[0]["key"] == "ATIVO" and received[0]["new_value"] is False


def test_checks_ok() -> None:
    assert check_definitions() == []


@override_settings(RUNTIME_SETTINGS={"X": {"default": -1, "schema": {"type": "integer", "minimum": 0}}})
def test_checks_bad_default() -> None:
    assert [e.id for e in check_definitions()] == ["django_runtime_settings.E002"]


@pytest.mark.parametrize(
    "value",
    [[], {"X": 1}, {"X": {"default": 1, "foo": 1}}, {"X": {"default": 1, "type": complex}}],
)
def test_bad_declaration(value: Any) -> None:
    with override_settings(RUNTIME_SETTINGS=value):
        with pytest.raises(ImproperlyConfigured):
            get_definitions()
        assert [e.id for e in check_definitions()] == ["django_runtime_settings.E001"]


@override_settings(
    RUNTIME_SETTINGS={"X": {"default": None}, "Y": {"default": 1, "type": int, "schema": {"minimum": 0}}}
)
def test_inferred_schema() -> None:
    defs = get_definitions()
    assert defs["X"].schema is None
    assert defs["Y"].schema == {"minimum": 0, "type": "integer"}
