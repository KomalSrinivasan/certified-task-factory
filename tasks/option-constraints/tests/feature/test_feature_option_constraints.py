# CANARY certfactory-090ef8c4-f5c1-4b29-8d36-88e3655acd3d
import pytest

from click.testing import CliRunner


def _run(cli, args, **kwargs):
    return CliRunner().invoke(cli, args, **kwargs)


def _error_line(result):
    lines = [line for line in result.output.splitlines() if line.startswith("Error:")]
    assert len(lines) == 1, result.output
    return lines[0]


# ---------------------------------------------------------------- R1


def test_conflict_both_given_is_usage_error():
    # R1
    import click

    @click.command()
    @click.option("--verbose", is_flag=True, conflicts_with=["quiet"])
    @click.option("--quiet", is_flag=True)
    def cli(verbose, quiet):
        click.echo("ran")

    result = _run(cli, ["--verbose", "--quiet"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--verbose' cannot be used together with '--quiet'."
    )
    assert "ran" not in result.output


def test_conflict_display_names_and_single_side_runs():
    # R1
    import click

    @click.command()
    @click.option("-H", "--host", conflicts_with=["sock"])
    @click.option("-s", "--socket", "sock")
    def cli(host, sock):
        click.echo(f"host={host} sock={sock}")

    result = _run(cli, ["-H", "example.org", "--socket", "/tmp/s"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '-H' / '--host' cannot be used together with '-s' / '--socket'."
    )

    ok = _run(cli, ["--host", "example.org"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "host=example.org sock=None\n"

    ok = _run(cli, ["-s", "/tmp/s"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "host=None sock=/tmp/s\n"


def test_conflict_raises_usage_error_from_main():
    # R1
    import click

    @click.command()
    @click.option("--fast", is_flag=True, conflicts_with=["careful"])
    @click.option("--careful", is_flag=True)
    def cli(fast, careful):
        pass

    with pytest.raises(click.UsageError) as exc_info:
        cli.main(["--careful", "--fast"], standalone_mode=False)

    assert exc_info.value.exit_code == 2
    assert exc_info.value.format_message() == (
        "'--fast' cannot be used together with '--careful'."
    )


# ---------------------------------------------------------------- R2


def test_requires_missing_is_usage_error():
    # R2
    import click

    @click.command()
    @click.option("--cert")
    @click.option("--key", requires=["cert"])
    def cli(cert, key):
        click.echo("ran")

    result = _run(cli, ["--key", "k.pem"])
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--key' requires '--cert'."
    assert "ran" not in result.output


def test_requires_satisfied_or_inactive_runs():
    # R2
    import click

    @click.command()
    @click.option("--cert")
    @click.option("--key", requires=["cert"])
    def cli(cert, key):
        click.echo(f"{cert}|{key}")

    result = _run(cli, ["--key", "k.pem", "--cert", "c.pem"])
    assert result.exit_code == 0, result.output
    assert result.output == "c.pem|k.pem\n"

    result = _run(cli, ["--cert", "c.pem"])
    assert result.exit_code == 0, result.output
    assert result.output == "c.pem|None\n"

    result = _run(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "None|None\n"


def test_requires_multiple_names_all_needed():
    # R2
    import click

    @click.command()
    @click.option("-u", "--upload", is_flag=True, requires=["bucket", "region"])
    @click.option("--bucket")
    @click.option("--region")
    def cli(upload, bucket, region):
        click.echo("ok")

    result = _run(cli, ["-u", "--bucket", "b1"])
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '-u' / '--upload' requires '--region'."

    result = _run(cli, ["-u", "--bucket", "b1", "--region", "eu"])
    assert result.exit_code == 0, result.output
    assert result.output == "ok\n"


# ---------------------------------------------------------------- R3


def test_envvar_triggers_conflict():
    # R3
    import click

    @click.command()
    @click.option("--offline", is_flag=True, envvar="APP_OFFLINE")
    @click.option("--mirror", conflicts_with=["offline"])
    def cli(offline, mirror):
        click.echo("ran")

    result = _run(cli, ["--mirror", "m1"], env={"APP_OFFLINE": "1"})
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--mirror' cannot be used together with '--offline'."
    )


def test_envvar_satisfies_and_triggers_requires():
    # R3
    import click

    @click.command()
    @click.option("--token", envvar="APP_TOKEN")
    @click.option("--push", is_flag=True, envvar="APP_PUSH", requires=["token"])
    def cli(token, push):
        click.echo(f"{token}|{push}")

    result = _run(cli, ["--push"], env={"APP_TOKEN": "t0k"})
    assert result.exit_code == 0, result.output
    assert result.output == "t0k|True\n"

    result = _run(cli, [], env={"APP_PUSH": "1"})
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--push' requires '--token'."


def test_auto_envvar_prefix_counts_as_given():
    # R3
    import click

    @click.command()
    @click.option("--limit", type=int, conflicts_with=["unlimited"])
    @click.option("--unlimited", is_flag=True)
    def cli(limit, unlimited):
        click.echo("ran")

    result = _run(
        cli,
        ["--unlimited"],
        env={"TOOL_LIMIT": "5"},
        auto_envvar_prefix="TOOL",
    )
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--limit' cannot be used together with '--unlimited'."
    )


# ---------------------------------------------------------------- R4


def test_default_does_not_satisfy_requires():
    # R4
    import click

    @click.command()
    @click.option("--port", type=int, default=8080)
    @click.option("--bind", requires=["port"])
    def cli(port, bind):
        click.echo(f"{bind}:{port}")

    result = _run(cli, ["--bind", "0.0.0.0"])
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--bind' requires '--port'."


def test_defaults_do_not_trigger_conflicts():
    # R4
    import click

    @click.command()
    @click.option("--level", type=int, default=3, conflicts_with=["silent"])
    @click.option("--silent", is_flag=True, default=True)
    def cli(level, silent):
        click.echo(f"{level}|{silent}")

    result = _run(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "3|True\n"

    result = _run(cli, ["--level", "4"])
    assert result.exit_code == 0, result.output
    assert result.output == "4|True\n"


def test_default_map_does_not_count():
    # R4
    import click

    @click.command()
    @click.option("--depth", type=int, conflicts_with=["flat"], requires=["root"])
    @click.option("--flat", is_flag=True)
    @click.option("--root")
    def cli(depth, flat, root):
        click.echo(f"{depth}|{flat}|{root}")

    # default_map value on the declaring option does not activate it.
    result = _run(cli, ["--flat"], default_map={"depth": 2})
    assert result.exit_code == 0, result.output
    assert result.output == "2|True|None\n"

    # default_map value on the target does not satisfy ``requires``.
    result = _run(cli, ["--depth", "1"], default_map={"root": "/srv"})
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--depth' requires '--root'."

    # default_map value on the target does not trigger a conflict.
    result = _run(cli, ["--depth", "1", "--root", "/x"], default_map={"flat": True})
    assert result.exit_code == 0, result.output
    assert result.output == "1|True|/x\n"


# ---------------------------------------------------------------- R5


def test_secondary_flag_counts_as_given():
    # R5
    import click

    @click.command()
    @click.option("--color/--no-color", default=True, conflicts_with=["plain"])
    @click.option("--plain", is_flag=True)
    def cli(color, plain):
        click.echo("ran")

    result = _run(cli, ["--no-color", "--plain"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--color' cannot be used together with '--plain'."
    )

    # A flag value equal to the default still counts when typed.
    result = _run(cli, ["--plain", "--color"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--color' cannot be used together with '--plain'."
    )


def test_multiple_option_given_once_or_more():
    # R5
    import click

    @click.command()
    @click.option("--tag", multiple=True, default=["latest"], requires=["release"])
    @click.option("--release")
    def cli(tag, release):
        click.echo(",".join(tag))

    result = _run(cli, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--tag' requires '--release'."

    result = _run(cli, ["--tag", "a"])
    assert result.exit_code == 2

    # Not given: the multiple default does not count.
    result = _run(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "latest\n"


def test_count_option_and_multiple_target():
    # R5
    import click

    @click.command()
    @click.option("--verbose", count=True, conflicts_with=["exclude"])
    @click.option("-x", "--exclude", multiple=True)
    def cli(verbose, exclude):
        click.echo(f"{verbose}|{len(exclude)}")

    result = _run(cli, ["-x", "a", "--verbose", "--verbose"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--verbose' cannot be used together with '-x' / '--exclude'."
    )

    result = _run(cli, ["--verbose", "--verbose", "--verbose"])
    assert result.exit_code == 0, result.output
    assert result.output == "3|0\n"


# ---------------------------------------------------------------- R6


def test_order_independent_of_command_line_and_declaration():
    # R6
    import click

    @click.command()
    @click.option("--archive", is_flag=True)
    @click.option("--stream", is_flag=True, conflicts_with=["archive"])
    @click.option("--format", "fmt")
    @click.option("--compress", is_flag=True, requires=["fmt"])
    def cli(archive, stream, fmt, compress):
        click.echo("ran")

    for args in (["--stream", "--archive"], ["--archive", "--stream"]):
        result = _run(cli, args)
        assert result.exit_code == 2
        assert _error_line(result) == (
            "Error: '--stream' cannot be used together with '--archive'."
        )

    for args in (["--format", "gz", "--compress"], ["--compress", "--format", "gz"]):
        result = _run(cli, args)
        assert result.exit_code == 0, result.output


def test_processing_errors_reported_before_constraints():
    # R6
    import click

    @click.command()
    @click.option("--retries", type=int, conflicts_with=["once"])
    @click.option("--once", is_flag=True)
    @click.option("--name", required=True)
    def cli(retries, once, name):
        pass

    result = _run(cli, ["--retries", "three", "--once", "--name", "n"])
    assert result.exit_code == 2
    assert "is not a valid integer" in _error_line(result)
    assert "cannot be used together with" not in result.output

    result = _run(cli, ["--retries", "3", "--once"])
    assert result.exit_code == 2
    assert "Missing option" in _error_line(result)
    assert "cannot be used together with" not in result.output


def test_constraint_reported_before_extra_arguments():
    # R6
    import click

    @click.command()
    @click.option("--all", "all_", is_flag=True, conflicts_with=["only"])
    @click.option("--only")
    def cli(all_, only):
        pass

    result = _run(cli, ["--all", "--only", "x", "leftover"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--all' cannot be used together with '--only'."
    )


def test_eager_option_short_circuits_constraints():
    # R6
    import click

    @click.command()
    @click.option("--debug", is_flag=True, conflicts_with=["trace"])
    @click.option("--trace", is_flag=True)
    def cli(debug, trace):
        pass

    result = _run(cli, ["--debug", "--trace", "--help"])
    assert result.exit_code == 0, result.output
    assert "Usage:" in result.output
    assert "Error:" not in result.output


# ---------------------------------------------------------------- R7


def test_first_listed_name_reported():
    # R7
    import click

    @click.command()
    @click.option("--a1", is_flag=True)
    @click.option("--b1", is_flag=True)
    @click.option("--c1", is_flag=True, conflicts_with=["b1", "a1"], requires=["d1"])
    @click.option("--d1", is_flag=True)
    def cli(a1, b1, c1, d1):
        pass

    result = _run(cli, ["--a1", "--b1", "--c1"])
    assert result.exit_code == 2
    assert _error_line(result) == ("Error: '--c1' cannot be used together with '--b1'.")

    # conflicts_with is checked before requires.
    result = _run(cli, ["--a1", "--c1"])
    assert _error_line(result) == ("Error: '--c1' cannot be used together with '--a1'.")


def test_declaration_order_of_options_decides():
    # R7
    import click

    @click.command()
    @click.option("--east", is_flag=True, conflicts_with=["west"])
    @click.option("--west", is_flag=True, conflicts_with=["east"])
    @click.option("--north", is_flag=True, requires=["south"])
    @click.option("--south", is_flag=True)
    def cli(east, west, north, south):
        pass

    result = _run(cli, ["--west", "--east"])
    assert _error_line(result) == (
        "Error: '--east' cannot be used together with '--west'."
    )

    result = _run(cli, ["--north", "--west", "--east"])
    assert _error_line(result) == (
        "Error: '--east' cannot be used together with '--west'."
    )

    command = click.Command(
        "cmd",
        params=[
            click.Option(["--south"], is_flag=True),
            click.Option(["--north"], is_flag=True, requires=["south"]),
            click.Option(["--west"], is_flag=True, conflicts_with=["north"]),
        ],
    )
    result = _run(command, ["--west", "--north"])
    assert _error_line(result) == "Error: '--north' requires '--south'."


# ---------------------------------------------------------------- R8


def test_requires_optional_argument():
    # R8
    import click

    @click.command()
    @click.option("--overwrite", is_flag=True, requires=["dest"])
    @click.argument("dest", required=False)
    def cli(overwrite, dest):
        click.echo(f"{overwrite}|{dest}")

    result = _run(cli, ["--overwrite"])
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--overwrite' requires '[DEST]'."

    result = _run(cli, ["--overwrite", "out.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "True|out.txt\n"


def test_conflicts_with_required_argument():
    # R8
    import click

    @click.command()
    @click.option("--stdin", "from_stdin", is_flag=True, conflicts_with=["infile"])
    @click.argument("infile", required=False)
    def cli(from_stdin, infile):
        click.echo("ran")

    result = _run(cli, ["--stdin", "x.txt"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--stdin' cannot be used together with '[INFILE]'."
    )

    command = click.Command(
        "cmd",
        params=[
            click.Argument(["target"]),
            click.Option(["--dry"], is_flag=True, conflicts_with=["target"]),
        ],
    )
    result = _run(command, ["--dry", "t1"])
    assert result.exit_code == 2
    assert _error_line(result) == (
        "Error: '--dry' cannot be used together with 'TARGET'."
    )


# ---------------------------------------------------------------- R9


def test_unknown_name_in_conflicts_with_decorator():
    # R9
    import click

    with pytest.raises(ValueError) as exc_info:

        @click.command()
        @click.option("--alpha", conflicts_with=["beta", "gamma"])
        @click.option("--beta")
        def cli(alpha, beta):
            pass

    assert str(exc_info.value) == (
        "Option 'alpha' lists unknown parameter 'gamma' in 'conflicts_with'."
    )


def test_unknown_name_in_requires_command_constructor():
    # R9
    import click

    with pytest.raises(ValueError) as exc_info:
        click.Command(
            "cmd",
            params=[
                click.Option(["--host"], requires=["--port"]),
                click.Option(["--port"], type=int),
            ],
        )

    assert str(exc_info.value) == (
        "Option 'host' lists unknown parameter '--port' in 'requires'."
    )


def test_unknown_name_reporting_order():
    # R9
    import click

    with pytest.raises(ValueError) as exc_info:
        click.Command(
            "cmd",
            params=[
                click.Option(["--one"], requires=["nope1"]),
                click.Option(["--two"], conflicts_with=["nope2"]),
            ],
        )
    assert str(exc_info.value) == (
        "Option 'one' lists unknown parameter 'nope1' in 'requires'."
    )

    with pytest.raises(ValueError) as exc_info:
        click.Command(
            "cmd",
            params=[click.Option(["--three"], requires=["r"], conflicts_with=["c"])],
        )
    assert str(exc_info.value) == (
        "Option 'three' lists unknown parameter 'c' in 'conflicts_with'."
    )


def test_unknown_name_on_group():
    # R9
    import click

    with pytest.raises(ValueError) as exc_info:

        @click.group()
        @click.option("--profile", requires=["region_name"])
        def grp(profile):
            pass

    assert str(exc_info.value) == (
        "Option 'profile' lists unknown parameter 'region_name' in 'requires'."
    )


# ---------------------------------------------------------------- R10


def test_single_string_is_one_name():
    # R10
    import click

    @click.command()
    @click.option("--input-file", "input_file")
    @click.option("--watch", is_flag=True, requires="input_file")
    def cli(input_file, watch):
        click.echo("ok")

    result = _run(cli, ["--watch"])
    assert result.exit_code == 2
    assert _error_line(result) == "Error: '--watch' requires '--input-file'."

    result = _run(cli, ["--watch", "--input-file", "f"])
    assert result.exit_code == 0, result.output


def test_attributes_are_tuples():
    # R10
    import click

    opt = click.Option(["--mode"], conflicts_with="zz", requires=["aa", "bb"])
    assert opt.conflicts_with == ("zz",)
    assert opt.requires == ("aa", "bb")

    plain = click.Option(["--plain"])
    assert plain.conflicts_with == ()
    assert plain.requires == ()

    explicit_none = click.Option(["--other"], conflicts_with=None, requires=None)
    assert explicit_none.conflicts_with == ()
    assert explicit_none.requires == ()


# ---------------------------------------------------------------- R11


def test_resilient_parsing_skips_constraints():
    # R11
    import click

    @click.command()
    @click.option("--fast", is_flag=True, conflicts_with=["slow"], requires=["mode"])
    @click.option("--slow", is_flag=True)
    @click.option("--mode")
    def cli(fast, slow, mode):
        pass

    ctx = cli.make_context("cli", ["--fast", "--slow"], resilient_parsing=True)
    assert ctx.params["fast"] is True
    assert ctx.params["slow"] is True

    with pytest.raises(click.UsageError):
        cli.make_context("cli", ["--fast", "--slow"])


def test_shell_completion_not_blocked():
    # R11
    import click
    from click.shell_completion import ShellComplete

    @click.command()
    @click.option("--gzip", "use_gzip", is_flag=True, conflicts_with=["use_xz"])
    @click.option("--xz", "use_xz", is_flag=True)
    @click.option("--level", type=click.Choice(["low", "high"]))
    def cli(use_gzip, use_xz, level):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    values = [c.value for c in comp.get_completions(["--gzip", "--xz", "--level"], "")]
    assert values == ["low", "high"]
