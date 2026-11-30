# Option help sections via `help_group`

## Context

Commands with many options produce a long, flat `Options:` list in `--help` that
is hard to scan. Users have long asked for a way to split options into titled
sections such as "Network" or "Logging" in the generated help page
(pallets/click#373). This feature adds a `help_group` setting on options. Each
named group is rendered as its own section in `--help`, after the regular
`Options:` section. Command help already has a `Positional arguments:` section
for documented arguments, and the new sections must work alongside it.

## Public API

```python
click.Option(
    param_decls=None,
    ...,                              # all existing parameters unchanged
    help_group: str | None = None,
    **attrs,
)

@click.option(*param_decls, help_group: str | None = None, **attrs)
```

- `Option.help_group` is a public attribute that holds the value passed in.
  If nothing was passed, it is `None`.
- `Option.to_info_dict()` gets an optional `"help_group"` key (see R8).

## Requirements

**R1.** `click.Option` and the `@click.option` decorator accept a keyword
argument `help_group`. The value is stored unchanged on the option's
`help_group` attribute, and the attribute is `None` when the argument is not
given. Setting `help_group` does not change how the option parses or what value
it passes to the command callback.

**R2.** In `--help` output, every visible option whose `help_group` is a string
is listed in a section for that group, not in the `Options:` section. The
section heading is a line containing only the group string followed by a colon
(`help_group="Network"` gives the heading line `Network:`). The heading has no
indentation and a blank line comes before it. Rows in the section use the same
layout as rows in `Options:`, each indented by two spaces. Options with
`help_group=None` are still listed under the `Options:` heading. All options in
one group go into a single section, even if they were not declared next to each
other.

**R3.** Section order: the `Options:` section comes first. After it, the group
sections appear in the order in which each group is first used by an option, in
the command's parameter declaration order. With decorators, the topmost
`@click.option` counts as declared first. Within any section, options keep
their relative declaration order.

**R4.** The automatically added help option (`--help`, or whatever names
`help_option_names` sets) has no group. It is always listed in the `Options:`
section. This is still true when every other option has a `help_group`, in
which case `Options:` contains only the help option.

**R5.** Hidden options (`hidden=True`) do not appear in any section. A group
whose options are all hidden gets no section, so its heading line does not
appear anywhere in the output.

**R6.** If no visible option is left for the `Options:` section (for example,
the command uses `add_help_option=False` and every visible option has a
`help_group`), the `Options:` heading is not printed. Group sections are still
printed.

**R7.** Existing sections still work. When the command has documented arguments,
the `Positional arguments:` section appears before `Options:` and before every
group section, and arguments are never listed in a group section. For a
`click.Group`, the `Commands:` section appears after the last group section.
The `--help` command exits with code `0`.

**R8.** For an option with a `help_group`, the dictionary returned by
`Option.to_info_dict()` (and the option's entry under `"params"` in
`Command.to_info_dict(ctx)`) contains the key `"help_group"`, set to the group
string. For an option without a group, the `"help_group"` key is not present,
so the dictionary is the same as before this feature.

## Examples

```python
import click

@click.command()
@click.option("--host", help_group="Network", help="Host name.")
@click.option("-v", "--verbose", is_flag=True, help="Verbose.")
@click.option("--port", type=int, help_group="Network", help="Port.")
@click.option("--secret", hidden=True, help_group="Hidden")
@click.option("--log-file", help_group="Logging", help="Log file.")
def tool(**kwargs):
    pass
```

`tool --help` prints:

```
Usage: tool [OPTIONS]

Options:
  -v, --verbose  Verbose.
  --help         Show this message and exit.

Network:
  --host TEXT     Host name.
  --port INTEGER  Port.

Logging:
  --log-file TEXT  Log file.
```

The `Hidden:` section is missing because its only option is hidden.

```python
>>> opt = click.Option(["--port"], type=int, help_group="Network")
>>> opt.help_group
'Network'
>>> opt.to_info_dict()["help_group"]
'Network'
>>> "help_group" in click.Option(["--debug"], is_flag=True).to_info_dict()
False
```

## Non-goals

- Grouping arguments, or putting arguments into option sections.
- Grouping subcommands into several `Commands` sections.
- Translating group titles, or merging a group whose name is the same as a
  built-in heading (such as `"Options"`) into that built-in section.
- Validating `help_group` values (empty strings, non-string values).
- Lining up columns across different sections. Each section is laid out on its
  own.
- Changing usage lines, error messages, or shell completion.

<!-- CANARY certfactory-4bd5c82a-7c57-409f-be74-f651cca731fe -->
