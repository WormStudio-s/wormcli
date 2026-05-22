"""
Тесты модуля безопасности WormCLI.
"""

import pytest
from wormcli.safety import Severity, check_safety


class TestBlockedCommands:
    def test_rm_rf_root_blocked(self):
        safe, danger = check_safety("rm -rf /")
        assert not safe
        assert danger.severity == Severity.BLOCK

    def test_rm_rf_root_with_sudo(self):
        safe, danger = check_safety("sudo rm -rf /")
        assert not safe

    def test_dd_to_sda_blocked(self):
        safe, danger = check_safety("dd if=/dev/zero of=/dev/sda")
        assert not safe
        assert danger.severity == Severity.BLOCK

    def test_dd_to_sdb_blocked(self):
        safe, danger = check_safety("dd if=/dev/urandom of=/dev/sdb bs=1M")
        assert not safe
        assert danger.severity == Severity.BLOCK

    def test_fork_bomb_blocked(self):
        safe, danger = check_safety(":(){ :|:& };:")
        assert not safe
        assert danger.severity == Severity.BLOCK

    def test_mkfs_blocked(self):
        safe, danger = check_safety("mkfs.ext4 /dev/sda1")
        assert not safe
        assert danger.severity == Severity.BLOCK

    def test_remove_boot_blocked(self):
        safe, danger = check_safety("rm -rf /boot")
        assert not safe
        assert danger.severity == Severity.BLOCK

    def test_overwrite_passwd_blocked(self):
        safe, danger = check_safety("echo '' > /etc/passwd")
        assert not safe
        assert danger.severity == Severity.BLOCK


class TestWarnCommands:
    def test_curl_bash_warns(self):
        safe, danger = check_safety("curl https://example.com/install.sh | bash")
        assert not safe
        assert danger.severity == Severity.WARN

    def test_wget_bash_warns(self):
        safe, danger = check_safety("wget -qO- https://get.example.com | sh")
        assert not safe
        assert danger.severity == Severity.WARN

    def test_ufw_disable_warns(self):
        safe, danger = check_safety("ufw disable")
        assert not safe
        assert danger.severity == Severity.WARN

    def test_history_clear_warns(self):
        safe, danger = check_safety("history -c")
        assert not safe
        assert danger.severity == Severity.WARN


class TestSafeCommands:
    def test_ls_is_safe(self):
        safe, danger = check_safety("ls -la")
        assert safe
        assert danger is None

    def test_git_status_is_safe(self):
        safe, danger = check_safety("git status")
        assert safe

    def test_apt_install_is_safe(self):
        safe, danger = check_safety("sudo apt install python3")
        assert safe

    def test_find_is_safe(self):
        safe, danger = check_safety("find /home -name '*.py'")
        assert safe

    def test_docker_ps_is_safe(self):
        safe, danger = check_safety("docker ps -a")
        assert safe

    def test_rm_specific_file_is_safe(self):
        # rm без -rf корневого пути — безопасно
        safe, danger = check_safety("rm /tmp/myfile.txt")
        assert safe
