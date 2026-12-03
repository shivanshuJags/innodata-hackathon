import pytest
import click
from click.testing import CliRunner


def test_depends_on_single_string_satisfied(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"out={output}, fmt={format}")

    res = runner.invoke(cli, ["--output", "out.txt", "--format", "json"])
    assert res.exit_code == 0
    assert res.output.strip() == "out=out.txt, fmt=json"


def test_depends_on_single_string_missing(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"out={output}, fmt={format}")

    res = runner.invoke(cli, ["--format", "json"])
    assert res.exit_code != 0
    assert "Option '--format' requires option 'output' to be specified." in res.output


def test_depends_on_not_specified(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"out={output}, fmt={format}")

    res = runner.invoke(cli, ["--output", "out.txt"])
    assert res.exit_code == 0
    assert res.output.strip() == "out=out.txt, fmt=None"


def test_depends_on_neither_specified(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"out={output}, fmt={format}")

    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output.strip() == "out=None, fmt=None"


def test_depends_on_list_all_satisfied(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--config", type=str)
    @click.option("--format", type=str, depends_on=["output", "config"])
    def cli(output, config, format):
        click.echo(f"{output},{config},{format}")

    res = runner.invoke(cli, ["--output", "out.txt", "--config", "cfg.ini", "--format", "json"])
    assert res.exit_code == 0
    assert res.output.strip() == "out.txt,cfg.ini,json"


def test_depends_on_list_one_missing(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--config", type=str)
    @click.option("--format", type=str, depends_on=["output", "config"])
    def cli(output, config, format):
        click.echo(f"{output},{config},{format}")

    res = runner.invoke(cli, ["--output", "out.txt", "--format", "json"])
    assert res.exit_code != 0
    assert "Option '--format' requires option 'config' to be specified." in res.output


def test_depends_on_via_envvar(runner):
    @click.command()
    @click.option("--output", type=str, envvar="MY_OUTPUT")
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"{output},{format}")

    res = runner.invoke(cli, ["--format", "json"], env={"MY_OUTPUT": "out.txt"})
    assert res.exit_code == 0
    assert res.output.strip() == "out.txt,json"


def test_depends_on_via_default_map(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"{output},{format}")

    res = runner.invoke(cli, ["--format", "json"], default_map={"output": "out.txt"})
    assert res.exit_code == 0
    assert res.output.strip() == "out.txt,json"


def test_depends_on_default_value_not_sufficient(runner):
    @click.command()
    @click.option("--output", type=str, default="stdout")
    @click.option("--format", type=str, depends_on="output")
    def cli(output, format):
        click.echo(f"{output},{format}")

    res = runner.invoke(cli, ["--format", "json"])
    assert res.exit_code != 0
    assert "Option '--format' requires option 'output' to be specified." in res.output


def test_depends_on_option_with_default_not_invoked(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, default="json", depends_on="output")
    def cli(output, format):
        click.echo(f"{output},{format}")

    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output.strip() == "None,json"


def test_depends_on_unknown_option_raises_valueerror(runner):
    @click.command()
    @click.option("--format", type=str, depends_on="nonexistent")
    def cli(format):
        click.echo(format)

    with pytest.raises(ValueError, match="unknown option 'nonexistent'"):
        runner.invoke(cli, ["--format", "json"], catch_exceptions=False)


def test_depends_on_attribute_inspection():
    opt = click.Option(["--format"], depends_on=["output"])
    assert opt.depends_on == ["output"]


def test_depends_on_flag_option(runner):
    @click.command()
    @click.option("--log-file", type=str)
    @click.option("--verbose", "-v", is_flag=True, depends_on="log_file")
    def cli(log_file, verbose):
        click.echo(f"{log_file},{verbose}")

    res1 = runner.invoke(cli, ["-v"])
    assert res1.exit_code != 0
    assert "Option '--verbose' requires option 'log_file' to be specified." in res1.output

    res2 = runner.invoke(cli, ["--log-file", "app.log", "-v"])
    assert res2.exit_code == 0
    assert res2.output.strip() == "app.log,True"


def test_depends_on_flag_syntax_reference(runner):
    @click.command()
    @click.option("--output", type=str)
    @click.option("--format", type=str, depends_on="--output")
    def cli(output, format):
        click.echo(f"{output},{format}")

    res1 = runner.invoke(cli, ["--format", "json"])
    assert res1.exit_code != 0
    assert "Option '--format' requires option '--output' to be specified." in res1.output

    res2 = runner.invoke(cli, ["--output", "out.txt", "--format", "json"])
    assert res2.exit_code == 0
    assert res2.output.strip() == "out.txt,json"
