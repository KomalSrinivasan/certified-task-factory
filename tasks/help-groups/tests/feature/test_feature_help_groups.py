# CANARY certfactory-4bd5c82a-7c57-409f-be74-f651cca731fe
import re

import click
from click.testing import CliRunner


def _help(cli, args=("--help",)):
    result = CliRunner().invoke(cli, list(args))
    assert result.exception is None, result.output
    assert result.exit_code == 0, result.output
    return result.output


def _sections(output):
    """Return an ordered list of ``(heading, [first column of each row])``."""
    sections = []
    for line in output.splitlines():
        if line and not line[0].isspace() and line.endswith(":"):
            sections.append((line, []))
        elif line.startswith("  ") and not line.startswith("   ") and sections:
            sections[-1][1].append(re.split(r"\s{2,}", line.strip())[0])
    return sections


def _headings(output):
    return [heading for heading, _ in _sections(output)]


def _section_of(output, opt):
    found = []
    for heading, rows in _sections(output):
        for row in rows:
            if opt in re.split(r"[ ,/]+", row):
                found.append(heading)
    assert len(found) == 1, (opt, found, output)
    return found[0]


def _rows(output, heading):
    for name, rows in _sections(output):
        if name == heading:
            return rows
    raise AssertionError(f"{heading!r} not in output:\n{output}")


# R1 ------------------------------------------------------------------------


def test_option_help_group_attribute():
    # R1
    opt = click.Option(["--db-url"], help_group="Database")
    assert opt.help_group == "Database"
    plain = click.Option(["--name"])
    assert plain.help_group is None


def test_decorator_help_group_keeps_parsing():
    # R1
    @click.command()
    @click.option("--retries", type=int, default=1, help_group="Tuning")
    @click.option("--dry", is_flag=True, help_group="Tuning")
    def cli(retries, dry):
        click.echo(f"retries={retries!r} dry={dry!r}")

    params = {p.name: p for p in cli.params}
    assert params["retries"].help_group == "Tuning"
    assert params["dry"].help_group == "Tuning"

    result = CliRunner().invoke(cli, ["--retries", "7", "--dry"])
    assert result.exit_code == 0, result.output
    assert result.output == "retries=7 dry=True\n"

    result = CliRunner().invoke(cli, [])
    assert result.output == "retries=1 dry=False\n"


