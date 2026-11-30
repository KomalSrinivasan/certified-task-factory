# Command aliases for click groups

## Context

Users of multi-command CLIs built with click have long asked for a built-in way to give a
subcommand extra, usually shorter, names (as in `git co`, `apt rm`, `pip i`) without
registering the same command several times and having it appear repeatedly in `--help`
(issues #28 and #1346). Today the only options are to override `Group.get_command`
by hand or to add the command under each name, which duplicates help entries, gives no
"did you mean" hints for the short names, and breaks code that looks at
`ctx.invoked_subcommand`.

This task adds first-class aliases: extra names registered on a `click.Group` that
dispatch to the same command, are shown once in help next to the command's name, are
validated against collisions, show up in info dicts, are used in "No such command"
suggestions, and work with shell completion.

## Public API

```python
class click.Command:
    def __init__(
        self,
        name: str | None,
        context_settings=None,
        callback=None,
        params=None,
        help=None,
        epilog=None,
        short_help=None,
        options_metavar="[OPTIONS]",
        add_help_option=True,
        no_args_is_help=False,
        hidden=False,
        deprecated=False,
        aliases: collections.abc.Sequence[str] | None = None,  # new
    ) -> None: ...

    aliases: list[str]  # new attribute; empty list when no aliases are given

class click.Group(click.Command):
    def add_command(
        self,
        cmd: click.Command,
        name: str | None = None,
        aliases: collections.abc.Sequence[str] | None = None,  # new
    ) -> None: ...
```

Because `click.command(...)`, `click.group(...)`, `Group.command(...)` and `Group.group(...)`
forward extra keyword arguments to the command class, they all accept `aliases=[...]` too,
e.g. `@cli.command(aliases=["rm", "del"])`.

## Requirements

1. **R1.** A command registered on a group with aliases can be invoked through any of its
   aliases. Invoking an alias runs the same command with the same arguments and options and
   produces the same output and exit code as invoking the command's own name. Aliases can be
   declared with `@group.command(..., aliases=[...])`, or on the command itself
   (`click.command(..., aliases=[...])` / `click.Command(..., aliases=[...])`) and then
   picked up by a plain `group.add_command(cmd)`.
2. **R2.** `Group.add_command(cmd, name=None, aliases=None)`: when `aliases` is `None`, the
   command's own `aliases` attribute is used. When `aliases` is given (including an empty
   list), exactly those aliases are registered for this group and the command's own declared
   aliases are not registered. `name` keeps its existing meaning (the name the command is
   registered under) and can be combined with `aliases`.
3. **R3.** `Group.get_command(ctx, alias)` returns the very same command object as
   `Group.get_command(ctx, name)` for the command's registered name; an unknown name still
   returns `None`. `Group.list_commands(ctx)` keeps returning only the registered command
   names (sorted), never aliases.
4. **R4.** When a subcommand is invoked through an alias, the group's
   `ctx.invoked_subcommand` and the subcommand context's `info_name` are the command's
   registered name, not the alias. Consequently the subcommand's help usage line shows the
   registered name, e.g. `prog rm --help` prints `Usage: prog remove [OPTIONS] ...`.
5. **R5.** In the group's `--help` output, a command with aliases is listed once, in the
   "Commands" section, with the label `<name> (<alias1>, <alias2>, ...)` in place of the plain
   name: aliases are in registration order, separated by `, ` and wrapped in parentheses after
   a single space. The command's short help follows in the second column as usual. Aliases are
   never listed as separate rows. Commands without aliases are listed exactly as before, and
   hidden commands (with their aliases) are not listed at all.
6. **R6.** Registering a command whose name or aliases collide with names already used in the
   group raises `ValueError` at registration time (also when registering through the
   `@group.command(...)` decorator). The checks and their exact messages are, with `{x!r}`
   meaning Python `repr` of the string:
   - an alias equal to an existing command's registered name:
     `Alias {alias!r} for command {name!r} conflicts with existing command {alias!r}.`
   - an alias equal to an alias of a different registered command:
     `Alias {alias!r} for command {name!r} conflicts with an alias of command {other!r}.`
   - a command name equal to an alias of a different registered command:
     `Command name {name!r} conflicts with an alias of command {other!r}.`

   Here `{name}` is the name the new command is being registered under and `{other}` is the
   registered name of the command that owns the conflicting alias. When registration fails,
   the group is left unchanged: the new command and none of its aliases are registered.
