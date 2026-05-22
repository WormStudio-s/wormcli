"""
Точка входа WormCLI.
Обрабатывает аргументы командной строки и маршрутизирует запросы.
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .ask import ask_static, format_ask_response
from .cache import cache_stats, clear_cache, get_cached, set_cached
from .hook import detect_shell, generate_hook
from .llm import DEFAULT_MODEL, OllamaError, is_ollama_available, query_ollama
from .rules import apply_rules
from .safety import check_safety, prompt_confirm


# ─── Цвета ──────────────────────────────────────────────────────────────────

class C:
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    GRAY   = "\033[90m"
    BOLD   = "\033[1m"
    RESET  = "\033[0m"


def _colored(text: str, *codes: str) -> str:
    return "".join(codes) + text + C.RESET


# ─── Subcommand: fix (основной режим) ───────────────────────────────────────

def cmd_fix(args: argparse.Namespace) -> int:
    """Исправляет команду через rule-based движок."""
    cmd = args.command

    # Проверка безопасности
    is_safe, danger = check_safety(cmd)
    if not is_safe:
        allowed = prompt_confirm(cmd, danger)
        if not allowed:
            return 1

    # Применяем правила
    fixed, rule_name = apply_rules(cmd)

    if fixed is None:
        if args.quiet:
            sys.exit(1)
        print(_colored(f"Правило не найдено для: {cmd}", C.GRAY))
        return 1

    if args.quiet:
        print(fixed)
        return 0

    print(
        f"\n{C.GRAY}Оригинал: {cmd}{C.RESET}\n"
        f"{C.GREEN}{C.BOLD}Исправление:{C.RESET} "
        f"{C.CYAN}{fixed}{C.RESET}\n"
        f"{C.GRAY}Правило: {rule_name}{C.RESET}\n"
    )

    if args.exec:
        import subprocess
        print(_colored(f"Выполняю: {fixed}", C.YELLOW))
        result = subprocess.run(fixed, shell=True)
        return result.returncode

    return 0


# ─── Subcommand: ask ────────────────────────────────────────────────────────

def cmd_ask(args: argparse.Namespace) -> int:
    """Отвечает на вопрос о командах."""
    query = args.query

    result = ask_static(query)
    if result:
        answer, explanation = result
        print(format_ask_response(answer, explanation, source="база знаний"))
        return 0

    # Fallback на Ollama если доступна
    if is_ollama_available():
        print(_colored("База знаний не знает — спрашиваю Ollama...", C.GRAY))
        try:
            model = getattr(args, "model", DEFAULT_MODEL)
            cached = get_cached(query, model)
            if cached:
                print(format_ask_response(cached, "", source=f"Ollama ({model}, кэш)"))
                return 0

            response = query_ollama(query, model=model)
            set_cached(query, model, response)
            print(format_ask_response(response, "", source=f"Ollama ({model})"))
            return 0
        except OllamaError as e:
            print(_colored(f"Ошибка Ollama: {e}", C.RED))
            return 1

    print(_colored(
        "Не знаю ответа. Попробуйте: wormcli --ollama 'ваш вопрос'",
        C.YELLOW
    ))
    return 1


# ─── Subcommand: hook ───────────────────────────────────────────────────────

def cmd_hook(args: argparse.Namespace) -> int:
    """Генерирует shell hook."""
    shell = args.shell or detect_shell()
    try:
        hook_code = generate_hook(shell)
        print(hook_code)
        return 0
    except ValueError as e:
        print(_colored(str(e), C.RED), file=sys.stderr)
        return 1


# ─── Subcommand: ollama ─────────────────────────────────────────────────────

def cmd_ollama(args: argparse.Namespace) -> int:
    """Запрос к Ollama с кэшированием."""
    query = args.query

    if not is_ollama_available():
        print(_colored(
            "Ollama не запущена.\n"
            "  Установка: https://ollama.ai\n"
            "  Запуск:    ollama serve",
            C.RED
        ))
        return 1

    model = args.model or DEFAULT_MODEL
    cached = get_cached(query, model)

    if cached:
        print(_colored(f"[кэш] {model}", C.GRAY))
        print(format_ask_response(cached, "", source=f"Ollama ({model}, кэш)"))
        return 0

    print(_colored(f"Запрашиваю {model}...", C.GRAY))
    try:
        response = query_ollama(query, model=model, stream=args.stream)
        set_cached(query, model, response)
        if not args.stream:
            print(format_ask_response(response, "", source=f"Ollama ({model})"))
        return 0
    except OllamaError as e:
        print(_colored(f"Ошибка: {e}", C.RED))
        return 1


# ─── Subcommand: cache ──────────────────────────────────────────────────────

def cmd_cache(args: argparse.Namespace) -> int:
    """Управление кэшем."""
    if args.clear:
        count = clear_cache()
        print(_colored(f"Кэш очищен. Удалено записей: {count}", C.GREEN))
        return 0

    stats = cache_stats()
    print(
        f"\n{C.BOLD}Статистика кэша:{C.RESET}\n"
        f"  В памяти:  {stats['memory_entries']} записей\n"
        f"  На диске:  {stats['file_entries']} записей\n"
        f"  TTL:       {stats['ttl_seconds']} секунд\n"
    )
    return 0


# ─── Subcommand: rules ──────────────────────────────────────────────────────

def cmd_rules(args: argparse.Namespace) -> int:
    """Показывает список всех правил."""
    from .rules import RULES

    print(f"\n{C.BOLD}Правила WormCLI ({len(RULES)} шт.):{C.RESET}\n")
    for i, rule in enumerate(RULES, 1):
        print(
            f"  {C.CYAN}{i:2d}.{C.RESET} "
            f"{C.BOLD}{rule.name:<20}{C.RESET} "
            f"{C.GRAY}{rule.description}{C.RESET}"
        )
    print()
    return 0


# ─── Построение парсера ─────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wormcli",
        description="WormCLI — умный ассистент для командной строки",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  wormcli "apt install python3"          Исправить команду
  wormcli ask "найти файлы .log >100MB" Задать вопрос
  wormcli hook                           Сгенерировать shell hook
  wormcli hook --shell zsh               Hook для zsh
  wormcli --ollama "порт 3000"          Запрос к Ollama
  wormcli cache --clear                  Очистить кэш
  wormcli rules                          Список всех правил
        """,
    )

    parser.add_argument(
        "--version", action="version",
        version=f"WormCLI {__version__}"
    )

    subparsers = parser.add_subparsers(dest="subcommand")

    # ── fix (default, если передан аргумент без subcommand) ──
    fix_parser = subparsers.add_parser("fix", help="Исправить команду")
    fix_parser.add_argument("command", help="Команда для исправления")
    fix_parser.add_argument("-q", "--quiet", action="store_true",
                            help="Вывести только исправленную команду")
    fix_parser.add_argument("-x", "--exec", action="store_true",
                            help="Выполнить исправленную команду")

    # ── ask ──
    ask_parser = subparsers.add_parser("ask", help="Задать вопрос о командах")
    ask_parser.add_argument("query", help="Вопрос на естественном языке")
    ask_parser.add_argument("--model", default=DEFAULT_MODEL,
                            help=f"Модель Ollama (по умолчанию: {DEFAULT_MODEL})")

    # ── hook ──
    hook_parser = subparsers.add_parser("hook", help="Сгенерировать shell hook")
    hook_parser.add_argument("--shell", choices=["bash", "zsh", "fish"],
                             help="Целевой shell (по умолчанию: автоопределение)")

    # ── ollama (shortcut) ──
    ollama_parser = subparsers.add_parser("ollama", help="Запрос к Ollama")
    ollama_parser.add_argument("query", help="Запрос на естественном языке")
    ollama_parser.add_argument("--model", default=DEFAULT_MODEL,
                               help=f"Модель Ollama (по умолчанию: {DEFAULT_MODEL})")
    ollama_parser.add_argument("--stream", action="store_true",
                               help="Стриминговый вывод")

    # ── cache ──
    cache_parser = subparsers.add_parser("cache", help="Управление кэшем")
    cache_parser.add_argument("--clear", action="store_true",
                              help="Очистить кэш")

    # ── rules ──
    subparsers.add_parser("rules", help="Список всех правил")

    return parser


