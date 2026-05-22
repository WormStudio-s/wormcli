"""
Режим ask — ответы на вопросы о командах без их выполнения.
Используется статическая база знаний + опциональный LLM fallback.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class QAEntry:
    keywords: list[str]         # Ключевые слова для матчинга
    answer: str                 # Команда / ответ
    explanation: str            # Краткое пояснение


# ─── База знаний ────────────────────────────────────────────────────────────

_KNOWLEDGE_BASE: list[QAEntry] = [
    QAEntry(
        keywords=["процесс", "порт", "port", "process", "слушает", "listen"],
        answer="lsof -i :<PORT>",
        explanation="Показывает процессы, слушающие указанный порт. Пример: lsof -i :3000",
    ),
    QAEntry(
        keywords=["файл", "log", "больше", "размер", "size", "find", "найти"],
        answer="find / -name '*.log' -size +100M 2>/dev/null",
        explanation="Ищет .log файлы больше 100MB по всей файловой системе.",
    ),
    QAEntry(
        keywords=["место", "диск", "disk", "space", "df"],
        answer="df -h",
        explanation="Показывает использование дискового пространства в читаемом формате.",
    ),
    QAEntry(
        keywords=["процессы", "cpu", "память", "memory", "top", "нагрузка"],
        answer="htop",
        explanation="Интерактивный просмотр процессов. Если нет htop: top",
    ),
    QAEntry(
        keywords=["открытые", "порты", "ports", "сетевые", "connections", "соединения"],
        answer="ss -tulnp",
        explanation="Показывает все открытые TCP/UDP порты с процессами.",
    ),
    QAEntry(
        keywords=["сжать", "архив", "tar", "compress", "gz"],
        answer="tar -czf archive.tar.gz /path/to/dir",
        explanation="Создаёт gzip-архив. -c создать, -z gzip, -f имя файла.",
    ),
    QAEntry(
        keywords=["распаковать", "extract", "tar", "разархивировать"],
        answer="tar -xzf archive.tar.gz -C /destination",
        explanation="-x извлечь, -z gzip, -f файл, -C целевая директория.",
    ),
    QAEntry(
        keywords=["скопировать", "удалённо", "scp", "remote", "copy", "ssh"],
        answer="scp -r user@host:/remote/path /local/path",
        explanation="Копирует файлы по SSH. -r для директорий.",
    ),
    QAEntry(
        keywords=["синхронизировать", "rsync", "sync", "зеркало"],
        answer="rsync -avz --progress source/ user@host:/dest/",
        explanation="-a архивный режим, -v verbose, -z сжатие.",
    ),
    QAEntry(
        keywords=["пользователи", "залогинен", "кто", "who", "logged"],
        answer="who",
        explanation="Показывает залогиненных пользователей. Подробнее: w",
    ),
    QAEntry(
        keywords=["история", "команды", "history", "последние"],
        answer="history | tail -50",
        explanation="Последние 50 команд. Ctrl+R — поиск по истории.",
    ),
    QAEntry(
        keywords=["переменная", "окружение", "env", "environment", "export"],
        answer="printenv",
        explanation="Выводит все переменные окружения. Для одной: echo $VAR",
    ),
    QAEntry(
        keywords=["cron", "расписание", "задача", "schedule", "crontab"],
        answer="crontab -l",
        explanation="Список cron-задач текущего пользователя. -e для редактирования.",
    ),
    QAEntry(
        keywords=["память", "ram", "free", "memory", "оперативная"],
        answer="free -h",
        explanation="Использование RAM. -h в читаемом формате.",
    ),
    QAEntry(
        keywords=["права", "chmod", "permission", "доступ"],
        answer="chmod 644 file && chmod 755 dir",
        explanation="644 для файлов (rw-r--r--), 755 для директорий (rwxr-xr-x).",
    ),
    QAEntry(
        keywords=["владелец", "chown", "owner", "группа", "group"],
        answer="sudo chown user:group /path",
        explanation="Меняет владельца и группу. -R для рекурсии.",
    ),
    QAEntry(
        keywords=["алиас", "alias", "псевдоним", "сокращение"],
        answer="alias ll='ls -alh'",
        explanation="Создаёт псевдоним команды. Для постоянного: добавьте в ~/.bashrc",
    ),
    QAEntry(
        keywords=["фоновый", "background", "nohup", "daemon", "nohup"],
        answer="nohup command &",
        explanation="Запускает процесс в фоне, игнорируя HUP-сигнал.",
    ),
    QAEntry(
        keywords=["найти", "текст", "grep", "search", "строка", "содержимое"],
        answer="grep -r 'pattern' /path 2>/dev/null",
        explanation="-r рекурсивно, -i без учёта регистра, -n с номерами строк.",
    ),
    QAEntry(
        keywords=["docker", "контейнер", "запущенные", "список", "container"],
        answer="docker ps -a",
        explanation="Все контейнеры (-a включая остановленные).",
    ),
    QAEntry(
        keywords=["git", "лог", "log", "история", "коммиты", "commits"],
        answer="git log --oneline --graph --all",
        explanation="Красивый граф истории коммитов всех веток.",
    ),
    QAEntry(
        keywords=["git", "отменить", "undo", "reset", "последний", "коммит"],
        answer="git reset --soft HEAD~1",
        explanation="--soft сохраняет изменения в индексе. --hard удаляет изменения.",
    ),
    QAEntry(
        keywords=["сеть", "ip", "адрес", "интерфейс", "interface", "network"],
        answer="ip addr show",
        explanation="Современная замена ifconfig. ip -br addr для краткого вывода.",
    ),
    QAEntry(
        keywords=["ping", "доступность", "traceroute", "route", "маршрут"],
        answer="traceroute host",
        explanation="Трассировка маршрута. mtr host — интерактивная альтернатива.",
    ),
    QAEntry(
        keywords=["vim", "nano", "редактор", "edit", "открыть", "файл"],
        answer="nano /path/to/file",
        explanation="nano — проще для начинающих. vim — мощнее. :wq для выхода из vim.",
    ),
]


def _score(query: str, entry: QAEntry) -> int:
    """Подсчёт релевантности по совпадению ключевых слов."""
    query_lower = query.lower()
    # Токенизируем запрос
    query_tokens = set(re.findall(r"\w+", query_lower))
    score = 0
    for kw in entry.keywords:
        if kw.lower() in query_lower:
            score += 2   # Точное вхождение — больше очков
        elif kw.lower() in query_tokens:
            score += 1
    return score


def ask_static(query: str) -> tuple[str, str] | None:
    """
    Ищет ответ в статической базе знаний.

    Returns:
        (answer, explanation) или None если ничего не найдено.
    """
    scored = [(entry, _score(query, entry)) for entry in _KNOWLEDGE_BASE]
    scored.sort(key=lambda x: x[1], reverse=True)

    best_entry, best_score = scored[0]
    if best_score >= 1:
        return best_entry.answer, best_entry.explanation

    return None


def format_ask_response(answer: str, explanation: str, source: str = "база знаний") -> str:
    """Форматирует ответ для вывода в терминал."""
    cyan  = "\033[96m"
    green = "\033[92m"
    gray  = "\033[90m"
    reset = "\033[0m"
    bold  = "\033[1m"

    lines = [
        f"\n{green}{bold}Команда:{reset}",
        f"  {cyan}{answer}{reset}",
        f"\n{gray}Пояснение: {explanation}{reset}",
        f"{gray}Источник: {source}{reset}\n",
    ]
    return "\n".join(lines)