7. **R7.** Registering a command under a name that is already registered keeps click's
   existing behaviour of replacing the previous command, and also replaces that name's
   aliases: the previous registration's aliases stop resolving (invoking one is a
   "No such command" error) unless re-declared, and they become free for other commands to
   use. Re-registering under the same name with the same aliases does not raise.
8. **R8.** `Command.to_info_dict(ctx)` includes an `"aliases"` key whose value is the list of
   the command's declared aliases, in order, when it has any; when it has none the key is
   omitted (the dictionary is unchanged from before). In `Group.to_info_dict(ctx)`, the
   `"commands"` mapping is keyed by registered names only (no alias keys), and each entry's
   `"aliases"` key reflects the aliases registered for it in that group (present with the list
   when there are any, omitted otherwise).
9. **R9.** When a subcommand name is not found, the existing usage error (exit code 2) still
   reads `No such command {name!r}.`, but the "did you mean" suggestions are computed from both
   the registered names and the registered aliases. The suggestion formats are unchanged:
   `Did you mean {suggestion!r}?` for one match and `(Did you mean one of: {a!r}, {b!r}?)` for
   several, suggestions sorted alphabetically, appended after a space. For example the error
   line can read `Error: No such command 'dl'. Did you mean 'del'?`.
10. **R10.** Shell completion of subcommand names (for a group, and for chained groups) offers
    an alias of a visible command when the alias starts with the incomplete value but the
    command's registered name does not; when the registered name matches, only the
    registered name is offered (not its aliases). An offered alias has the command's short
    help as its completion help. Aliases of hidden commands are never offered. After an alias
    has been typed, completion continues with that command's parameters exactly as if its
    registered name had been typed.

## Examples

```python
import click

@click.group()
def cli():
    pass

@cli.command(aliases=["rm", "del"])
@click.argument("path")
def remove(path):
    """Remove a thing."""
    click.echo(f"removed {path}")

@cli.command()
def add():
    """Add."""
```

```
$ cli rm a.txt
removed a.txt

$ cli --help
Usage: cli [OPTIONS] COMMAND [ARGS]...

Options:
  --help  Show this message and exit.

Commands:
  add               Add.
  remove (rm, del)  Remove a thing.

$ cli dl
Usage: cli [OPTIONS] COMMAND [ARGS]...
Try 'cli --help' for help.

Error: No such command 'dl'. Did you mean 'del'?
$ echo $?
2
```

```python
@click.command()
def drop():
    pass

cli.add_command(drop, aliases=["rm"])
# ValueError: Alias 'rm' for command 'drop' conflicts with an alias of command 'remove'.

ctx = click.Context(cli)
cli.get_command(ctx, "del") is cli.get_command(ctx, "remove")   # True
cli.list_commands(ctx)                                          # ['add', 'remove']
cli.to_info_dict(ctx)["commands"]["remove"]["aliases"]          # ['rm', 'del']
```

Shell completion of `cli d<TAB>` offers `del`; `cli r<TAB>` offers only `remove`.

## Non-goals

- Aliases defined on the source groups of a `click.CommandCollection` do not need to be shown in
  the collection's help, suggestions, or completion, nor canonicalised to the registered name
  there (dispatching to them through the source's own lookup is fine either way).
- Assigning directly into `Group.commands` does not register aliases.
- Behaviour for an alias equal to the command's own name, or repeated within one aliases list,
  is unspecified; passing a bare string instead of a sequence of strings is unsupported.
- No changes to the parser, option handling, or to commands registered without aliases.

<!-- CANARY certfactory-03524e65-10e1-4a9c-ae83-4a0ba0b88889 -->
