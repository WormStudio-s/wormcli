"""
Кэш для LLM-запросов.
TTL: 5 минут. Хранится в памяти процесса + опциональный файловый кэш.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path


_TTL_SECONDS = 300   # 5 минут
_CACHE_DIR   = Path.home() / ".cache" / "wormcli"
_CACHE_FILE  = _CACHE_DIR / "llm_cache.json"

# In-memory кэш (быстрее файлового)
_memory_cache: dict[str, tuple[str, float]] = {}


def _make_key(prompt: str, model: str) -> str:
    """Создаёт детерминированный ключ кэша."""
    raw = f"{model}:{prompt}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _load_file_cache() -> dict[str, tuple[str, float]]:
    """Загружает кэш из файла."""
    if not _CACHE_FILE.exists():
        return {}
    try:
        with open(_CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # data: {key: [response, timestamp]}
        return {k: (v[0], v[1]) for k, v in data.items()}
    except (json.JSONDecodeError, KeyError, ValueError, OSError):
        return {}


def _save_file_cache(cache: dict[str, tuple[str, float]]) -> None:
    """Сохраняет кэш в файл."""
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with open(_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({k: list(v) for k, v in cache.items()}, f, ensure_ascii=False)
    except OSError:
        pass  # Файловый кэш опционален — молча игнорируем ошибки


def get_cached(prompt: str, model: str) -> str | None:
    """
    Возвращает кэшированный ответ или None.
    Проверяет memory → file cache.
    """
    key = _make_key(prompt, model)
    now = time.time()

    # Memory cache
    if key in _memory_cache:
        response, ts = _memory_cache[key]
        if now - ts < _TTL_SECONDS:
            return response
        del _memory_cache[key]

    # File cache
    file_cache = _load_file_cache()
    if key in file_cache:
        response, ts = file_cache[key]
        if now - ts < _TTL_SECONDS:
            _memory_cache[key] = (response, ts)  # Прогреваем memory
            return response

    return None


def set_cached(prompt: str, model: str, response: str) -> None:
    """Сохраняет ответ в кэш (memory + file)."""
    key = _make_key(prompt, model)
    now = time.time()

    _memory_cache[key] = (response, now)

    file_cache = _load_file_cache()
    # Чистим устаревшие записи перед сохранением
    file_cache = {
        k: v for k, v in file_cache.items()
        if now - v[1] < _TTL_SECONDS
    }
    file_cache[key] = (response, now)
    _save_file_cache(file_cache)


def clear_cache() -> int:
    """Очищает весь кэш. Возвращает количество удалённых записей."""
    global _memory_cache
    count = len(_memory_cache)
    _memory_cache = {}

    if _CACHE_FILE.exists():
        try:
            with open(_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            count += len(data)
        except (json.JSONDecodeError, OSError):
            pass
        try:
            _CACHE_FILE.unlink()
        except OSError:
            pass

    return count


def cache_stats() -> dict[str, int]:
    """Статистика кэша."""
    now = time.time()
    memory_valid = sum(
        1 for _, ts in _memory_cache.values() if now - ts < _TTL_SECONDS
    )
    file_cache = _load_file_cache()
    file_valid = sum(
        1 for _, ts in file_cache.values() if now - ts < _TTL_SECONDS
    )
    return {
        "memory_entries": memory_valid,
        "file_entries": file_valid,
        "ttl_seconds": _TTL_SECONDS,
    }
