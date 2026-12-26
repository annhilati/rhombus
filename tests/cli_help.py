from typer.testing import CliRunner

from rhombus._cli import cli


def test_help_command_lists_available_commands():
    runner = CliRunner()
    for arg in ("help", "--help"):
        result = runner.invoke(cli, [arg])
        assert result.exit_code == 0
        assert "The Rhombus CLI" in result.output
        assert "preview" in result.output
