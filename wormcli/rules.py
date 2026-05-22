"""
Rule-based движок WormCLI.
Каждое правило — функция: str -> str | None.
None означает «правило не применимо».
Правила применяются последовательно; первое совпадение побеждает.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Rule:
    name: str
    description: str
    apply: Callable[[str], str | None]


# ─── Вспомогательные функции ───────────────────────────────────────────────

def _starts(cmd: str, *prefixes: str) -> bool:
    """Проверяет, начинается ли команда с одного из префиксов."""
    cmd_lower = cmd.strip().lower()
    return any(cmd_lower.startswith(p.lower()) for p in prefixes)


def _has_token(cmd: str, token: str) -> bool:
    """Проверяет наличие конкретного токена в команде."""
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        tokens = cmd.split()
    return token in tokens


def _replace_first_token(cmd: str, old: str, new: str) -> str:
    """Заменяет первое вхождение токена."""
    parts = cmd.split()
    result = []
    replaced = False
    for part in parts:
        if part == old and not replaced:
            result.append(new)
            replaced = True
        else:
            result.append(part)
    return " ".join(result)


# ─── Правила ───────────────────────────────────────────────────────────────

def _rule_apt_sudo(cmd: str) -> str | None:
    """apt install/remove/upgrade без sudo → добавить sudo."""
    if re.match(r"^apt\s+(install|remove|update|upgrade|autoremove|purge)\b", cmd.strip()):
        return f"sudo {cmd.strip()}"
    return None


def _rule_apt_get_sudo(cmd: str) -> str | None:
    """apt-get без sudo → добавить sudo."""
    if re.match(r"^apt-get\s+\w+", cmd.strip()):
        return f"sudo {cmd.strip()}"
    return None


def _rule_pip_module(cmd: str) -> str | None:
    """pip install → python -m pip install (безопаснее в venv)."""
    if re.match(r"^pip\s+", cmd.strip()):
        return re.sub(r"^pip\b", "python -m pip", cmd.strip())
    return None


def _rule_pip3_module(cmd: str) -> str | None:
    """pip3 install → python3 -m pip install."""
    if re.match(r"^pip3\s+", cmd.strip()):
        return re.sub(r"^pip3\b", "python3 -m pip", cmd.strip())
    return None


def _rule_python_to_python3(cmd: str) -> str | None:
    """python script.py → python3 script.py."""
    if re.match(r"^python\s+(?!-m\b|--version\b|-V\b|-c\b)", cmd.strip()):
        return re.sub(r"^python\b", "python3", cmd.strip())
    return None


def _rule_git_push_force(cmd: str) -> str | None:
    """git push --force → git push --force-with-lease."""
    if re.match(r"^git\s+push\b", cmd) and _has_token(cmd, "--force"):
        return re.sub(r"\s+--force\b(?!-with-lease)", " --force-with-lease", cmd)
    return None


def _rule_git_pull_rebase(cmd: str) -> str | None:
    """git pull → git pull --rebase (предпочтительнее merge)."""
    if re.match(r"^git\s+pull\s*$", cmd.strip()):
        return "git pull --rebase"
    return None


def _rule_npm_global(cmd: str) -> str | None:
    """npm install -g → npm install --global (явный флаг)."""
    if re.match(r"^npm\s+(install|i)\b", cmd) and _has_token(cmd, "-g"):
        return re.sub(r"\s+-g\b", " --global", cmd)
    return None


def _rule_docker_ps_filter(cmd: str) -> str | None:
    """docker ps -a --filter без значения → добавить status=exited."""
    match = re.match(r"^(docker\s+ps\s+.*--filter)\s*$", cmd.strip())
    if match:
        return f"{cmd.strip()} status=exited"
    return None


def _rule_docker_rm_volumes(cmd: str) -> str | None:
    """docker rm без -v → напомнить про тома."""
    if re.match(r"^docker\s+rm\b", cmd) and not _has_token(cmd, "-v"):
        return f"{cmd.strip()} -v"
    return None


def _rule_chmod_recursive(cmd: str) -> str | None:
    """chmod 777 -R / → слишком широкие права, ограничить."""
    if re.match(r"^chmod\s+777\s+-R\s+/?\s*$", cmd.strip()):
        return "chmod 755 -R ."
    return None


def _rule_curl_silent(cmd: str) -> str | None:
    """curl без -f → добавить --fail для корректного exit code."""
    if re.match(r"^curl\s+", cmd) and "--fail" not in cmd and "-f" not in cmd.split():
        return f"{cmd.strip()} --fail"
    return None


def _rule_wget_continue(cmd: str) -> str | None:
    """wget без -c → добавить --continue для возобновляемой загрузки."""
    if re.match(r"^wget\s+", cmd) and "--continue" not in cmd and "-c" not in cmd.split():
        return re.sub(r"^wget\b", "wget --continue", cmd.strip())
    return None


def _rule_ssh_no_strict(cmd: str) -> str | None:
    """ssh -o StrictHostKeyChecking=no → предупредить, предложить known_hosts."""
    if "StrictHostKeyChecking=no" in cmd:
        return re.sub(
            r"-o\s+StrictHostKeyChecking=no",
            "-o StrictHostKeyChecking=accept-new",
            cmd
        )
    return None


def _rule_make_jobs(cmd: str) -> str | None:
    """make без -j → добавить -j$(nproc) для параллельной сборки."""
    if re.match(r"^make\s*$", cmd.strip()) or re.match(r"^make\s+\w+", cmd.strip()):
        if "-j" not in cmd:
            return re.sub(r"^make\b", "make -j$(nproc)", cmd.strip())
    return None


def _rule_find_permissions(cmd: str) -> str | None:
    """find / без 2>/dev/null → перенаправить ошибки."""
    if re.match(r"^find\s+/", cmd) and "2>/dev/null" not in cmd and "2> /dev/null" not in cmd:
        return f"{cmd.strip()} 2>/dev/null"
    return None


def _rule_tar_extract(cmd: str) -> str | None:
    """tar xvf без явного -C → напомнить про целевую директорию."""
    if re.match(r"^tar\s+.*x.*f\s+\S+\.tar", cmd) and "-C" not in cmd:
        return f"{cmd.strip()} -C ."
    return None


def _rule_systemctl_sudo(cmd: str) -> str | None:
    """systemctl start/stop/restart без sudo → добавить sudo."""
    if re.match(r"^systemctl\s+(start|stop|restart|enable|disable|reload)\b", cmd.strip()):
        return f"sudo {cmd.strip()}"
    return None


def _rule_service_sudo(cmd: str) -> str | None:
    """service X start/stop без sudo → добавить sudo."""
    if re.match(r"^service\s+\w+\s+(start|stop|restart|status)\b", cmd.strip()):
        return f"sudo {cmd.strip()}"
    return None


def _rule_ifconfig_deprecated(cmd: str) -> str | None:
    """ifconfig → ip addr (ifconfig устарел)."""
    if re.match(r"^ifconfig\b", cmd.strip()):
        return re.sub(r"^ifconfig\b", "ip addr", cmd.strip()).strip() or "ip addr show"
    return None


def _rule_netstat_deprecated(cmd: str) -> str | None:
    """netstat → ss (netstat устарел)."""
    if re.match(r"^netstat\b", cmd.strip()):
        return re.sub(r"^netstat\b", "ss", cmd.strip())
    return None


def _rule_ping_count(cmd: str) -> str | None:
    """ping без -c → добавить -c 4 (иначе бесконечный пинг)."""
    if re.match(r"^ping\s+", cmd) and "-c" not in cmd:
        return re.sub(r"^ping\b", "ping -c 4", cmd.strip())
    return None


def _rule_df_human(cmd: str) -> str | None:
    """df без -h → добавить -h (читаемый формат)."""
    if re.match(r"^df\s*$", cmd.strip()) or (
        re.match(r"^df\b", cmd) and "-h" not in cmd
    ):
        return re.sub(r"^df\b", "df -h", cmd.strip())
    return None


def _rule_du_human(cmd: str) -> str | None:
    """du без -h → добавить -h."""
    if re.match(r"^du\b", cmd) and "-h" not in cmd:
        return re.sub(r"^du\b", "du -h", cmd.strip())
    return None


def _rule_ps_full(cmd: str) -> str | None:
    """ps без aux → добавить aux."""
    if re.match(r"^ps\s*$", cmd.strip()):
        return "ps aux"
    return None


def _rule_kill_graceful(cmd: str) -> str | None:
    """kill -9 → kill -15 (SIGTERM вместо SIGKILL)."""
    if re.match(r"^kill\s+-9\b", cmd.strip()):
        return re.sub(r"\b-9\b", "-15", cmd.strip(), count=1)
    return None


def _rule_rsync_progress(cmd: str) -> str | None:
    """rsync без --progress → добавить прогресс."""
    if re.match(r"^rsync\b", cmd) and "--progress" not in cmd:
        return re.sub(r"^rsync\b", "rsync --progress", cmd.strip())
    return None


def _rule_chown_sudo(cmd: str) -> str | None:
    """chown без sudo → добавить sudo."""
    if re.match(r"^chown\b", cmd.strip()):
        return f"sudo {cmd.strip()}"
    return None


def _rule_useradd_to_adduser(cmd: str) -> str | None:
    """useradd → adduser (интерактивнее и безопаснее на Debian/Ubuntu)."""
    if re.match(r"^useradd\b", cmd.strip()):
        return re.sub(r"^useradd\b", "adduser", cmd.strip())
    return None


def _rule_history_grep(cmd: str) -> str | None:
    """history | grep X → лаконичнее через fc -l."""
    match = re.match(r"^history\s*\|\s*grep\s+(.+)$", cmd.strip())
    if match:
        term = match.group(1).strip()
        return f"history | grep '{term}'"
    return None


# ─── Реестр правил ─────────────────────────────────────────────────────────

RULES: list[Rule] = [
    Rule("apt_sudo",         "apt без sudo",                  _rule_apt_sudo),
    Rule("apt_get_sudo",     "apt-get без sudo",              _rule_apt_get_sudo),
    Rule("pip_module",       "pip → python -m pip",           _rule_pip_module),
    Rule("pip3_module",      "pip3 → python3 -m pip",         _rule_pip3_module),
    Rule("python3",          "python → python3",              _rule_python_to_python3),
    Rule("git_force_lease",  "git push --force-with-lease",   _rule_git_push_force),
    Rule("git_pull_rebase",  "git pull → rebase",             _rule_git_pull_rebase),
    Rule("npm_global",       "npm -g → --global",             _rule_npm_global),
    Rule("docker_filter",    "docker ps --filter дополнить",  _rule_docker_ps_filter),
    Rule("docker_rm_vols",   "docker rm + тома",              _rule_docker_rm_volumes),
    Rule("chmod_777",        "chmod 777 -R /",                _rule_chmod_recursive),
    Rule("curl_fail",        "curl --fail",                   _rule_curl_silent),
    Rule("wget_continue",    "wget --continue",               _rule_wget_continue),
    Rule("ssh_strict",       "SSH StrictHostKeyChecking",     _rule_ssh_no_strict),
    Rule("make_jobs",        "make -j$(nproc)",               _rule_make_jobs),
    Rule("find_devnull",     "find 2>/dev/null",              _rule_find_permissions),
    Rule("tar_dir",          "tar -C .",                      _rule_tar_extract),
    Rule("systemctl_sudo",   "systemctl без sudo",            _rule_systemctl_sudo),
    Rule("service_sudo",     "service без sudo",              _rule_service_sudo),
    Rule("ifconfig_dep",     "ifconfig → ip addr",            _rule_ifconfig_deprecated),
    Rule("netstat_dep",      "netstat → ss",                  _rule_netstat_deprecated),
    Rule("ping_count",       "ping -c 4",                     _rule_ping_count),
    Rule("df_human",         "df -h",                         _rule_df_human),
    Rule("du_human",         "du -h",                         _rule_du_human),
    Rule("ps_full",          "ps aux",                        _rule_ps_full),
    Rule("kill_graceful",    "kill -15 вместо -9",            _rule_kill_graceful),
    Rule("rsync_progress",   "rsync --progress",              _rule_rsync_progress),
    Rule("chown_sudo",       "chown без sudo",                _rule_chown_sudo),
    Rule("useradd",          "useradd → adduser",             _rule_useradd_to_adduser),
    Rule("history_grep",     "history | grep",                _rule_history_grep),
]


def apply_rules(cmd: str) -> tuple[str | None, str | None]:
    """
    Применяет правила к команде.

    Returns:
        (fixed_cmd, rule_name) — если правило сработало.
        (None, None)           — если ни одно не подошло.
    """
    for rule in RULES:
        result = rule.apply(cmd)
        if result is not None and result != cmd:
            return result, rule.name
    return None, None
