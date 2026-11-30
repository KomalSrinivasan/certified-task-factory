# CANARY certfactory-03524e65-10e1-4a9c-ae83-4a0ba0b88889
import pytest

import click
from click.testing import CliRunner


def _make_pkg_cli():
    @click.group()
    def pkg():
        pass

    @pkg.command(aliases=["i", "in"])
    @click.argument("name")
    @click.option("--force", is_flag=True)
    def install(name, force):
        """Install a package."""
        click.echo(f"install:{name}:{force}")

    @pkg.command()
    def status():
        """Show status."""
        click.echo("status")

    return pkg


def _commands_section(output):
    return output.split("Commands:", 1)[1]


def _completions(cli, args, incomplete):
    from click.shell_completion import ShellComplete

    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    return [c.value for c in comp.get_completions(args, incomplete)]


def _completion_items(cli, args, incomplete):
    from click.shell_completion import ShellComplete

    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    return comp.get_completions(args, incomplete)


# ---------------------------------------------------------------- R1


def test_alias_via_group_command_decorator_dispatches():
    # R1
    cli = _make_pkg_cli()
    runner = CliRunner()
    for token in ["install", "i", "in"]:
        result = runner.invoke(cli, [token, "requests", "--force"])
        assert result.exit_code == 0, result.output
        assert result.output == "install:requests:True\n"


def test_alias_declared_on_command_then_add_command():
    # R1
    @click.group()
    def vcs():
        pass

    @click.command(aliases=["co"])
    @click.argument("branch")
    def checkout(branch):
        click.echo(f"checked out {branch}")

    vcs.add_command(checkout)
    result = CliRunner().invoke(vcs, ["co", "feature-x"])
    assert result.exit_code == 0, result.output
    assert result.output == "checked out feature-x\n"


def test_alias_on_command_class_constructor():
    # R1
    def cb():
        click.echo("synced")

    cmd = click.Command("sync", callback=cb, aliases=["sy"])
    group = click.Group("repo")
    group.add_command(cmd)
    result = CliRunner().invoke(group, ["sy"])
    assert result.exit_code == 0
    assert result.output == "synced\n"


# ---------------------------------------------------------------- R2


def test_add_command_aliases_parameter_registers_aliases():
    # R2
    @click.group()
    def tool():
        pass

    @click.command()
    def build():
        click.echo("built")

    tool.add_command(build, aliases=["b", "mk"])
    runner = CliRunner()
    for token in ["b", "mk"]:
        result = runner.invoke(tool, [token])
        assert result.exit_code == 0
        assert result.output == "built\n"


def test_add_command_aliases_parameter_overrides_declared_aliases():
    # R2
    @click.group()
    def tool():
        pass

    @click.command(aliases=["x1"])
    def clean():
        click.echo("cleaned")

    tool.add_command(clean, aliases=["cl"])
    runner = CliRunner()
    assert runner.invoke(tool, ["cl"]).output == "cleaned\n"
    result = runner.invoke(tool, ["x1"])
    assert result.exit_code == 2
    assert "No such command 'x1'." in result.output


def test_add_command_with_name_and_aliases():
    # R2
    @click.group()
    def tool():
        pass

    @click.command(aliases=["zz"])
    def original():
        click.echo("ran")

    tool.add_command(original, name="go", aliases=["g"])
    runner = CliRunner()
    assert runner.invoke(tool, ["go"]).output == "ran\n"
    assert runner.invoke(tool, ["g"]).output == "ran\n"
    assert runner.invoke(tool, ["zz"]).exit_code == 2


def test_add_command_empty_aliases_registers_none():
    # R2
    @click.group()
    def tool():
        pass

    @click.command(aliases=["ls"])
    def listing():
        click.echo("listed")

    @click.command()
    def print_working():
        click.echo("printed")

    tool.add_command(listing, aliases=[])
    tool.add_command(print_working, aliases=["pw"])
    runner = CliRunner()
    assert runner.invoke(tool, ["listing"]).output == "listed\n"
    assert runner.invoke(tool, ["ls"]).exit_code == 2
    assert runner.invoke(tool, ["pw"]).output == "printed\n"


# ---------------------------------------------------------------- R3


def test_get_command_resolves_alias_to_same_object():
    # R3
    cli = _make_pkg_cli()
    ctx = click.Context(cli)
    primary = cli.get_command(ctx, "install")
    assert primary is not None
    assert cli.get_command(ctx, "i") is primary
    assert cli.get_command(ctx, "in") is primary
    assert cli.get_command(ctx, "inst") is None


def test_list_commands_excludes_aliases():
    # R3
    cli = _make_pkg_cli()
    ctx = click.Context(cli)
    assert cli.list_commands(ctx) == ["install", "status"]
    assert cli.get_command(ctx, "in") is cli.get_command(ctx, "install")


