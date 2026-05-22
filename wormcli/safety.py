"""
Модуль безопасности WormCLI.
Проверяет команды на потенциально опасные паттерны
и запрашивает подтверждение или блокирует выполнение.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from enum import Enum, auto


class Severity(Enum):
    WARN  = auto()   # Спрашиваем подтверждение
    BLOCK = auto()   # Блокируем без вариантов


@dataclass(frozen=True)
class DangerPattern:
    pattern: re.Pattern[str]
    severity: Severity
    reason: str
    hint: str


# ─── Паттерны опасных команд ────────────────────────────────────────────────

_PATTERNS: list[DangerPattern] = [
    # Уничтожение файловой системы
    DangerPattern(
        pattern=re.compile(r"\brm\s+.*-[a-zA-Z]*r[a-zA-Z]*\s+/\s*$", re.IGNORECASE),
        severity=Severity.BLOCK,
        reason="Рекурсивное удаление корневой файловой системы",
        hint="Вы уверены, что хотите удалить ВСЁ? Это невозможно отменить.",
    ),
    DangerPattern(
        pattern=re.compile(r"\brm\s+-rf\s+[/~]\b", re.IGNORECASE),
        severity=Severity.BLOCK,
        reason="rm -rf на корне или домашней директории",
        hint="Эта команда удалит всё. Нет отмены.",
    ),
    # Перезапись дисков
    DangerPattern(
        pattern=re.compile(r"\bdd\b.*\bof=/dev/(s|h|v|xv|nv)d[a-z]\b", re.IGNORECASE),
        severity=Severity.BLOCK,
        reason="dd на блочное устройство (перезапись диска)",
        hint="Это полностью и необратимо уничтожит данные на диске.",
    ),
    DangerPattern(
        pattern=re.compile(r"\bdd\b.*\bof=/dev/zero\b", re.IGNORECASE),
        severity=Severity.WARN,
        reason="dd с of=/dev/zero",
        hint="Убедитесь, что это тестовая операция.",
    ),
    # Форк-бомба
    DangerPattern(
        pattern=re.compile(r":\(\)\s*\{.*:\|:.*\}", re.DOTALL),
        severity=Severity.BLOCK,
        reason="Форк-бомба обнаружена",
        hint="Эта команда исчерпает все ресурсы системы.",
    ),
    # mkfs — форматирование
    DangerPattern(
        pattern=re.compile(r"\bmkfs\b.*\b/dev/\w+", re.IGNORECASE),
        severity=Severity.BLOCK,
        reason="Форматирование устройства (mkfs)",
        hint="Форматирование уничтожит все данные на устройстве.",
    ),
    # Запись в /dev/sda напрямую
    DangerPattern(
        pattern=re.compile(r">\s*/dev/(s|h|v)d[a-z]\b"),
        severity=Severity.BLOCK,
        reason="Прямая запись в блочное устройство",
        hint="Это перезапишет данные на диске.",
    ),
    # chmod 777 рекурсивно на корне
    DangerPattern(
        pattern=re.compile(r"\bchmod\b.*(777|a\+rwx).*-R\s+/\s*$", re.IGNORECASE),
        severity=Severity.BLOCK,
        reason="chmod 777 -R / — критическое нарушение прав",
        hint="Это откроет все файлы системы для всех пользователей.",
    ),
    # sudo rm -rf без конкретного пути
    DangerPattern(
        pattern=re.compile(r"\bsudo\s+rm\s+-rf\s+[/*]", re.IGNORECASE),
        severity=Severity.WARN,
        reason="sudo rm -rf с широким путём",
        hint="Убедитесь в правильности целевой директории.",
    ),
    # curl | bash (выполнение произвольного кода из сети)
    DangerPattern(
        pattern=re.compile(r"\bcurl\b.*\|\s*(bash|sh|zsh|fish)\b", re.IGNORECASE),
        severity=Severity.WARN,
        reason="Выполнение скрипта из интернета",
        hint="Убедитесь, что источник надёжен. Лучше сначала просмотреть содержимое.",
    ),
    # wget | bash
    DangerPattern(
        pattern=re.compile(r"\bwget\b.*\|\s*(bash|sh|zsh|fish)\b", re.IGNORECASE),
        severity=Severity.WARN,
        reason="Выполнение скрипта из интернета через wget",
        hint="Скачайте и проверьте скрипт перед выполнением.",
    ),
    # Отключение firewall
    DangerPattern(
        pattern=re.compile(r"\b(ufw\s+disable|iptables\s+-F\s*$|systemctl\s+stop\s+firewall)", re.IGNORECASE),
        severity=Severity.WARN,
        reason="Отключение брандмауэра",
        hint="Это откроет систему для сетевых атак.",
    ),
    # Удаление ключевых системных директорий
    DangerPattern(
        pattern=re.compile(r"\brm\b.*(/boot|/etc|/sys|/proc|/bin|/sbin|/usr/bin)\b", re.IGNORECASE),
        severity=Severity.BLOCK,
        reason="Удаление системных директорий",
        hint="Это приведёт к неработоспособности системы.",
    ),
    # Перезапись /etc/passwd или /etc/shadow
    DangerPattern(
        pattern=re.compile(r">\s*/etc/(passwd|shadow|sudoers)"),
        severity=Severity.BLOCK,
        reason="Перезапись системных файлов аутентификации",
        hint="Это заблокирует доступ к системе.",
    ),
    # history -c (удаление истории — подозрительно в контексте)
    DangerPattern(
        pattern=re.compile(r"\bhistory\s+-[cw]\b", re.IGNORECASE),
        severity=Severity.WARN,
        reason="Очистка истории команд",
        hint="Вы уверены, что хотите очистить историю?",
    ),
]


# ─── Публичный API ──────────────────────────────────────────────────────────

def check_safety(cmd: str) -> tuple[bool, DangerPattern | None]:
    """
    Проверяет команду на безопасность.

    Returns:
        (True, None)            — команда безопасна.
        (False, pattern)        — найден опасный паттерн.
    """
    for pattern in _PATTERNS:
        if pattern.pattern.search(cmd):
            return False, pattern
    return True, None


def prompt_confirm(cmd: str, danger: DangerPattern) -> bool:
    """
    Показывает предупреждение и запрашивает подтверждение.

    Returns:
        True  — пользователь подтвердил.
        False — пользователь отказался или команда заблокирована.
    """
    red    = "\033[91m"
    yellow = "\033[93m"
    reset  = "\033[0m"
    bold   = "\033[1m"

    if danger.severity == Severity.BLOCK:
        print(f"\n{red}{bold}⛔ ЗАБЛОКИРОВАНО{reset}")
        print(f"{red}Причина: {danger.reason}{reset}")
        print(f"{yellow}Подсказка: {danger.hint}{reset}\n")
        return False

    # WARN — спрашиваем подтверждение
    print(f"\n{yellow}{bold}⚠️  ВНИМАНИЕ{reset}")
    print(f"{yellow}Причина: {danger.reason}{reset}")
    print(f"Команда: {bold}{cmd}{reset}")
    print(f"Подсказка: {danger.hint}")

    try:
        answer = input("\nВыполнить всё равно? (yes/NO): ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nОтменено.")
        return False

    return answer in ("yes", "y", "да")
