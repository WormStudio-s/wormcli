"""
Тесты rule-based движка WormCLI.
"""

import pytest
from wormcli.rules import apply_rules


class TestAptRules:
    def test_apt_install_gets_sudo(self):
        fixed, rule = apply_rules("apt install python3")
        assert fixed == "sudo apt install python3"
        assert rule == "apt_sudo"

    def test_apt_remove_gets_sudo(self):
        fixed, rule = apply_rules("apt remove nginx")
        assert fixed == "sudo apt remove nginx"
        assert rule == "apt_sudo"

    def test_apt_upgrade_gets_sudo(self):
        fixed, rule = apply_rules("apt upgrade")
        assert fixed == "sudo apt upgrade"

    def test_apt_get_gets_sudo(self):
        fixed, rule = apply_rules("apt-get install curl")
        assert fixed == "sudo apt-get install curl"
        assert rule == "apt_get_sudo"

    def test_sudo_apt_unchanged(self):
        # Уже есть sudo — правило не срабатывает
        fixed, rule = apply_rules("sudo apt install python3")
        assert fixed is None
        assert rule is None


class TestPipRules:
    def test_pip_to_module(self):
        fixed, rule = apply_rules("pip install requests")
        assert fixed == "python -m pip install requests"
        assert rule == "pip_module"

    def test_pip3_to_module(self):
        fixed, rule = apply_rules("pip3 install django")
        assert fixed == "python3 -m pip install django"
        assert rule == "pip3_module"

    def test_pip_install_preserved(self):
        fixed, _ = apply_rules("pip install requests")
        assert "install requests" in fixed


class TestPythonRule:
    def test_python_to_python3(self):
        fixed, rule = apply_rules("python app.py")
        assert fixed == "python3 app.py"
        assert rule == "python3"

    def test_python_with_args(self):
        fixed, _ = apply_rules("python script.py --debug")
        assert fixed == "python3 script.py --debug"

    def test_python_m_unchanged(self):
        # python -m pip не должен трогаться
        fixed, rule = apply_rules("python -m pip install x")
        assert fixed is None


class TestGitRules:
    def test_force_to_force_with_lease(self):
        fixed, rule = apply_rules("git push --force")
        assert "--force-with-lease" in fixed
        assert "--force-with-lease-with-lease" not in fixed  # нет дублирования
        assert rule == "git_force_lease"

    def test_force_with_lease_unchanged(self):
        fixed, _ = apply_rules("git push --force-with-lease")
        assert fixed is None

    def test_git_pull_rebase(self):
        fixed, rule = apply_rules("git pull")
        assert fixed == "git pull --rebase"
        assert rule == "git_pull_rebase"


class TestDockerRules:
    def test_docker_ps_filter_completed(self):
        fixed, rule = apply_rules("docker ps -a --filter")
        assert "status=exited" in fixed
        assert rule == "docker_filter"

    def test_docker_rm_adds_volumes(self):
        fixed, rule = apply_rules("docker rm abc123")
        assert "-v" in fixed
        assert rule == "docker_rm_vols"


class TestSystemctlRules:
    def test_systemctl_start_sudo(self):
        fixed, rule = apply_rules("systemctl start nginx")
        assert fixed == "sudo systemctl start nginx"
        assert rule == "systemctl_sudo"

    def test_systemctl_status_sudo(self):
        fixed, _ = apply_rules("systemctl status ssh")
        assert "sudo" in fixed


class TestDeprecatedTools:
    def test_ifconfig_to_ip(self):
        fixed, rule = apply_rules("ifconfig")
        assert "ip addr" in fixed
        assert rule == "ifconfig_dep"

    def test_netstat_to_ss(self):
        fixed, rule = apply_rules("netstat -tulnp")
        assert fixed.startswith("ss")
        assert rule == "netstat_dep"


class TestNetworkRules:
    def test_ping_adds_count(self):
        fixed, rule = apply_rules("ping google.com")
        assert "-c 4" in fixed
        assert rule == "ping_count"

    def test_ping_with_count_unchanged(self):
        fixed, _ = apply_rules("ping -c 10 google.com")
        assert fixed is None

    def test_curl_adds_fail(self):
        fixed, rule = apply_rules("curl https://example.com")
        assert "--fail" in fixed
        assert rule == "curl_fail"


class TestHumanReadable:
    def test_df_adds_h(self):
        fixed, rule = apply_rules("df")
        assert "-h" in fixed
        assert rule == "df_human"

    def test_du_adds_h(self):
        fixed, rule = apply_rules("du /var")
        assert "-h" in fixed
        assert rule == "du_human"

    def test_ps_expands(self):
        fixed, rule = apply_rules("ps")
        assert fixed == "ps aux"
        assert rule == "ps_full"


class TestKillRule:
    def test_kill_9_to_15(self):
        fixed, rule = apply_rules("kill -9 1234")
        assert "-15" in fixed
        assert "-9" not in fixed
        assert rule == "kill_graceful"


class TestNpmRules:
    def test_npm_g_to_global(self):
        fixed, rule = apply_rules("npm install -g yarn")
        assert "--global" in fixed
        assert "-g" not in fixed.split()
        assert rule == "npm_global"


class TestNoMatch:
    def test_unknown_command_returns_none(self):
        fixed, rule = apply_rules("echo hello world")
        assert fixed is None
        assert rule is None

    def test_empty_string(self):
        fixed, rule = apply_rules("")
        assert fixed is None
        assert rule is None