def test_help_group_multiple_option_parsing():
    # R1
    @click.command()
    @click.option("--tag", multiple=True, help_group="Labels")
    def cli(tag):
        click.echo(",".join(tag))

    result = CliRunner().invoke(cli, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0, result.output
    assert result.output == "a,b\n"
    assert cli.params[0].help_group == "Labels"


# R2 ------------------------------------------------------------------------


def test_grouped_option_gets_own_section():
    # R2
    @click.command()
    @click.option("--db-url", help_group="Database", help="Connection URL.")
    @click.option("--name", help="Your name.")
    def cli(db_url, name):
        pass

    out = _help(cli)
    lines = out.splitlines()
    assert "Database:" in lines
    idx = lines.index("Database:")
    assert lines[idx - 1] == ""
    assert lines[idx + 1].startswith("  --db-url")
    assert _section_of(out, "--db-url") == "Database:"
    assert _section_of(out, "--name") == "Options:"
    assert "Connection URL." in out


def test_same_group_non_adjacent_merged():
    # R2
    @click.command()
    @click.option("--user", help_group="Auth")
    @click.option("--fmt", help_group="Output")
    @click.option("--token", help_group="Auth")
    @click.option("--verbose", is_flag=True)
    def cli(**kw):
        pass

    out = _help(cli)
    assert out.splitlines().count("Auth:") == 1
    assert _rows(out, "Auth:") == ["--user TEXT", "--token TEXT"]
    assert _rows(out, "Output:") == ["--fmt TEXT"]


def test_multi_word_group_title():
    # R2
    @click.command()
    @click.option("--threads", type=int, help_group="Advanced settings")
    @click.option("-q", "--quiet", is_flag=True)
    def cli(**kw):
        pass

    out = _help(cli)
    assert _section_of(out, "--threads") == "Advanced settings:"
    assert _section_of(out, "--quiet") == "Options:"
    assert "--threads" not in "".join(_rows(out, "Options:"))


# R3 ------------------------------------------------------------------------


def test_group_sections_in_first_declaration_order():
    # R3
    @click.command()
    @click.option("--width", help_group="Output")
    @click.option("--debug", is_flag=True)
    @click.option("--user", help_group="Auth")
    @click.option("--color", help_group="Output")
    @click.option("--ttl", help_group="Cache")
    def cli(**kw):
        pass

    out = _help(cli)
    assert _headings(out) == ["Options:", "Output:", "Auth:", "Cache:"]


def test_options_section_first_even_if_grouped_declared_first():
    # R3
    params = [
        click.Option(["--zone"], help_group="Region"),
        click.Option(["--alpha"], help_group="Beta"),
        click.Option(["--level"], type=int),
    ]
    cli = click.Command("cmd", params=params)
    out = _help(cli)
    assert _headings(out) == ["Options:", "Region:", "Beta:"]


def test_order_within_sections_preserved():
    # R3
    @click.command()
    @click.option("--width", help_group="Output")
    @click.option("--zeta", is_flag=True)
    @click.option("--color", help_group="Output")
    @click.option("--alpha", is_flag=True)
    @click.option("--format", help_group="Output")
    def cli(**kw):
        pass

    out = _help(cli)
    assert _rows(out, "Output:") == ["--width TEXT", "--color TEXT", "--format TEXT"]
    assert _rows(out, "Options:")[:2] == ["--zeta", "--alpha"]


# R4 ------------------------------------------------------------------------


def test_help_option_stays_in_options_when_all_grouped():
    # R4
    @click.command()
    @click.option("--src", help_group="Input")
    @click.option("--dst", help_group="Output")
    def cli(**kw):
        pass

    out = _help(cli)
    assert _section_of(out, "--help") == "Options:"
    assert _rows(out, "Options:") == ["--help"]
    assert _headings(out) == ["Options:", "Input:", "Output:"]


def test_custom_help_option_names_stay_in_options():
    # R4
    @click.command(context_settings={"help_option_names": ["-h", "--usage-info"]})
    @click.option("--bucket", help_group="Storage")
    @click.option("--region", help_group="Storage")
    def cli(**kw):
        pass

    out = _help(cli, ["-h"])
    assert _section_of(out, "--usage-info") == "Options:"
    assert _rows(out, "Storage:") == ["--bucket TEXT", "--region TEXT"]


# R5 ------------------------------------------------------------------------


def test_hidden_options_excluded_from_group():
    # R5
    @click.command()
    @click.option("--proxy", help_group="Transport")
    @click.option("--insecure", is_flag=True, hidden=True, help_group="Transport")
    @click.option("--backdoor", hidden=True)
    @click.option("--retry", is_flag=True)
    def cli(**kw):
        pass

    out = _help(cli)
    assert _rows(out, "Transport:") == ["--proxy TEXT"]
    assert "--insecure" not in out
    assert "--backdoor" not in out


def test_fully_hidden_group_not_rendered():
    # R5
    @click.command()
    @click.option("--trace", is_flag=True, hidden=True, help_group="Internals")
    @click.option("--dump", hidden=True, help_group="Internals")
    @click.option("--limit", type=int, help_group="Paging")
    @click.option("--all", "all_", is_flag=True)
    def cli(**kw):
        pass

    out = _help(cli)
    assert "Internals:" not in out.splitlines()
    assert "Internals" not in out
    assert _headings(out) == ["Options:", "Paging:"]


# R6 ------------------------------------------------------------------------


def test_no_options_heading_without_help_option():
    # R6
    @click.command(add_help_option=False)
    @click.option("--cpu", type=int, help_group="Resources")
    @click.option("--mem", help_group="Resources")
    def cli(**kw):
        pass

    ctx = click.Context(cli, info_name="cli")
    out = cli.get_help(ctx)
    assert "Options:" not in out.splitlines()
    assert _headings(out) == ["Resources:"]
    assert _rows(out, "Resources:") == ["--cpu INTEGER", "--mem TEXT"]


def test_no_options_heading_when_ungrouped_are_hidden():
    # R6
    params = [
        click.Option(["--secret-key"], hidden=True),
        click.Option(["--mode"], help_group="Behaviour"),
    ]
    cli = click.Command("cmd", params=params, add_help_option=False)
    out = cli.get_help(click.Context(cli, info_name="cmd"))
    assert "Options:" not in out.splitlines()
    assert _headings(out) == ["Behaviour:"]


# R7 ------------------------------------------------------------------------


def test_positional_arguments_section_comes_first():
    # R7
    @click.command()
    @click.argument("target", help="Deploy target.")
    @click.option("--env", help_group="Deployment")
    @click.option("--force", is_flag=True)
    def cli(**kw):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    out = result.output
    assert _headings(out) == ["Positional arguments:", "Options:", "Deployment:"]
    assert _rows(out, "Positional arguments:") == ["TARGET"]
    assert _rows(out, "Deployment:") == ["--env TEXT"]


def test_commands_section_after_group_sections():
    # R7
    @click.group()
    @click.option("--timeout", type=int, help_group="Limits")
    @click.option("--profile", help_group="Session")
    @click.option("--debug", is_flag=True)
    def cli(**kw):
        pass

    @cli.command()
    def sync():
        pass

    @cli.command()
    def purge():
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    out = result.output
    assert _headings(out) == ["Options:", "Limits:", "Session:", "Commands:"]


def test_group_with_arguments_and_commands():
    # R7
    @click.group()
    @click.argument("workspace", help="Workspace path.")
    @click.option("--remote", help_group="Sync")
    @click.option("--offline", is_flag=True)
    def cli(**kw):
        pass

    @cli.command()
    def pull():
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    out = result.output
    assert _headings(out) == [
        "Positional arguments:",
        "Options:",
        "Sync:",
        "Commands:",
    ]
    assert "WORKSPACE" not in "".join(_rows(out, "Sync:"))


# R8 ------------------------------------------------------------------------


def test_option_info_dict_help_group():
    # R8
    grouped = click.Option(["--replicas"], type=int, help_group="Scaling")
    info = grouped.to_info_dict()
    assert info["help_group"] == "Scaling"
    plain = click.Option(["--replicas"], type=int)
    assert "help_group" not in plain.to_info_dict()
    expected = plain.to_info_dict()
    expected["help_group"] = "Scaling"
    assert info == expected


def test_command_info_dict_includes_help_group():
    # R8
    @click.command()
    @click.option("--cert", help_group="TLS")
    @click.option("--level", type=int)
    def cli(**kw):
        pass

    info = cli.to_info_dict(click.Context(cli))
    params = {p["name"]: p for p in info["params"]}
    assert params["cert"]["help_group"] == "TLS"
    assert "help_group" not in params["level"]