# ---------------------------------------------------------------- R4


def test_invoked_subcommand_is_primary_name():
    # R4
    seen = []

    @click.group()
    @click.pass_context
    def app(ctx):
        seen.append(ctx.invoked_subcommand)

    @app.command(aliases=["up"])
    @click.pass_context
    def upgrade(ctx):
        seen.append(ctx.info_name)

    result = CliRunner().invoke(app, ["up"])
    assert result.exit_code == 0, result.output
    assert seen == ["upgrade", "upgrade"]


def test_subcommand_help_usage_shows_primary_name():
    # R4
    cli = _make_pkg_cli()
    result = CliRunner().invoke(cli, ["in", "--help"], prog_name="pkg")
    assert result.exit_code == 0
    assert "Usage: pkg install [OPTIONS] NAME" in result.output


# ---------------------------------------------------------------- R5


def test_help_lists_command_once_with_aliases():
    # R5
    cli = _make_pkg_cli()
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    lines = _commands_section(result.output).strip().splitlines()
    assert len(lines) == 2
    assert lines[0].split()[:3] == ["install", "(i,", "in)"]
    assert lines[0].strip().startswith("install (i, in)")
    assert lines[0].strip().endswith("Install a package.")
    assert lines[1].split() == ["status", "Show", "status."]


def test_help_alias_order_is_registration_order():
    # R5
    @click.group()
    def svc():
        pass

    @click.command()
    def restart():
        """Restart it."""

    svc.add_command(restart, aliases=["rs", "bounce", "kick"])
    result = CliRunner().invoke(svc, ["--help"])
    assert "  restart (rs, bounce, kick)  Restart it." in result.output


def test_help_hidden_command_with_aliases_not_listed():
    # R5, R1
    @click.group()
    def svc():
        pass

    @svc.command(aliases=["dbg"], hidden=True)
    def debug():
        """Debug it."""

    @svc.command()
    def run():
        """Run it."""

    result = CliRunner().invoke(svc, ["--help"])
    section = _commands_section(result.output)
    assert "debug" not in section
    assert "dbg" not in section
    assert "run" in section
    # the hidden command is still reachable through its alias
    assert CliRunner().invoke(svc, ["dbg"]).exit_code == 0


# ---------------------------------------------------------------- R6


def test_alias_conflicting_with_command_name_raises():
    # R6
    @click.group()
    def g():
        pass

    @g.command()
    def ship():
        pass

    with pytest.raises(ValueError) as exc_info:

        @g.command(aliases=["ship"])
        def deploy():
            pass

    assert str(exc_info.value) == (
        "Alias 'ship' for command 'deploy' conflicts with existing command 'ship'."
    )


def test_alias_conflicting_with_other_alias_raises():
    # R6
    @click.group()
    def g():
        pass

    @g.command(aliases=["lg", "hist"])
    def log():
        pass

    @click.command()
    def history():
        pass

    with pytest.raises(ValueError) as exc_info:
        g.add_command(history, aliases=["hist"])

    assert str(exc_info.value) == (
        "Alias 'hist' for command 'history' conflicts with an alias of command 'log'."
    )


def test_command_name_conflicting_with_alias_raises():
    # R6
    @click.group()
    def g():
        pass

    @g.command(aliases=["pub"])
    def publish():
        pass

    @click.command()
    def pub():
        pass

    with pytest.raises(ValueError) as exc_info:
        g.add_command(pub)

    assert str(exc_info.value) == (
        "Command name 'pub' conflicts with an alias of command 'publish'."
    )


def test_failed_registration_leaves_group_unchanged():
    # R6
    @click.group()
    def g():
        pass

    @g.command(aliases=["t"])
    def test():
        click.echo("testing")

    @click.command()
    def tag():
        click.echo("tagging")

    with pytest.raises(ValueError):
        g.add_command(tag, aliases=["tg", "t"])

    ctx = click.Context(g)
    assert g.list_commands(ctx) == ["test"]
    assert g.get_command(ctx, "tg") is None
    assert g.get_command(ctx, "tag") is None
    assert CliRunner().invoke(g, ["t"]).output == "testing\n"


# ---------------------------------------------------------------- R7


def test_reregister_same_name_replaces_aliases():
    # R7
    @click.group()
    def g():
        pass

    @click.command()
    def fetch():
        click.echo("fetch-v1")

    @click.command("fetch")
    def fetch2():
        click.echo("fetch-v2")

    g.add_command(fetch, aliases=["fe", "get"])
    g.add_command(fetch2, aliases=["pull"])
    runner = CliRunner()
    assert runner.invoke(g, ["pull"]).output == "fetch-v2\n"
    assert runner.invoke(g, ["fetch"]).output == "fetch-v2\n"
    result = runner.invoke(g, ["get"])
    assert result.exit_code == 2
    assert "No such command 'get'." in result.output


