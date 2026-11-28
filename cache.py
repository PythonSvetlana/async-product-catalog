import time
from typing import Any

# Хранилище: {ключ: (время_истечения, значение)}
_query_cache: dict[str, tuple[float, Any]] = {}
TTL_SECONDS = 300  # 5 минут


def get_cached(key: str) -> Any:
    item = _query_cache.get(key)
    if item is None:
        return None
    expires_at, value = item
    if time.monotonic() > expires_at:
        _query_cache.pop(key, None)
        return None
    return value


def set_cached(key: str, value: Any) -> None:
    _query_cache[key] = (time.monotonic() + TTL_SECONDS, value)


def invalidate_cache() -> None:
    """Очищает кэш при обновлении данных в БД."""
    _query_cache.clear()
