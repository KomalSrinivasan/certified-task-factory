# CANARY certfactory-6ed58c55-8ccd-4631-ab83-6d627c98e678
from datetime import timedelta

import pytest

import click
from click.testing import CliRunner

NEGATIVE = "{value!r} is not a valid duration: negative durations are not allowed."
UNKNOWN = "{value!r} is not a valid duration: unknown unit {unit!r}."
DUPLICATE = "{value!r} is not a valid duration: unit {unit!r} given more than once."
ORDER = "{value!r} is not a valid duration: unit {unit!r} must come before {prev!r}."
INVALID = "{value!r} is not a valid duration."
SHORTER = "{value} is shorter than the minimum duration {min}."
LONGER = "{value} is longer than the maximum duration {max}."
EMPTY = "Duration cannot be empty."
CLI_ERROR = "Error: Invalid value for '--timeout'"


def _convert(value, **kwargs):
    return click.Duration(**kwargs).convert(value, None, None)


def _fail_message(value, **kwargs):
    with pytest.raises(click.BadParameter) as exc_info:
        _convert(value, **kwargs)
    return exc_info.value.message


def _make_cli(**kwargs):
    @click.command()
    @click.option("--timeout", type=click.Duration(**kwargs))
    def cli(timeout):
        click.echo(repr(timeout))

    return cli


def _run(args, **kwargs):
    return CliRunner().invoke(_make_cli(**kwargs), args)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("3d", timedelta(days=3)),
        ("7h", timedelta(hours=7)),
        ("45m", timedelta(minutes=45)),
        ("12s", timedelta(seconds=12)),
        ("250ms", timedelta(milliseconds=250)),
    ],
)
def test_single_integer_units(value, expected):
    # R1
    rv = _convert(value)
    assert isinstance(rv, timedelta)
    assert rv == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2.75h", timedelta(hours=2, minutes=45)),
        ("0.5d", timedelta(hours=12)),
        ("1.5ms", timedelta(microseconds=1500)),
        ("2.5m", timedelta(seconds=150)),
    ],
)
def test_single_decimal_units(value, expected):
    # R1
    assert _convert(value) == expected


def test_single_unit_via_cli():
    # R1
    result = _run(["--timeout", "4h"])
    assert result.exit_code == 0, result.output
    assert result.output == f"{timedelta(hours=4)!r}\n"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "2d3h4m5s6ms",
            timedelta(days=2, hours=3, minutes=4, seconds=5, milliseconds=6),
        ),
        ("1h45s", timedelta(hours=1, seconds=45)),
        ("5m250ms", timedelta(minutes=5, milliseconds=250)),
        ("1d30m", timedelta(days=1, minutes=30)),
        ("3h15m", timedelta(hours=3, minutes=15)),
    ],
)
def test_multiple_groups_sum(value, expected):
    # R2
    assert _convert(value) == expected


def test_multiple_groups_via_cli():
    # R2
    result = _run(["--timeout", "6h20m"])
    assert result.exit_code == 0, result.output
    assert result.output == f"{timedelta(hours=6, minutes=20)!r}\n"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("75", timedelta(seconds=75)),
        ("2.5", timedelta(seconds=2.5)),
        ("0", timedelta(0)),
        (" 40 ", timedelta(seconds=40)),
    ],
)
def test_bare_number_is_seconds(value, expected):
    # R3
    assert _convert(value) == expected


def test_surrounding_whitespace_ignored():
    # R3
    assert _convert("  12m\t") == timedelta(minutes=12)
    assert _convert("\n90m ") == timedelta(minutes=90)


def test_bare_number_via_cli():
    # R3
    result = _run(["--timeout", "300"])
    assert result.exit_code == 0, result.output
    assert result.output == f"{timedelta(minutes=5)!r}\n"


def test_timedelta_passthrough_identity():
    # R4
    td = timedelta(hours=3, seconds=7)
    assert _convert(td) is td
    neg = timedelta(seconds=-4)
    assert _convert(neg) is neg


def test_non_string_values_are_stringified():
    # R4
    assert _convert(120) == timedelta(minutes=2)
    assert _convert(0.5) == timedelta(milliseconds=500)


def test_int_default_via_cli():
    # R4
    @click.command()
    @click.option("--timeout", type=click.Duration(), default=120)
    def cli(timeout):
        click.echo(timeout.total_seconds())

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "120.0\n"


@pytest.mark.parametrize("value", ["", "   ", " \t\n"])
def test_empty_rejected(value):
    # R5
    assert _fail_message(value) == EMPTY


def test_empty_via_cli():
    # R5
    result = _run(["--timeout", ""])
    assert result.exit_code == 2
    assert f"{CLI_ERROR}: {EMPTY}" in result.output


@pytest.mark.parametrize("value", ["-1h", "-0.5h", "-15", "-2d3h"])
def test_negative_rejected(value):
    # R6
    assert _fail_message(value) == NEGATIVE.format(value=value)


