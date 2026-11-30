# Option constraints: `conflicts_with` and `requires`

## Context

Click users frequently need to say "these two options cannot be used together"
or "this option only makes sense if that one is also given". Today this has to
be hand-written in every command callback, usually with fragile checks against
`None` that cannot tell an explicit value apart from a default. Issue #509
asks for mutually exclusive options, and issue #2342 asks for options that
depend on other options. This task adds both as declarative constraints on
`click.Option`.

A parameter counts as **given** only when the user actually supplied it: its
value came from the command line or from an environment variable. Defaults,
`default_map` values and prompted values never count as given.

## Public API

```python
click.Option(
    param_decls=None,
    ...,  # all existing parameters unchanged
    conflicts_with: str | collections.abc.Sequence[str] | None = None,
    requires: str | collections.abc.Sequence[str] | None = None,
    **attrs,
)
```

The same keyword arguments are accepted by the `@click.option(...)` decorator
(it forwards them to `Option`).

New public attributes on `click.Option` instances:

- `conflicts_with: tuple[str, ...]`
- `requires: tuple[str, ...]`

Both arguments take **parameter names** (the Python identifier a parameter is
stored under, e.g. `dry_run` for `--dry-run`, or the explicit name in
`@click.option("--json", "as_json")`), never option flags like `--dry-run`.
They may name any parameter of the same command: another option or an
argument.

Violations raise `click.UsageError` (exit code 2). Unknown names raise
`ValueError` when the command is constructed.

**Display names in messages.** Messages refer to parameters the same way other
Click usage errors do:

- an option is shown as each of its declarations (excluding secondary
  `--no-...` style names) in single quotes, joined by `" / "`, in declaration
  order, e.g. `'-o' / '--output'`; a `--color/--no-color` flag is shown as
  `'--color'`;
- an argument is shown as its usage metavar in single quotes: `'SRC'` for a
  required argument named `src`, `'[SRC]'` for an argument with
  `required=False`.

(The tests do not use `show_envvar=True`.)

## Requirements

1. **R1.** If an option that is given lists, in `conflicts_with`, the name of
   another parameter that is also given, the command fails with
   `click.UsageError` (exit code 2, callback not invoked) whose message is
   `<A> cannot be used together with <B>.` where `<A>` is the display name of
   the option declaring the constraint and `<B>` the display name of the other
   parameter. In standalone mode the output ends with the line
   `Error: <A> cannot be used together with <B>.`. If only one of the two is
   given, the command runs normally.
2. **R2.** If an option that is given lists, in `requires`, the name of a
   parameter that is not given, the command fails with `click.UsageError`
   (exit code 2, callback not invoked) whose message is `<A> requires <B>.`
   (output line `Error: <A> requires <B>.`), where `<A>` is the declaring
   option and `<B>` the missing parameter. Every listed name must be given.
   When the declaring option is not given, its `requires` list is not checked.
3. **R3.** A value supplied through an environment variable counts as given,
   both for activating a constraint on the declaring option and for the
   target of `conflicts_with` / `requires`. This includes explicit `envvar=`
   settings and variables derived from `auto_envvar_prefix`.
4. **R4.** A value that comes from a default (`default=`, including flag and
   `multiple` defaults), from the context's `default_map`, or from a prompt
   does not count as given: it neither activates the declaring option's
   constraints, nor triggers a conflict, nor satisfies `requires`.
5. **R5.** Flags, `count` options and `multiple=True` options count as given
   whenever they appear on the command line at least once, regardless of the
   resulting value: a secondary flag such as `--no-cache`, a flag whose value
   equals its default, `-vv`, or one or more `--label x` all count. A
   `multiple=True` option that does not appear (and has no environment value)
   is not given, even if it has a non-empty default.
