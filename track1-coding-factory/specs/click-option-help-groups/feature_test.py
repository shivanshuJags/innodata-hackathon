import click
import pytest


def test_option_help_group_default_none():
    opt = click.Option(["--foo"])
    assert opt.help_group is None


def test_option_help_group_explicit():
    opt = click.Option(["--foo"], help_group="Custom Group")
    assert opt.help_group == "Custom Group"


def test_help_output_single_group(runner):
    @click.command()
    @click.option("--foo", help_group="Custom Group", help="Foo option.")
    def cli(foo):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Custom Group:" in result.output
    assert "--foo TEXT" in result.output
    assert "Options:" in result.output
    assert "--help" in result.output


def test_help_output_multiple_groups_ordering(runner):
    opt_a = click.Option(["--a"], help_group="Output Options", help="Option A")
    opt_b = click.Option(["--b"], help_group="Auth Options", help="Option B")
    opt_c = click.Option(["--c"], help_group="Output Options", help="Option C")
    cli = click.Command("cli", params=[opt_a, opt_b, opt_c])

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    output = result.output

    assert "\nOutput Options:\n" in output
    assert "\nAuth Options:\n" in output
    assert "\nOptions:\n" in output

    pos_output = output.index("\nOutput Options:\n")
    pos_auth = output.index("\nAuth Options:\n")
    pos_options = output.index("\nOptions:\n")

    assert pos_output < pos_auth < pos_options


def test_help_output_mixed_grouped_and_ungrouped(runner):
    opt_ungrouped = click.Option(["--ungrouped"], help="Ungrouped opt")
    opt_grouped = click.Option(["--grouped"], help_group="Special", help="Grouped opt")
    cli = click.Command("cli", params=[opt_ungrouped, opt_grouped])

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    output = result.output

    pos_options = output.index("\nOptions:\n")
    pos_special = output.index("\nSpecial:\n")

    assert pos_options < pos_special
    assert "--ungrouped TEXT" in output
    assert "--grouped TEXT" in output


def test_help_output_ungrouped_first(runner):
    opt1 = click.Option(["--first"], help="First option")
    opt2 = click.Option(["--second"], help_group="Group 2", help="Second option")
    cli = click.Command("cli", params=[opt1, opt2])

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    output = result.output

    assert output.index("\nOptions:\n") < output.index("\nGroup 2:\n")


def test_help_output_grouped_first_help_option_ungrouped(runner):
    opt1 = click.Option(["--opt1"], help_group="Group 1", help="Option 1")
    cli = click.Command("cli", params=[opt1])

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    output = result.output

    assert output.index("\nGroup 1:\n") < output.index("\nOptions:\n")
    assert "--help" in output[output.index("\nOptions:\n"):]


def test_help_output_hidden_options_in_group(runner):
    @click.command()
    @click.option("--secret", help_group="Secret Group", hidden=True)
    @click.option("--normal", help="Normal option")
    def cli(secret, normal):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Secret Group:" not in result.output
    assert "Options:" in result.output


def test_help_output_group_command(runner):
    @click.group()
    @click.option("--global-opt", help_group="Global Options", help="Global")
    def cli(global_opt):
        pass

    @cli.command()
    def sub():
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Global Options:" in result.output
    assert "--global-opt TEXT" in result.output
    assert "Commands:" in result.output


def test_option_help_group_via_decorator():
    @click.command()
    @click.option("--config", help_group="Configuration", help="Config file")
    def cli(config):
        pass

    config_param = next(p for p in cli.params if p.name == "config")
    assert getattr(config_param, "help_group", None) == "Configuration"


def test_help_group_no_ungrouped_options():
    @click.command(add_help_option=False)
    @click.option("--foo", help_group="Only Group", help="Foo")
    def cli(foo):
        pass

    ctx = click.Context(cli)
    output = cli.get_help(ctx)
    assert "Only Group:" in output
    assert "Options:" not in output


def test_help_group_multiple_options_same_group(runner):
    @click.command()
    @click.option("--foo", help_group="Shared Section", help="Foo")
    @click.option("--bar", help_group="Shared Section", help="Bar")
    def cli(foo, bar):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output.count("Shared Section:") == 1
    section_part = result.output[result.output.index("Shared Section:"):]
    assert "--foo TEXT" in section_part
    assert "--bar TEXT" in section_part


def test_help_group_empty_when_all_hidden(runner):
    opt1 = click.Option(["--a"], help_group="All Hidden", hidden=True)
    opt2 = click.Option(["--b"], help_group="All Hidden", hidden=True)
    cli = click.Command("cli", params=[opt1, opt2])

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "All Hidden:" not in result.output
