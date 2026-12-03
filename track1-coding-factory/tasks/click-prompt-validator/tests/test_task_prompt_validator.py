import click

def test_prompt_validator_success(runner):
    @click.command()
    def cli():
        val = click.prompt("Enter even number", type=int, validator=lambda x: x % 2 == 0)
        click.echo(f"Got: {val}")

    result = runner.invoke(cli, input="3\n4\n")
    assert result.exit_code == 0
    assert "Error: Invalid input." in result.output
    assert "Got: 4" in result.output


def test_prompt_validator_custom_error(runner):
    @click.command()
    def cli():
        val = click.prompt(
            "Enter age",
            type=int,
            validator=lambda x: x >= 18,
            error_message="Must be an adult.",
        )
        click.echo(f"Age: {val}")

    result = runner.invoke(cli, input="15\n21\n")
    assert result.exit_code == 0
    assert "Error: Must be an adult." in result.output
    assert "Age: 21" in result.output


def test_prompt_validator_string_type(runner):
    @click.command()
    def cli():
        val = click.prompt(
            "Code",
            validator=lambda s: s.startswith("ABC"),
            error_message="Must start with ABC",
        )
        click.echo(f"Code: {val}")

    result = runner.invoke(cli, input="XYZ123\nABC999\n")
    assert result.exit_code == 0
    assert "Error: Must start with ABC" in result.output
    assert "Code: ABC999" in result.output


def test_prompt_validator_with_default(runner):
    @click.command()
    def cli():
        val = click.prompt(
            "Number",
            type=int,
            default=5,
            validator=lambda x: x > 10,
            error_message="Must be > 10",
        )
        click.echo(f"Val: {val}")

    # Hitting enter accepts default (5), which fails validation. Then entering 12 passes.
    result = runner.invoke(cli, input="\n12\n")
    assert result.exit_code == 0
    assert "Error: Must be > 10" in result.output
    assert "Val: 12" in result.output


def test_prompt_validator_with_confirmation(runner):
    @click.command()
    def cli():
        val = click.prompt(
            "Password",
            confirmation_prompt=True,
            validator=lambda s: len(s) >= 5,
            error_message="Too short",
        )
        click.echo(f"Pass: {val}")

    result = runner.invoke(cli, input="abc\nabcdef\nabcdef\n")
    assert result.exit_code == 0
    assert "Error: Too short" in result.output
    assert "Pass: abcdef" in result.output


def test_prompt_validator_multiple_failures(runner):
    @click.command()
    def cli():
        val = click.prompt(
            "Number",
            type=int,
            validator=lambda x: x > 0,
        )
        click.echo(f"Val: {val}")

    result = runner.invoke(cli, input="-5\n-2\n10\n")
    assert result.exit_code == 0
    assert result.output.count("Error: Invalid input.") == 2
    assert "Val: 10" in result.output


def test_prompt_validator_type_conversion_order(runner):
    @click.command()
    def cli():
        # validator expects int, proving conversion happened first
        val = click.prompt(
            "Num",
            type=int,
            validator=lambda x: isinstance(x, int) and x == 42,
        )
        click.echo(f"Got: {val}")

    result = runner.invoke(cli, input="not-an-int\n42\n")
    assert result.exit_code == 0
    assert "Error:" in result.output
    assert "Got: 42" in result.output
