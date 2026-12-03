"""Validação por JSON Schema.

Usa a biblioteca ``jsonschema`` quando instalada (extra ``[jsonschema]``). Sem ela,
aplica um subconjunto próprio, suficiente para configurações: ``type``, ``enum``,
``const``, ``properties``, ``required``, ``additionalProperties``, ``items``,
``minItems``/``maxItems``, ``minimum``/``maximum``, ``exclusiveMinimum``/``exclusiveMaximum``,
``minLength``/``maxLength`` e ``pattern``.
"""

from __future__ import annotations

import re
from typing import Any

from django.core.exceptions import ValidationError

try:  # pragma: no cover - depende do ambiente
    import jsonschema as _jsonschema
except ImportError:  # pragma: no cover - depende do ambiente
    _jsonschema = None

_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list, tuple),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


def _is_type(value: Any, name: str) -> bool:
    if name not in _TYPES:
        raise ValueError(f"Tipo JSON Schema não suportado: {name!r}")
    if isinstance(value, bool) and name in ("integer", "number"):
        return False
    if name == "integer" and isinstance(value, float):
        return value.is_integer()
    return isinstance(value, _TYPES[name])


def _check(value: Any, schema: dict[str, Any], path: str, errors: list[str]) -> None:
    where = path or "valor"
    expected = schema.get("type")
    if expected is not None:
        names = expected if isinstance(expected, list) else [expected]
        if not any(_is_type(value, n) for n in names):
            errors.append(f"{where}: esperado tipo {' ou '.join(names)}, recebido {type(value).__name__}")
            return
    if "const" in schema and value != schema["const"]:
        errors.append(f"{where}: deve ser {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: deve ser um de {schema['enum']!r}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: mínimo {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: máximo {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{where}: deve ser maior que {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append(f"{where}: deve ser menor que {schema['exclusiveMaximum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{where}: mínimo de {schema['minLength']} caracteres")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{where}: máximo de {schema['maxLength']} caracteres")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: não casa com o padrão {schema['pattern']!r}")
    if isinstance(value, (list, tuple)):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{where}: mínimo de {schema['minItems']} itens")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{where}: máximo de {schema['maxItems']} itens")
        items = schema.get("items")
        if isinstance(items, dict):
            for i, item in enumerate(value):
                _check(item, items, f"{path}[{i}]", errors)
    if isinstance(value, dict):
        props: dict[str, Any] = schema.get("properties", {})
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{where}: falta a chave obrigatória {req!r}")
        extra = schema.get("additionalProperties", True)
        for k, v in value.items():
            sub = f"{path}.{k}" if path else str(k)
            if k in props:
                _check(v, props[k], sub, errors)
            elif extra is False:
                errors.append(f"{where}: chave não permitida {k!r}")
            elif isinstance(extra, dict):
                _check(v, extra, sub, errors)


def validate_schema(value: Any, schema: dict[str, Any], *, use_jsonschema: bool | None = None) -> None:
    """Valida ``value`` contra ``schema``; levanta ``ValidationError`` com todas as falhas."""
    if use_jsonschema is None:
        use_jsonschema = _jsonschema is not None
    if use_jsonschema and _jsonschema is not None:  # pragma: no cover - depende do ambiente
        validator = _jsonschema.Draft202012Validator(schema)
        msgs = [f"{'.'.join(map(str, e.absolute_path)) or 'valor'}: {e.message}" for e in validator.iter_errors(value)]
        if msgs:
            raise ValidationError(msgs)
        return
    errors: list[str] = []
    _check(value, schema, "", errors)
    if errors:
        raise ValidationError(errors)