def test_negative_via_cli():
    # R6
    result = _run(["--timeout=-45m"])
    assert result.exit_code == 2
    assert f"{CLI_ERROR}: {NEGATIVE.format(value='-45m')}" in result.output


@pytest.mark.parametrize(
    ("value", "unit"),
    [("3y", "y"), ("7H", "H"), ("2sec", "sec"), ("1h5mss", "mss"), ("9M", "M")],
)
def test_unknown_unit_rejected(value, unit):
    # R7
    assert _fail_message(value) == UNKNOWN.format(value=value, unit=unit)


def test_unknown_unit_via_cli():
    # R7
    result = _run(["--timeout", "8q"])
    assert result.exit_code == 2
    assert f"{CLI_ERROR}: {UNKNOWN.format(value='8q', unit='q')}" in result.output


@pytest.mark.parametrize(
    ("value", "unit"),
    [("2m2m", "m"), ("1d3h3h", "h"), ("5s10ms20ms", "ms"), ("1h2h", "h")],
)
def test_duplicate_unit_rejected(value, unit):
    # R8
    assert _fail_message(value) == DUPLICATE.format(value=value, unit=unit)


def test_duplicate_unit_via_cli():
    # R8
    result = _run(["--timeout", "4d4d"])
    assert result.exit_code == 2
    expected = DUPLICATE.format(value="4d4d", unit="d")
    assert f"{CLI_ERROR}: {expected}" in result.output


@pytest.mark.parametrize(
    ("value", "unit", "prev"),
    [
        ("10s2m", "m", "s"),
        ("1ms1s", "s", "ms"),
        ("3h1d", "d", "h"),
        ("1d5s2h", "h", "s"),
    ],
)
def test_out_of_order_rejected(value, unit, prev):
    # R9
    assert _fail_message(value) == ORDER.format(value=value, unit=unit, prev=prev)


def test_out_of_order_via_cli():
    # R9
    result = _run(["--timeout", "20s3h"])
    assert result.exit_code == 2
    expected = ORDER.format(value="20s3h", unit="h", prev="s")
    assert f"{CLI_ERROR}: {expected}" in result.output


@pytest.mark.parametrize(
    "value", ["xyz", "2h15", "1m 5s", "+4s", "2..0s", ".75h", "m5", "3h,2m"]
)
def test_malformed_rejected(value):
    # R10
    assert _fail_message(value) == INVALID.format(value=value)


def test_malformed_via_cli():
    # R10
    result = _run(["--timeout", "soon"])
    assert result.exit_code == 2
    assert f"{CLI_ERROR}: {INVALID.format(value='soon')}" in result.output


def test_min_bound():
    # R11
    lo = timedelta(seconds=40)
    assert _fail_message("20s", min=lo) == SHORTER.format(
        value=timedelta(seconds=20), min=lo
    )
    assert _convert("40s", min=lo) == lo
    assert _convert("40000ms", min=lo) == lo
    assert _convert("2h", min=lo) == timedelta(hours=2)


def test_min_bound_timedelta_and_cli():
    # R11
    lo = timedelta(minutes=2)
    small = timedelta(seconds=90)
    assert _fail_message(small, min=lo) == SHORTER.format(value=small, min=lo)
    result = _run(["--timeout", "1m"], min=lo)
    assert result.exit_code == 2
    expected = SHORTER.format(value=timedelta(minutes=1), min=lo)
    assert f"{CLI_ERROR}: {expected}" in result.output


def test_max_bound():
    # R12
    hi = timedelta(hours=2)
    assert _fail_message("3h", max=hi) == LONGER.format(
        value=timedelta(hours=3), max=hi
    )
    assert _convert("2h", max=hi) == hi
    assert _convert("120m", max=hi) == hi
    assert _convert("7s", max=hi) == timedelta(seconds=7)


def test_max_bound_timedelta_and_cli():
    # R12
    hi = timedelta(days=1)
    big = timedelta(days=1, seconds=1)
    assert _fail_message(big, max=hi) == LONGER.format(value=big, max=hi)
    result = _run(["--timeout", "25h"], max=hi)
    assert result.exit_code == 2
    expected = LONGER.format(value=timedelta(hours=25), max=hi)
    assert f"{CLI_ERROR}: {expected}" in result.output


def test_info_dict_defaults():
    # R13
    assert click.Duration().to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": None,
        "max": None,
    }


def test_info_dict_with_bounds():
    # R13
    lo = timedelta(seconds=3)
    hi = timedelta(hours=4)
    assert click.Duration(min=lo, max=hi).to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": lo,
        "max": hi,
    }
    assert click.Duration(max=hi).to_info_dict()["min"] is None


def test_metavar_in_option_help():
    # R14
    result = _run(["--help"])
    assert result.exit_code == 0
    assert "--timeout DURATION" in result.output


def test_metavar_in_argument_usage():
    # R14
    @click.command()
    @click.argument("span", type=click.Duration())
    def cli(span):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    usage = result.output.splitlines()[0]
    assert usage.split()[-1] == "DURATION"
