import pytest
import click


def test_min_args_success(runner):
    @click.command()
    @click.argument("files", nargs=-1, min_args=2)
    def cli(files):
        click.echo(", ".join(files))

    result = runner.invoke(cli, ["a.txt", "b.txt"])
    assert result.exit_code == 0
    assert result.output.strip() == "a.txt, b.txt"


def test_min_args_failure_too_few(runner):
    @click.command()
    @click.argument("src", nargs=-1, min_args=2)
    def cli(src):
        pass

    result = runner.invoke(cli, ["one.txt"])
    assert result.exit_code != 0
    assert "Error: Argument 'src' requires at least 2 values, but got 1." in result.output


def test_min_args_failure_zero(runner):
    @click.command()
    @click.argument("src", nargs=-1, min_args=2)
    def cli(src):
        pass

    result = runner.invoke(cli, [])
    assert result.exit_code != 0
    assert "Error: Argument 'src' requires at least 2 values, but got 0." in result.output


def test_max_args_success(runner):
    @click.command()
    @click.argument("items", nargs=-1, max_args=3)
    def cli(items):
        click.echo(len(items))

    result = runner.invoke(cli, ["x", "y", "z"])
    assert result.exit_code == 0
    assert result.output.strip() == "3"


def test_max_args_failure_too_many(runner):
    @click.command()
    @click.argument("src", nargs=-1, max_args=3)
    def cli(src):
        pass

    result = runner.invoke(cli, ["a", "b", "c", "d"])
    assert result.exit_code != 0
    assert "Error: Argument 'src' requires at most 3 values, but got 4." in result.output


def test_min_and_max_args_range_success(runner):
    @click.command()
    @click.argument("files", nargs=-1, min_args=2, max_args=4)
    def cli(files):
        click.echo(len(files))

    result = runner.invoke(cli, ["a", "b", "c"])
    assert result.exit_code == 0
    assert result.output.strip() == "3"


def test_min_and_max_args_range_underflow(runner):
    @click.command()
    @click.argument("files", nargs=-1, min_args=2, max_args=4)
    def cli(files):
        pass

    result = runner.invoke(cli, ["a"])
    assert result.exit_code != 0
    assert "Error: Argument 'files' requires at least 2 values, but got 1." in result.output


def test_min_and_max_args_range_overflow(runner):
    @click.command()
    @click.argument("files", nargs=-1, min_args=2, max_args=4)
    def cli(files):
        pass

    result = runner.invoke(cli, ["a", "b", "c", "d", "e"])
    assert result.exit_code != 0
    assert "Error: Argument 'files' requires at most 4 values, but got 5." in result.output


def test_invalid_nargs_default_raises_value_error():
    with pytest.raises(ValueError):
        click.Argument(["foo"], min_args=2)


def test_invalid_nargs_one_raises_value_error():
    with pytest.raises(ValueError):
        click.Argument(["foo"], nargs=1, max_args=3)


def test_invalid_nargs_zero_raises_value_error():
    with pytest.raises(ValueError):
        click.Argument(["foo"], nargs=0, min_args=1)


def test_min_greater_than_max_raises_value_error():
    with pytest.raises(ValueError):
        click.Argument(["foo"], nargs=-1, min_args=5, max_args=2)


def test_typed_variadic_argument(runner):
    @click.command()
    @click.argument("nums", type=int, nargs=-1, min_args=2, max_args=3)
    def cli(nums):
        click.echo(sum(nums))

    result = runner.invoke(cli, ["10", "20"])
    assert result.exit_code == 0
    assert result.output.strip() == "30"
