# Uso

```python
from django_runtime_settings import config

config.IA_LIMIAR                 # atributo
config.get("IA_LIMIAR")          # equivalente
item = config.resolve("IA_LIMIAR")
item.value, item.source, item.default   # source: "db", "env" ou "default"
config.all()                     # lista de ResolvedSetting

config.set("IA_LIMIAR", 0.8, user=request.user, reason="ajuste")  # valida; levanta ValidationError
config.reset("IA_LIMIAR", user=request.user)                       # remove do banco
config.history("IA_LIMIAR")      # QuerySet de SettingChange (mais recente primeiro)
```

Chave não declarada: `KeyError` em `get`/`set`/`reset`; `AttributeError` no acesso por atributo.

## Sinal

```python
from django_runtime_settings.signals import setting_changed

def on_change(sender, key, old_value, new_value, user, **kwargs): ...
setting_changed.connect(on_change)
```

Enviado após o commit da transação.

## Modelos

1. `Setting`: `key`, `value` (JSON), `updated_at`, `updated_by`. Só existe linha para valores sobrescritos.
2. `SettingChange`: `key`, `action` (`set`/`reset`), `old_value`, `new_value`, `changed_at`, `changed_by`, `reason`.

Escrever direto em `Setting` não invalida o cache nem grava histórico: use `config.set()`.
