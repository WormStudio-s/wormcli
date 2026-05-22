"""
Тесты генератора shell hook.
"""

import pytest
from wormcli.hook import generate_hook, detect_shell


class TestHookGeneration:
    def test_bash_hook_generated(self):
        hook = generate_hook("bash")
        assert "command_not_found_handle" in hook
        assert "wormcli" in hook
        assert "PROMPT_COMMAND" in hook

    def test_zsh_hook_generated(self):
        hook = generate_hook("zsh")
        assert "command_not_found_handler" in hook
        assert "wormcli" in hook
        assert "add-zsh-hook" in hook

    def test_fish_hook_generated(self):
        hook = generate_hook("fish")
        assert "fish_command_not_found" in hook
        assert "wormcli" in hook

    def test_case_insensitive(self):
        hook_lower = generate_hook("bash")
        hook_upper = generate_hook("BASH")
        assert hook_lower == hook_upper

    def test_invalid_shell_raises(self):
        with pytest.raises(ValueError) as exc_info:
            generate_hook("powershell")
        assert "powershell" in str(exc_info.value)

    def test_hook_contains_eval_instruction(self):
        hook = generate_hook("bash")
        # Hook должен содержать указание на eval
        assert "eval" in hook or "wormcli hook" in hook

    def test_detect_shell_returns_valid(self):
        shell = detect_shell()
        assert shell in ("bash", "zsh", "fish")
