"""
Тесты модуля кэширования.
"""

import time
import pytest
from wormcli import cache as cache_module


@pytest.fixture(autouse=True)
def reset_memory_cache():
    """Очищаем memory cache перед каждым тестом."""
    cache_module._memory_cache.clear()
    yield
    cache_module._memory_cache.clear()


class TestMemoryCache:
    def test_set_and_get(self):
        cache_module.set_cached("test prompt", "llama3", "test response")
        result = cache_module.get_cached("test prompt", "llama3")
        assert result == "test response"

    def test_different_models_separate(self):
        cache_module.set_cached("prompt", "llama3", "response_a")
        cache_module.set_cached("prompt", "mistral", "response_b")

        assert cache_module.get_cached("prompt", "llama3") == "response_a"
        assert cache_module.get_cached("prompt", "mistral") == "response_b"

    def test_different_prompts_separate(self):
        cache_module.set_cached("prompt_a", "llama3", "response_a")
        cache_module.set_cached("prompt_b", "llama3", "response_b")

        assert cache_module.get_cached("prompt_a", "llama3") == "response_a"
        assert cache_module.get_cached("prompt_b", "llama3") == "response_b"

    def test_cache_miss_returns_none(self):
        result = cache_module.get_cached("nonexistent", "model")
        assert result is None

    def test_expired_entry_returns_none(self):
        """Симулируем истечение TTL."""
        prompt, model = "expire test", "llama3"
        cache_module.set_cached(prompt, model, "response")

        # Вручную устаревляем запись
        key = cache_module._make_key(prompt, model)
        old_ts = time.time() - cache_module._TTL_SECONDS - 1
        cache_module._memory_cache[key] = ("response", old_ts)

        result = cache_module.get_cached(prompt, model)
        assert result is None

    def test_clear_cache(self):
        cache_module.set_cached("p1", "m1", "r1")
        cache_module.set_cached("p2", "m1", "r2")

        count = cache_module.clear_cache()
        assert count >= 2

        assert cache_module.get_cached("p1", "m1") is None
        assert cache_module.get_cached("p2", "m1") is None

    def test_cache_stats(self):
        cache_module.set_cached("stat_test", "llama3", "value")
        stats = cache_module.cache_stats()

        assert "memory_entries" in stats
        assert "file_entries" in stats
        assert "ttl_seconds" in stats
        assert stats["memory_entries"] >= 1
        assert stats["ttl_seconds"] == cache_module._TTL_SECONDS
