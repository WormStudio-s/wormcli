"""
Генератор shell hook для WormCLI.
Интегрируется в bash/zsh — перехватывает ошибочные команды
и предлагает исправление.
"""

from __future__ import annotations


_BASH_HOOK = '''\
# WormCLI shell hook (bash)
# Добавлен: eval "$(wormcli hook)"

__wormcli_command_not_found_handler() {
    local cmd="$1"
    local fixed

    # Получаем исправление от wormcli
    fixed="$(wormcli "$cmd" 2>/dev/null)"

    if [ -n "$fixed" ] && [ "$fixed" != "$cmd" ]; then
        printf "\\033[93mwormcli: возможно, вы имели в виду:\\033[0m\\n"
        printf "  \\033[96m%s\\033[0m\\n" "$fixed"
        printf "Выполнить? (yes/NO): "
        read -r answer </dev/tty
        if [ "$answer" = "yes" ] || [ "$answer" = "y" ] || [ "$answer" = "да" ]; then
            eval "$fixed"
            return 0
        fi
    else
        # Стандартный обработчик если нет исправления
        if type command_not_found_handle &>/dev/null; then
            command_not_found_handle "$@"
        else
            printf "bash: %s: команда не найдена\\n" "$cmd" >&2
        fi
    fi
    return 127
}

command_not_found_handle() {
    __wormcli_command_not_found_handler "$@"
}

# PROMPT_COMMAND hook — проверяет последнюю команду после выполнения
__wormcli_precmd() {
    local exit_code=$?
    if [ $exit_code -ne 0 ]; then
        local last_cmd
        last_cmd="$(fc -ln -1 2>/dev/null | sed 's/^[[:space:]]*//')"
        if [ -n "$last_cmd" ]; then
            local fixed
            fixed="$(wormcli "$last_cmd" 2>/dev/null)"
            if [ -n "$fixed" ] && [ "$fixed" != "$last_cmd" ]; then
                printf "\\033[93mwormcli:\\033[0m Команда завершилась с ошибкой. Исправление:\\n"
                printf "  \\033[96m%s\\033[0m\\n" "$fixed"
            fi
        fi
    fi
}

# Регистрируем PROMPT_COMMAND (не перезаписываем существующий)
if [[ "$PROMPT_COMMAND" != *"__wormcli_precmd"* ]]; then
    PROMPT_COMMAND="__wormcli_precmd${PROMPT_COMMAND:+; $PROMPT_COMMAND}"
fi
'''

_ZSH_HOOK = '''\
# WormCLI shell hook (zsh)
# Добавлен: eval "$(wormcli hook)"

__wormcli_command_not_found_handler() {
    local cmd="$1"
    local fixed

    fixed="$(wormcli "$cmd" 2>/dev/null)"

    if [[ -n "$fixed" && "$fixed" != "$cmd" ]]; then
        print -P "%F{yellow}wormcli: возможно, вы имели в виду:%f"
        print -P "  %F{cyan}${fixed}%f"
        printf "Выполнить? (yes/NO): "
        read -r answer </dev/tty
        if [[ "$answer" == "yes" || "$answer" == "y" || "$answer" == "да" ]]; then
            eval "$fixed"
            return 0
        fi
    else
        if (( $+functions[_command_not_found_handler_orig] )); then
            _command_not_found_handler_orig "$@"
        else
            printf "zsh: command not found: %s\\n" "$cmd" >&2
        fi
    fi
    return 127
}

# Сохраняем оригинальный обработчик если есть
if (( $+functions[command_not_found_handler] )); then
    functions[_command_not_found_handler_orig]="${functions[command_not_found_handler]}"
fi

command_not_found_handler() {
    __wormcli_command_not_found_handler "$@"
}

# precmd hook — проверяет ошибки после выполнения
__wormcli_precmd() {
    local exit_code=$?
    if [[ $exit_code -ne 0 ]]; then
        local last_cmd
        last_cmd="$(fc -ln -1 2>/dev/null | sed 's/^[[:space:]]*//')"
        if [[ -n "$last_cmd" ]]; then
            local fixed
            fixed="$(wormcli "$last_cmd" 2>/dev/null)"
            if [[ -n "$fixed" && "$fixed" != "$last_cmd" ]]; then
                print -P "%F{yellow}wormcli:%f Команда завершилась с ошибкой. Исправление:"
                print -P "  %F{cyan}${fixed}%f"
            fi
        fi
    fi
}

autoload -Uz add-zsh-hook
add-zsh-hook precmd __wormcli_precmd
'''

_FISH_HOOK = '''\
# WormCLI hook for fish
# Добавить в ~/.config/fish/functions/fish_command_not_found.fish

function fish_command_not_found
    set cmd (string join " " $argv)
    set fixed (wormcli "$cmd" 2>/dev/null)

    if test -n "$fixed" -a "$fixed" != "$cmd"
        set_color yellow
        echo "wormcli: возможно, вы имели в виду:"
        set_color cyan
        echo "  $fixed"
        set_color normal
        read -P "Выполнить? (yes/NO): " answer
        if test "$answer" = "yes" -o "$answer" = "y"
            eval $fixed
            return 0
        end
    else
        echo "fish: Unknown command: $cmd"
    end
    return 127
end
'''


def generate_hook(shell: str = "bash") -> str:
    """
    Генерирует hook для указанного shell.

    Args:
        shell: "bash", "zsh" или "fish".

    Returns:
        Строка с shell-кодом для eval.

    Raises:
        ValueError: Для неподдерживаемых shell.
    """
    shells = {
        "bash": _BASH_HOOK,
        "zsh":  _ZSH_HOOK,
        "fish": _FISH_HOOK,
    }

    shell = shell.lower().strip()
    if shell not in shells:
        raise ValueError(
            f"Неподдерживаемый shell: '{shell}'. "
            f"Поддерживаются: {', '.join(shells)}"
        )

    return shells[shell]


def detect_shell() -> str:
    """Определяет текущий shell пользователя."""
    import os
    import pathlib

    shell_path = os.environ.get("SHELL", "")
    if shell_path:
        name = pathlib.Path(shell_path).name.lower()
        if name in ("bash", "zsh", "fish"):
            return name

    return "bash"  # Fallback
