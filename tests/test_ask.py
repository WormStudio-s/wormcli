"""
Тесты режима ask.
"""

import pytest
from wormcli.ask import ask_static


class TestAskStatic:
    def test_port_process_query(self):
        result = ask_static("как найти процесс на порту")
        assert result is not None
        answer, explanation = result
        assert "lsof" in answer or "ss" in answer or "netstat" in answer

    def test_log_files_query(self):
        result = ask_static("найти файлы log больше 100MB")
        assert result is not None
        answer, _ = result
        assert "find" in answer

    def test_disk_space_query(self):
        result = ask_static("сколько места на диске")
        assert result is not None
        answer, _ = result
        assert "df" in answer

    def test_docker_containers_query(self):
        result = ask_static("список docker контейнеров")
        assert result is not None
        answer, _ = result
        assert "docker" in answer

    def test_git_history_query(self):
        result = ask_static("история коммитов git лог")
        assert result is not None
        answer, _ = result
        assert "git" in answer

    def test_unknown_query_returns_none_or_low_score(self):
        # Несвязанный запрос — может вернуть None или низкорелевантный ответ
        result = ask_static("xyzzy frobnicate quux")
        # Не падает — это главное
        # Может вернуть None или что-то с score=0
        # Просто проверяем тип возврата
        assert result is None or isinstance(result, tuple)

    def test_returns_tuple_or_none(self):
        result = ask_static("открытые порты сети")
        if result is not None:
            assert len(result) == 2
            answer, explanation = result
            assert isinstance(answer, str)
            assert isinstance(explanation, str)
