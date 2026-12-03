"""Hidden feature tests for the ``click.Duration`` parameter type task."""

from datetime import timedelta

import pytest

import click


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("90s", timedelta(seconds=90)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("1.5h", timedelta(hours=1, minutes=30)),
        ("2d 4h", timedelta(days=2, hours=4)),
        ("1w2d3h4m5s6ms", timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5, milliseconds=6)),
        ("250ms", timedelta(milliseconds=250)),
        ("5m", timedelta(minutes=5)),
        ("1H30M", timedelta(hours=1, minutes=30)),
        ("  45m  ", timedelta(minutes=45)),
        ("90", timedelta(seconds=90)),
        ("2.5", timedelta(seconds=2.5)),
        ("0s", timedelta(0)),
    ],
)
def test_parses_valid_strings(text, expected):
    assert click.Duration().convert(text, None, None) == expected


@pytest.mark.parametrize(
    "text",
    ["", "   ", "abc", "10x", "1h1h", "30m1h", "5ms1s", "-5m", "1 h", "h", "1h-2m"],
)
def test_rejects_invalid_strings(text):
    with pytest.raises(click.BadParameter, match="is not a valid duration"):
        click.Duration().convert(text, None, None)


def test_numbers_are_seconds():
    duration = click.Duration()
    assert duration.convert(30, None, None) == timedelta(seconds=30)
    assert duration.convert(1.25, None, None) == timedelta(seconds=1.25)


def test_negative_number_rejected():
    with pytest.raises(click.BadParameter, match="is not a valid duration"):
        click.Duration().convert(-1, None, None)


def test_timedelta_passthrough():
    value = timedelta(minutes=3)
    assert click.Duration().convert(value, None, None) is value


def test_min_bound_inclusive_and_enforced():
    duration = click.Duration(min=timedelta(seconds=10))
    assert duration.convert("10s", None, None) == timedelta(seconds=10)
    with pytest.raises(
        click.BadParameter, match=r"0:00:05 is shorter than the minimum 0:00:10\."
    ):
        duration.convert("5s", None, None)


def test_max_bound_inclusive_and_enforced():
    duration = click.Duration(max=timedelta(minutes=30))
    assert duration.convert("30m", None, None) == timedelta(minutes=30)
    with pytest.raises(
        click.BadParameter, match=r"1:00:00 is longer than the maximum 0:30:00\."
    ):
        duration.convert("1h", None, None)


def test_bounds_apply_to_timedelta_input():
    duration = click.Duration(max=timedelta(minutes=1))
    with pytest.raises(click.BadParameter, match="is longer than the maximum"):
        duration.convert(timedelta(minutes=2), None, None)


def test_option_end_to_end(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration(), default="1m30s")
    def cli(timeout):
        click.echo(repr(timeout.total_seconds()))

    result = runner.invoke(cli, ["--timeout", "2h"])
    assert result.exit_code == 0, result.output
    assert result.output == "7200.0\n"

    result = runner.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "90.0\n"


def test_option_invalid_value_usage_error(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration(max=timedelta(hours=1)))
    def cli(timeout):
        pass

    result = runner.invoke(cli, ["--timeout", "soon"])
    assert result.exit_code == 2
    assert "'soon' is not a valid duration." in result.output

    result = runner.invoke(cli, ["--timeout", "2h"])
    assert result.exit_code == 2
    assert "2:00:00 is longer than the maximum 1:00:00." in result.output


def test_envvar(runner):
    @click.command()
    @click.option("--interval", type=click.Duration(), envvar="APP_INTERVAL")
    def cli(interval):
        click.echo(str(interval))

    result = runner.invoke(cli, [], env={"APP_INTERVAL": "15m"})
    assert result.exit_code == 0, result.output
    assert result.output == "0:15:00\n"


def test_help_shows_type_name(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = runner.invoke(cli, ["--help"])
    assert "--timeout DURATION" in result.output


def test_info_dict():
    assert click.Duration().to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": None,
        "max": None,
    }
    bounded = click.Duration(min=timedelta(seconds=1), max=timedelta(hours=2))
    info = bounded.to_info_dict()
    assert info["min"] == timedelta(seconds=1)
    assert info["max"] == timedelta(hours=2)


def test_repr_and_name():
    assert repr(click.Duration()) == "Duration"
    assert click.Duration.name == "duration"
