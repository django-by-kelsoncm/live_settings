from typing import Any

import pytest
from django.core.exceptions import ValidationError

from django_runtime_settings.schema import validate_schema

OK: list[tuple[Any, dict[str, Any]]] = [
    (1, {"type": "integer"}),
    (1.0, {"type": "integer"}),
    (1, {"type": "number"}),
    (None, {"type": ["string", "null"]}),
    ("a", {"const": "a"}),
    ([1, 2], {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 2}),
    ({"a": 1}, {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"]}),
    ("abc", {"type": "string", "minLength": 1, "maxLength": 3, "pattern": "^a"}),
    (5, {"exclusiveMinimum": 4, "exclusiveMaximum": 6}),
]

BAD: list[tuple[Any, dict[str, Any]]] = [
    (True, {"type": "integer"}),
    (True, {"type": "number"}),
    (1.5, {"type": "integer"}),
    ("b", {"const": "a"}),
    ("c", {"enum": ["a"]}),
    (0, {"minimum": 1}),
    (2, {"maximum": 1}),
    (4, {"exclusiveMinimum": 4}),
    (6, {"exclusiveMaximum": 6}),
    ("", {"minLength": 1}),
    ("abcd", {"maxLength": 3}),
    ("b", {"pattern": "^a"}),
    ([], {"minItems": 1}),
    ([1, 2], {"maxItems": 1}),
    (["x"], {"items": {"type": "integer"}}),
    ({}, {"required": ["a"]}),
    ({"b": 1}, {"additionalProperties": False}),
    ({"b": "x"}, {"additionalProperties": {"type": "integer"}}),
    ({"a": "x"}, {"properties": {"a": {"type": "integer"}}}),
]


@pytest.mark.parametrize("value,schema", OK)
def test_ok(value: Any, schema: dict[str, Any]) -> None:
    validate_schema(value, schema, use_jsonschema=False)


@pytest.mark.parametrize("value,schema", BAD)
def test_bad(value: Any, schema: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        validate_schema(value, schema, use_jsonschema=False)


def test_unknown_type() -> None:
    with pytest.raises(ValueError):
        validate_schema(1, {"type": "decimal"}, use_jsonschema=False)


def test_all_errors_reported() -> None:
    with pytest.raises(ValidationError) as exc:
        validate_schema({"a": -1, "b": -2}, {"additionalProperties": {"minimum": 0}}, use_jsonschema=False)
    assert len(exc.value.messages) == 2
