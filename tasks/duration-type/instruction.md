# Add a `click.Duration` parameter type

## Context

CLI tools often take time spans: timeouts, retry intervals, cache lifetimes,
retention windows. Today every Click user has to parse strings such as `90s`
or `1h30m` by hand in a callback or a custom `ParamType`, and each tool ends
up with its own slightly different grammar and error messages. Issue
[#603](https://github.com/pallets/click/issues/603) asks for a built-in
parameter type that converts human-friendly duration strings into
`datetime.timedelta` objects, with optional lower and upper bounds, in the
same spirit as `click.DateTime`, `click.IntRange` and `click.FloatRange`.

## Public API

```python
click.Duration(min: datetime.timedelta | None = None,
               max: datetime.timedelta | None = None)
```

- `click.Duration` is a subclass of `click.ParamType` and is exported from the
  top-level `click` package. Use an instance as `type=` on options and arguments.
- `Duration.convert(value, param, ctx)` returns a `datetime.timedelta`, or
  raises `click.BadParameter`.
- `Duration.name` is `"duration"`.

## Requirements

Grammar: a duration string is one or more `<number><unit>` groups written
next to each other with no separators. `<number>` is one or more ASCII digits,
optionally followed by `.` and one or more digits (for example `2`, `1.5`,
`0.25`). `<unit>` is one of `d` (days), `h` (hours), `m` (minutes), `s`
(seconds), `ms` (milliseconds). Units are case-sensitive.

Error reporting: every rejected value raises `click.BadParameter` whose
message is exactly the string given in the requirement. In `{value!r}`
placeholders, `value` is the original value passed in (before any whitespace
stripping), formatted with Python `repr()`; `{unit!r}` and `{prev!r}` are the
unit text, also formatted with `repr()`. When the value comes from the command
line, the command exits with code 2 and the output contains
`Error: Invalid value for '<param>': <message>`, where `<param>` is how Click
normally names the parameter (for example `'--timeout'`).

1. **R1.** A value consisting of a single group with any of the units `d`,
   `h`, `m`, `s`, `ms` converts to the `timedelta` of that many days, hours,
   minutes, seconds or milliseconds. Decimal numbers are allowed (for example
   `0.25d` is 6 hours, `2.5ms` is 2500 microseconds).
2. **R2.** A value with several groups converts to the sum of the groups,
   provided units appear in strictly descending order of size
   (`d`, `h`, `m`, `s`, `ms`). Any subset of units may be used, e.g. `3d15s`.
3. **R3.** A bare number with no unit, when it is the entire value, is a
   number of seconds (integer or decimal). Leading and trailing whitespace
   around the whole value is ignored for all string inputs.
4. **R4.** A value that is already a `datetime.timedelta` is returned
   unchanged (the same object), without being re-parsed. Any other non-string
   value (for example an `int` or `float` default) is converted with `str()`
   and then parsed, so `default=45` means 45 seconds.
5. **R5.** A value that is empty or only whitespace is rejected with the
   message `Duration cannot be empty.`
6. **R6.** A value whose first non-whitespace character is `-` is rejected
   with the message
   `{value!r} is not a valid duration: negative durations are not allowed.`
   (e.g. `'-3m' is not a valid duration: negative durations are not allowed.`)
7. **R7.** A group whose unit (the run of ASCII letters following the number)
   is not exactly one of `d`, `h`, `m`, `s`, `ms` is rejected with the message
   `{value!r} is not a valid duration: unknown unit {unit!r}.`
   (e.g. `'4w' is not a valid duration: unknown unit 'w'.`). Since units are
   case-sensitive, `2D` reports unknown unit `'D'`.
8. **R8.** A unit that appears more than once is rejected with the message
   `{value!r} is not a valid duration: unit {unit!r} given more than once.`
   where `unit` is the repeated unit.
9. **R9.** A unit that appears after a smaller unit is rejected with the
   message
   `{value!r} is not a valid duration: unit {unit!r} must come before {prev!r}.`
   where `unit` is the offending unit and `prev` is the unit of the group
   immediately before it.
10. **R10.** Any other malformed value is rejected with the message
    `{value!r} is not a valid duration.` This includes text that does not
    start with a number, a bare number followed by or following other groups
    (e.g. `1h30`), whitespace between groups, a leading `+`, and malformed
    numbers such as `1..5h` or `.5h`.
11. **R11.** When `min` is set, a converted duration shorter than `min` is
    rejected with the message
    `{value} is shorter than the minimum duration {min}.` where both are
    formatted with `str()` of the `timedelta` (e.g.
    `0:00:05 is shorter than the minimum duration 0:00:10.`). A duration equal
    to `min` is accepted. Bounds apply to `timedelta` inputs too.
12. **R12.** When `max` is set, a converted duration longer than `max` is
    rejected with the message
    `{value} is longer than the maximum duration {max}.` formatted the same
    way. A duration equal to `max` is accepted. Bounds apply to `timedelta`
    inputs too.
13. **R13.** `to_info_dict()` returns exactly
    `{"param_type": "Duration", "name": "duration", "min": <min>, "max": <max>}`
    where `<min>` and `<max>` are the constructor arguments (`None` when not
    given).
14. **R14.** The metavar is `DURATION`: an option `--timeout` with this type
    is shown as `--timeout DURATION` in `--help`, and an argument with this
    type is shown as `DURATION` in the usage line.

Errors are checked left to right through the value: the first problem found
determines the message. A repeated unit is reported as R8, not R9.

## Examples

```python
import click
from datetime import timedelta

d = click.Duration()
d.convert("1h30m", None, None)   # timedelta(hours=1, minutes=30)
d.convert("90s", None, None)     # timedelta(seconds=90)
d.convert("2d", None, None)      # timedelta(days=2)
d.convert("1.5h", None, None)    # timedelta(hours=1, minutes=30)
d.convert("500ms", None, None)   # timedelta(milliseconds=500)
d.convert("90", None, None)      # timedelta(seconds=90)

d.convert("-5s", None, None)     # BadParameter: '-5s' is not a valid duration: negative durations are not allowed.
d.convert("1x", None, None)      # BadParameter: '1x' is not a valid duration: unknown unit 'x'.
d.convert("1h1h", None, None)    # BadParameter: '1h1h' is not a valid duration: unit 'h' given more than once.
d.convert("30m1h", None, None)   # BadParameter: '30m1h' is not a valid duration: unit 'h' must come before 'm'.
d.convert("abc", None, None)     # BadParameter: 'abc' is not a valid duration.

b = click.Duration(min=timedelta(seconds=10), max=timedelta(hours=1))
b.convert("5s", None, None)      # BadParameter: 0:00:05 is shorter than the minimum duration 0:00:10.
b.convert("61m", None, None)     # BadParameter: 1:01:00 is longer than the maximum duration 1:00:00.
```

```python
@click.command()
@click.option("--timeout", type=click.Duration(), default="30s")
def cli(timeout):
    click.echo(timeout.total_seconds())
```

```
$ cli --timeout 2m
120.0
$ cli --timeout 2x
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--timeout': '2x' is not a valid duration: unknown unit 'x'.
```

## Non-goals

- Units larger than days (weeks, months, years) or smaller than milliseconds.
- ISO 8601 durations (`PT1H30M`), colon formats (`1:30:00`), or spelled-out
  units (`5 minutes`).
- Separators or whitespace between groups.
- Negative durations, clamping to the bounds, or open (exclusive) bounds.
- Formatting a `timedelta` back into the duration grammar.
- Shell completion for durations.

<!-- CANARY certfactory-6ed58c55-8ccd-4631-ab83-6d627c98e678 -->
