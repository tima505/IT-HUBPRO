"""Настройка описания API (OpenAPI) для ИИ-ассистентов."""


def drop_put(endpoints):
    """Убрать PUT: для изменений есть PATCH (частичное изменение) — ИИ меньше путается."""
    return [(path, regex, method, view) for path, regex, method, view in endpoints if method != 'PUT']
