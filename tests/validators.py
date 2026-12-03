from django.core.exceptions import ValidationError


def positivo(value: object) -> None:
    if not isinstance(value, int) or value <= 0:
        raise ValidationError("deve ser inteiro positivo")
