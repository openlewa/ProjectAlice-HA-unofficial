"""Smoke tests for the CLI entry point."""
from click.testing import CliRunner

from persona_installer.cli import main


def test_version_flag():
    runner = CliRunner()
    result = runner.invoke(main, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_help_flag():
    runner = CliRunner()
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "installer" in result.output.lower()


def test_check_subcommand_help():
    runner = CliRunner()
    result = runner.invoke(main, ["check", "--help"])
    assert result.exit_code == 0
    assert "syntax" in result.output.lower() or "ansible" in result.output.lower()