def test_reregister_same_command_same_aliases_no_error():
    # R7
    @click.group()
    def g():
        pass

    @click.command()
    def move():
        click.echo("moved")

    g.add_command(move, aliases=["mv"])
    g.add_command(move, aliases=["mv"])
    result = CliRunner().invoke(g, ["--help"])
    assert result.output.count("move (mv)") == 1
    assert CliRunner().invoke(g, ["mv"]).output == "moved\n"


def test_freed_alias_can_be_reused_after_replacement():
    # R7
    @click.group()
    def g():
        pass

    @click.command()
    def merge():
        click.echo("merged")

    @click.command("merge")
    def merge2():
        click.echo("merged2")

    @click.command()
    def mirror():
        click.echo("mirrored")

    g.add_command(merge, aliases=["mi"])
    g.add_command(merge2, aliases=[])
    g.add_command(mirror, aliases=["mi"])
    assert CliRunner().invoke(g, ["mi"]).output == "mirrored\n"


# ---------------------------------------------------------------- R8


def test_command_info_dict_includes_aliases():
    # R8
    cmd = click.Command("export", aliases=["ex", "out"])
    info = cmd.to_info_dict(click.Context(cmd))
    assert info["aliases"] == ["ex", "out"]
    assert info["name"] == "export"


def test_group_info_dict_subcommand_aliases():
    # R8
    cli = _make_pkg_cli()
    info = cli.to_info_dict(click.Context(cli))
    assert sorted(info["commands"]) == ["install", "status"]
    assert info["commands"]["install"]["aliases"] == ["i", "in"]
    assert "aliases" not in info["commands"]["status"]


def test_group_info_dict_uses_group_registered_aliases():
    # R8
    @click.group()
    def g():
        pass

    @click.command(aliases=["old"])
    def renew():
        pass

    g.add_command(renew, aliases=["rn"])
    info = g.to_info_dict(click.Context(g))
    assert info["commands"]["renew"]["aliases"] == ["rn"]


def test_group_info_dict_omits_aliases_when_group_registers_none():
    # R8
    @click.group()
    def g():
        pass

    @click.command(aliases=["old"])
    def renew():
        pass

    g.add_command(renew, aliases=[])
    info = g.to_info_dict(click.Context(g))
    assert "aliases" not in info["commands"]["renew"]
    assert renew.to_info_dict(click.Context(renew))["aliases"] == ["old"]


# ---------------------------------------------------------------- R9


def test_did_you_mean_suggests_alias():
    # R9
    cli = _make_pkg_cli()
    result = CliRunner().invoke(cli, ["inn"])
    assert result.exit_code == 2
    assert "Error: No such command 'inn'. Did you mean 'in'?" in result.output


def test_did_you_mean_lists_alias_and_names_sorted():
    # R9
    @click.group()
    def g():
        pass

    @g.command(aliases=["stats"])
    def report():
        pass

    @g.command()
    def state():
        pass

    result = CliRunner().invoke(g, ["stat"])
    assert result.exit_code == 2
    assert (
        "Error: No such command 'stat'. (Did you mean one of: 'state', 'stats'?)"
        in result.output
    )


# ---------------------------------------------------------------- R10


def test_completion_offers_alias_when_primary_does_not_match():
    # R10
    @click.group()
    def g():
        pass

    @g.command(aliases=["ci", "save"])
    def commit():
        """Record changes."""

    @g.command()
    def show():
        """Show things."""

    items = _completion_items(g, [], "s")
    assert [i.value for i in items] == ["save", "show"]
    assert items[0].help == "Record changes."


def test_completion_prefers_primary_name_over_alias():
    # R10
    @click.group()
    def g():
        pass

    @g.command(aliases=["ci", "co"])
    def commit():
        pass

    assert _completions(g, [], "c") == ["commit"]
    assert _completions(g, [], "co") == ["commit"]
    assert _completions(g, [], "ci") == ["ci"]


def test_completion_hidden_command_alias_not_offered():
    # R10
    @click.group()
    def g():
        pass

    @g.command(aliases=["xp"], hidden=True)
    def secret():
        pass

    @g.command(aliases=["xv"])
    def visible():
        pass

    assert _completions(g, [], "x") == ["xv"]


def test_completion_after_alias_completes_subcommand_options():
    # R10
    cli = _make_pkg_cli()
    assert _completions(cli, ["i"], "--f") == ["--force"]
