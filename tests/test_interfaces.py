import json
from io import StringIO
from typing import Any

import pytest
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.test import Client, override_settings

from django_runtime_settings import config
from django_runtime_settings.core import invalidate_cache
from django_runtime_settings.forms import RuntimeSettingsForm

pytestmark = pytest.mark.django_db
API = "/api/settings/"


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    invalidate_cache()


@pytest.fixture
def admin_client_(django_user_model: Any) -> Client:
    user = django_user_model.objects.create_superuser("admin", "a@a.com", "x")
    c = Client()
    c.force_login(user)
    return c


def allow_all(request: Any, action: str) -> bool:
    return True


# --- REST ---


def test_rest_anonymous(client: Client) -> None:
    assert client.get(API).status_code == 401


def test_rest_staff_without_perm(client: Client, django_user_model: Any) -> None:
    user = django_user_model.objects.create_user("s", password="x", is_staff=True)
    client.force_login(user)
    assert client.get(API).status_code == 403
    user.user_permissions.add(Permission.objects.get(codename="view_setting"))
    client.force_login(django_user_model.objects.get(pk=user.pk))
    assert client.get(API).status_code == 200
    assert client.put(f"{API}LIMIAR/", {"value": 0.1}, content_type="application/json").status_code == 403


def test_rest_crud(admin_client_: Client) -> None:
    data = admin_client_.get(API).json()["results"]
    assert {d["key"] for d in data} >= {"PESOS", "LIMIAR"}
    r = admin_client_.put(f"{API}LIMIAR/", {"value": 0.3, "reason": "api"}, content_type="application/json")
    assert r.status_code == 200 and r.json()["value"] == 0.3 and r.json()["source"] == "db"
    assert admin_client_.get(f"{API}LIMIAR/").json()["value"] == 0.3
    hist = admin_client_.get(f"{API}LIMIAR/history/").json()
    assert hist["count"] == 1 and hist["results"][0]["changed_by"]["username"] == "admin"
    assert admin_client_.get(f"{API}history/?limit=x").json()["count"] == 1
    r = admin_client_.delete(f"{API}LIMIAR/?reason=volta")
    assert r.json()["value"] == 0.7


def test_rest_errors(admin_client_: Client) -> None:
    for method in ("get", "put", "delete"):
        assert getattr(admin_client_, method)(f"{API}NAO/").status_code == 404
    assert admin_client_.get(f"{API}NAO/history/").status_code == 404
    put = admin_client_.put
    assert put(f"{API}LIMIAR/", "{", content_type="application/json").status_code == 400
    assert put(f"{API}LIMIAR/", {"x": 1}, content_type="application/json").status_code == 400
    assert put(f"{API}LIMIAR/", {"value": 1, "reason": 1}, content_type="application/json").status_code == 400
    r = put(f"{API}LIMIAR/", {"value": 5}, content_type="application/json")
    assert r.status_code == 400 and r.json()["detail"]


@override_settings(RUNTIME_SETTINGS_PERMISSION="tests.test_interfaces.allow_all")
def test_rest_custom_permission(client: Client) -> None:
    r = client.put(f"{API}NOME/", json.dumps({"value": "X"}), content_type="application/json")
    assert r.status_code == 200
    assert config.history("NOME").first().changed_by is None


# --- formulário e admin ---


def test_form_fields() -> None:
    form = RuntimeSettingsForm()
    assert {"PESOS__cursos", "PESOS__cidade", "LIMIAR", "ATIVO", "MODO", "NOME", "LISTA"} <= set(form.fields)
    assert form.initial["PESOS__cidade"] == 0.25


def _form_data(**over: Any) -> dict[str, Any]:
    form = RuntimeSettingsForm()
    data: dict[str, Any] = {}
    for name, field in form.fields.items():
        value = form.initial.get(name)
        if isinstance(value, (list, dict)):
            value = json.dumps(value)
        if value is False:
            continue
        data[name] = "on" if value is True else value
    data.update(over)
    return data


def test_form_save(django_user_model: Any) -> None:
    form = RuntimeSettingsForm(_form_data(PESOS__cidade="0.5", MODO="preciso", LISTA='["z"]'))
    assert form.is_valid(), form.errors
    assert sorted(form.save(reason="form")) == ["LISTA", "MODO", "PESOS"]
    assert config.PESOS["cidade"] == 0.5 and config.MODO == "preciso" and config.LISTA == ["z"]


def test_form_invalid() -> None:
    form = RuntimeSettingsForm(_form_data(PESOS__cidade="-1", LISTA="[1]"))
    assert not form.is_valid()
    assert "PESOS__cursos" in form.errors or "PESOS__cidade" in form.errors
    assert "LISTA" in form.errors


def test_admin_page(admin_client_: Client) -> None:
    url = "/admin/django_runtime_settings/setting/"
    r = admin_client_.get(url)
    assert r.status_code == 200 and b"PESOS" in r.content
    r = admin_client_.post(url, _form_data(LIMIAR="0.4", _reason="admin"))
    assert r.status_code == 302 and config.LIMIAR == 0.4
    r = admin_client_.post(url, _form_data(), follow=True)
    assert b"Nenhuma" in r.content
    r = admin_client_.post(url, _form_data(LIMIAR="9"))
    assert r.status_code == 200 and config.LIMIAR == 0.4
    r = admin_client_.post(f"{url}LIMIAR/reset/")
    assert r.status_code == 302 and config.LIMIAR == 0.7
    admin_client_.post(f"{url}NAO/reset/")
    assert admin_client_.get(f"{url}LIMIAR/reset/").status_code == 403
    assert admin_client_.get("/admin/django_runtime_settings/settingchange/").status_code == 200


def test_admin_view_only(client: Client, django_user_model: Any) -> None:
    user = django_user_model.objects.create_user("v", password="x", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_setting"))
    client.force_login(user)
    url = "/admin/django_runtime_settings/setting/"
    r = client.get(url)
    assert r.status_code == 200 and b'name="_reason"' not in r.content
    client.post(url, _form_data(LIMIAR="0.1"))
    assert config.LIMIAR == 0.7
    other = django_user_model.objects.create_user("n", password="x", is_staff=True)
    client.force_login(other)
    assert client.get(url).status_code == 403


# --- comando ---


def run(*args: str) -> str:
    out = StringIO()
    call_command("runtime_settings", *args, stdout=out)
    return out.getvalue()


def test_command(django_user_model: Any) -> None:
    django_user_model.objects.create(username="kelson")
    assert "LIMIAR [default] = 0.7" in run("list")
    assert run("get", "MODO").strip() == '"rapido"'
    assert "0.2" in run("set", "LIMIAR", "0.2", "--user", "kelson", "--reason", "cli")
    assert "preciso" in run("set", "MODO", "preciso")
    assert "kelson" in run("history", "LIMIAR")
    assert "[default]" in run("reset", "LIMIAR")
    with pytest.raises(CommandError):
        run("get", "NAO")
    with pytest.raises(CommandError):
        run("set", "LIMIAR", "5")
    with pytest.raises(CommandError):
        run("set", "LIMIAR", "0.1", "--user", "ninguem")