# ─── Точка входа ────────────────────────────────────────────────────────────

def main() -> int:
    parser = build_parser()

    # Если первый аргумент не является subcommand — считаем его командой для fix
    if len(sys.argv) > 1 and sys.argv[1] not in (
        "fix", "ask", "hook", "ollama", "cache", "rules",
        "--version", "-h", "--help",
    ):
        # Режим --ollama как флаг
        if sys.argv[1] == "--ollama":
            if len(sys.argv) < 3:
                print(_colored("Укажите запрос после --ollama", C.RED), file=sys.stderr)
                return 1
            # Эмулируем subcommand ollama
            sys.argv = [sys.argv[0], "ollama"] + sys.argv[2:]
        else:
            # Режим fix без явного subcommand
            sys.argv = [sys.argv[0], "fix"] + sys.argv[1:]

    args = parser.parse_args()

    if args.subcommand is None:
        parser.print_help()
        return 0

    dispatch = {
        "fix":    cmd_fix,
        "ask":    cmd_ask,
        "hook":   cmd_hook,
        "ollama": cmd_ollama,
        "cache":  cmd_cache,
        "rules":  cmd_rules,
    }

    handler = dispatch.get(args.subcommand)
    if handler is None:
        parser.print_help()
        return 1

    try:
        return handler(args)
    except KeyboardInterrupt:
        print("\nПрервано.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
