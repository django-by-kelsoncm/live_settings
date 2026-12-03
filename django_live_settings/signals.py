from django.dispatch import Signal

#: Enviado após o commit de ``config.set()``/``config.reset()``.
#: Argumentos: ``key``, ``old_value``, ``new_value``, ``user``.
setting_changed = Signal()