6. **R6.** Constraints are checked only after all parameters of the command
   have been processed, so the result does not depend on the order of options
   on the command line or on whether the target is declared before or after
   the declaring option. Any error raised while processing parameters (for
   example a type conversion error such as `... is not a valid integer.` or
   `Missing option ...`) is reported instead of a constraint violation, and an
   eager option that exits early (like `--help`, which prints the help page
   starting with `Usage:` and exits with code 0) prevents the checks. A
   constraint violation is reported before the
   `Got unexpected extra argument` error.
7. **R7.** Only one violation is reported. The search order is: options in the
   command's declaration order (top to bottom for decorators, list order for
   `Command(params=[...])`); for each given option, first its
   `conflicts_with` names in listed order, then its `requires` names in listed
   order. The first violation found is raised. Constraints are not implicitly
   symmetric: only the declaring option's lists are checked.
8. **R8.** The target of `conflicts_with` / `requires` may be an argument. An
   argument counts as given when its value came from the command line or its
   environment variable. It is displayed by its metavar as described above,
   e.g. `'[OUT]'` / `'OUT'`.
9. **R9.** When a `Command` (or `Group`, including via the `@click.command` /
   `@click.group` decorators) is constructed with an option whose
   `conflicts_with` or `requires` contains a name that is not the name of one
   of the command's parameters, `ValueError` is raised with the message
   `Option '<name>' lists unknown parameter '<target>' in '<attribute>'.`
   where `<name>` is the declaring option's parameter name, `<target>` the
   unknown name exactly as given and `<attribute>` is `conflicts_with` or
   `requires` (so the message ends in `in 'conflicts_with'.` or
   `in 'requires'.`). Options are checked in declaration order and, for each option,
   `conflicts_with` before `requires`; the first unknown name is reported.
10. **R10.** `conflicts_with` and `requires` accept a single string (treated as
    one name) or a sequence of strings, and are stored on the option as tuples
    (`"x"` becomes `("x",)`, `["a", "b"]` becomes `("a", "b")`). When omitted
    or `None` the attribute is the empty tuple `()` and no constraint applies.
11. **R11.** Constraints are not enforced when the context uses
    `resilient_parsing=True` (as during shell completion), so
    `make_context(..., resilient_parsing=True)` succeeds and completion keeps
    working even when the partially typed command line violates a constraint.

## Examples

```python
import click

@click.command()
@click.option("--json", "as_json", is_flag=True, conflicts_with=["as_csv"])
@click.option("--csv", "as_csv", is_flag=True)
@click.option("--user", requires="password")
@click.option("--password", envvar="PW")
@click.argument("src", required=False)
def cli(as_json, as_csv, user, password, src):
    click.echo("ok")
```

| Invocation | Exit | Last output line |
|---|---|---|
| `cli --csv --json` | 2 | `Error: '--json' cannot be used together with '--csv'.` |
| `cli --json --csv` | 2 | `Error: '--json' cannot be used together with '--csv'.` |
| `cli --user bob` | 2 | `Error: '--user' requires '--password'.` |
| `cli --user bob` with `PW=secret` in the environment | 0 | `ok` |
| `cli --user bob` with `default_map={"password": "x"}` | 2 | `Error: '--user' requires '--password'.` |
| `cli --json` | 0 | `ok` |

An option requiring an argument:

```python
@click.command()
@click.option("--force", is_flag=True, requires=["src"])
@click.argument("src", required=False)
def copy(force, src): ...
```

`copy --force` exits with 2 and `Error: '--force' requires '[SRC]'.`

Unknown names fail at construction:

```python
click.Command("c", params=[click.Option(["--json"], conflicts_with=["cvs"])])
# ValueError: Option 'json' lists unknown parameter 'cvs' in 'conflicts_with'.
```

## Non-goals

- No `conflicts_with` / `requires` on `click.Argument` (arguments can only be
  targets).
- No constraint groups such as "exactly one of" or "at least one of".
- No changes to help output or to `to_info_dict()`.
- Parameters appended to `Command.params` after construction are not
  validated for unknown names.
- No special handling of an option listing its own name.
- No checks across commands (parent/child group parameters).

<!-- CANARY certfactory-090ef8c4-f5c1-4b29-8d36-88e3655acd3d -->
