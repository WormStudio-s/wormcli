"""
Опциональная интеграция с Ollama для LLM-запросов.
Требует запущенный сервер Ollama: https://ollama.ai
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Generator


OLLAMA_URL     = "http://localhost:11434"
DEFAULT_MODEL  = "llama3.2"
REQUEST_TIMEOUT = 30  # секунд


class OllamaError(Exception):
    """Ошибки при работе с Ollama."""


def is_ollama_available() -> bool:
    """Проверяет, запущен ли сервер Ollama."""
    try:
        req = urllib.request.Request(
            f"{OLLAMA_URL}/api/tags",
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


def list_models() -> list[str]:
    """Возвращает список доступных моделей в Ollama."""
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            return [m["name"] for m in data.get("models", [])]
    except (urllib.error.URLError, json.JSONDecodeError, KeyError):
        return []


def _build_system_prompt() -> str:
    return (
        "Ты — эксперт по командной строке Linux/macOS/Windows. "
        "Отвечай ТОЛЬКО командой или командами, без лишних пояснений. "
        "Если нужны пояснения — добавь их после команды через символ #. "
        "Не используй markdown. Не используй ``` блоки. "
        "Только чистый текст команды."
    )


def query_ollama(
    prompt: str,
    model: str = DEFAULT_MODEL,
    stream: bool = False,
) -> str:
    """
    Отправляет запрос к Ollama и возвращает ответ.

    Args:
        prompt: Вопрос пользователя на естественном языке.
        model:  Модель Ollama.
        stream: Стриминговый вывод (True) или ожидание полного ответа.

    Returns:
        Ответ модели в виде строки.

    Raises:
        OllamaError: При проблемах с подключением или API.
    """
    if not is_ollama_available():
        raise OllamaError(
            "Ollama не запущена. Запустите: ollama serve\n"
            "Установка: https://ollama.ai"
        )

    available = list_models()
    if available and model not in available:
        # Пробуем найти похожую модель
        base_name = model.split(":")[0]
        matching = [m for m in available if m.startswith(base_name)]
        if matching:
            model = matching[0]
        else:
            raise OllamaError(
                f"Модель '{model}' не найдена.\n"
                f"Доступные модели: {', '.join(available)}\n"
                f"Загрузить: ollama pull {model}"
            )

    payload = json.dumps({
        "model": model,
        "system": _build_system_prompt(),
        "prompt": prompt,
        "stream": stream,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            if stream:
                return _read_stream(resp)
            else:
                data = json.loads(resp.read().decode())
                return data.get("response", "").strip()
    except urllib.error.HTTPError as e:
        raise OllamaError(f"HTTP ошибка Ollama: {e.code} {e.reason}") from e
    except urllib.error.URLError as e:
        raise OllamaError(f"Ошибка подключения к Ollama: {e.reason}") from e
    except json.JSONDecodeError as e:
        raise OllamaError(f"Некорректный ответ от Ollama: {e}") from e


def _read_stream(resp) -> str:
    """Читает стриминговый ответ Ollama и выводит по мере поступления."""
    full_response = []
    try:
        for line in resp:
            if not line:
                continue
            try:
                chunk = json.loads(line.decode("utf-8"))
                token = chunk.get("response", "")
                if token:
                    print(token, end="", flush=True)
                    full_response.append(token)
                if chunk.get("done", False):
                    break
            except json.JSONDecodeError:
                continue
    finally:
        print()  # Новая строка после стрима
    return "".join(full_response).strip()
