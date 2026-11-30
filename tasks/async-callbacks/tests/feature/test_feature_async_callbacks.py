# CANARY certfactory-2d8eea9c-9499-42d7-99ce-7a357d13a3e3
import functools
import gc
import subprocess
import sys
import types
import warnings

LOOP_MESSAGE = (
    "Cannot run async callback: an event loop is already running in this thread."
)


def _drive(coro):
    """Run a coroutine that never suspends, without asyncio."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value
    coro.close()
    raise AssertionError("coroutine suspended")


def _close_leftover_coroutines(func):
    """Close coroutines created by callbacks defined in ``func`` that are
    still alive, for example because a failed assertion holds a reference.
    """
    prefix = f"{func.__qualname__}.<locals>."

    for obj in gc.get_objects():
        if isinstance(obj, types.CoroutineType) and obj.__qualname__.startswith(
            prefix
        ):
            obj.close()


def _contained(check_unawaited=False):
    """Run the test body so that every coroutine it creates is collected or
    closed before the test ends, and nothing leaks into later tests. With
    ``check_unawaited``, fail if any coroutine was garbage collected without
    being awaited or closed.
    """

    def decorator(func):
        @functools.wraps(func)
        def wrapper():
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")

                try:
                    func()
                finally:
                    gc.collect()
                    _close_leftover_coroutines(func)
                    gc.collect()

            if check_unawaited:
                unawaited = [
                    str(w.message)
                    for w in caught
                    if issubclass(w.category, RuntimeWarning)
                    and "never awaited" in str(w.message)
                ]
                assert not unawaited, unawaited

        return wrapper

    return decorator


@_contained()
def test_async_command_returns_awaited_value():
    # R1
    import asyncio

    import click

    @click.command()
    @click.argument("a", type=int)
    @click.argument("b", type=int)
    async def mul(a, b):
        await asyncio.sleep(0)
        return a * b

    assert mul.main(["6", "7"], standalone_mode=False) == 42


@_contained()
def test_async_command_output_and_exit_code_with_runner():
    # R1
    import asyncio

    import click
    from click.testing import CliRunner

    @click.command()
    @click.option("--times", type=int, default=1)
    async def shout(times):
        for i in range(times):
            await asyncio.sleep(0)
            click.echo(f"line {i}")

    result = CliRunner().invoke(shout, ["--times", "3"])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "line 0\nline 1\nline 2\n"


@_contained()
def test_async_group_callback_finishes_before_subcommand():
    # R1
    import asyncio

    import click
    from click.testing import CliRunner

    events = []

    @click.group()
    async def root():
        events.append("group-start")
        await asyncio.sleep(0)
        events.append("group-end")

    @root.command()
    def leaf():
        events.append("leaf")
        click.echo("leaf ran")

    result = CliRunner().invoke(root, ["leaf"])
    assert result.exit_code == 0
    assert result.output == "leaf ran\n"
    assert events == ["group-start", "group-end", "leaf"]


@_contained()
def test_ctx_invoke_and_forward_of_async_command_return_value():
    # R1
    import asyncio

    import click

    @click.command()
    @click.option("--x", type=int, default=5)
    async def inner(x):
        await asyncio.sleep(0)
        return x + 100

    @click.command()
    @click.option("--x", type=int, default=0)
    @click.pass_context
    def outer(ctx, x):
        return (ctx.invoke(inner, x=x), ctx.forward(inner), ctx.invoke(inner))

    assert outer.main(["--x", "9"], standalone_mode=False) == (109, 109, 105)


@_contained()
def test_async_pass_context_and_current_context():
    # R2
    import asyncio

    import click

    seen = {}

    @click.command()
    @click.option("--level", type=int, default=0)
    @click.pass_context
    async def report(ctx, level):
        await asyncio.sleep(0)
        seen["same"] = click.get_current_context() is ctx
        seen["name"] = ctx.info_name
        return level * 3

    assert report.main(["--level", "4"], prog_name="rep", standalone_mode=False) == 12
    assert seen == {"same": True, "name": "rep"}


@_contained()
def test_async_pass_obj_and_make_pass_decorator():
    # R2
    import asyncio

    import click

    class Store:
        def __init__(self):
            self.items = ["k1"]

    pass_store = click.make_pass_decorator(Store, ensure=True)

    @click.group()
    @click.pass_context
    def app(ctx):
        ctx.obj = Store()

    @app.command()
    @click.argument("item")
    @click.pass_obj
    async def add(store, item):
        await asyncio.sleep(0)
        store.items.append(item)
        return list(store.items)

    @app.command()
    @pass_store
    async def count(store):
        await asyncio.sleep(0)
        return len(store.items)

    assert app.main(["add", "zz"], standalone_mode=False) == ["k1", "zz"]
    assert app.main(["count"], standalone_mode=False) == 1


@_contained()
def test_current_context_in_async_subcommand_is_sub_context():
    # R2
    import click

    names = []

    @click.group()
    def top():
        pass

    @top.command("child-cmd")
    async def child():
        ctx = click.get_current_context()
        names.append((ctx.info_name, ctx.parent.info_name))
        return "ok"

    assert top.main(["child-cmd"], prog_name="topper", standalone_mode=False) == "ok"
    assert names == [("child-cmd", "topper")]


@_contained()
def test_async_runner_default_none_and_context_argument():
    # R3
    import click

    calls = []

    def runner(coro):
        calls.append(coro)
        return _drive(coro)

    async def cb(v):
        return v * 2

    cmd = click.Command("noop", callback=cb, params=[click.Argument(["v"], type=int)])
    assert click.Context(cmd).async_runner is None

    ctx = click.Context(cmd, async_runner=runner)
    assert ctx.async_runner is runner
    ctx.params["v"] = 21

    with ctx:
        assert cmd.invoke(ctx) == 42
    assert len(calls) == 1


@_contained()
def test_async_runner_context_setting_receives_coroutine_once():
    # R3
    import inspect

    import click

    received = []

    def runner(*args, **kwargs):
        received.append((args, kwargs))
        assert inspect.iscoroutine(args[0])
        return _drive(args[0])

    @click.command(context_settings={"async_runner": runner})
    @click.argument("word")
    async def upper(word):
        return word.upper()

    assert upper.main(["quiet"], standalone_mode=False) == "QUIET"
    assert len(received) == 1
    assert len(received[0][0]) == 1
    assert received[0][1] == {}


@_contained()
def test_async_runner_return_value_is_used_and_sync_not_routed():
    # R3
    import click

    calls = []

    def runner(coro):
        calls.append(coro)
        coro.close()
        return "from-runner"

    @click.command(context_settings={"async_runner": runner})
    async def a():
        return "from-callback"

    @click.command(context_settings={"async_runner": runner})
    def s():
        return "sync-value"

    assert a.main([], standalone_mode=False) == "from-runner"
    assert len(calls) == 1
    assert s.main([], standalone_mode=False) == "sync-value"
    assert len(calls) == 1


@_contained()
def test_async_runner_inherited_by_nested_subcommands():
    # R4
    import click

    calls = []

    def runner(coro):
        calls.append(coro)
        return _drive(coro)

    @click.group(context_settings={"async_runner": runner})
    def outer():
        pass

    @outer.group()
    def middle():
        pass

    @middle.command()
    async def deep():
        return click.get_current_context().async_runner is runner

    assert outer.main(["middle", "deep"], standalone_mode=False) is True
    assert len(calls) == 1


@_contained()
def test_async_runner_subcommand_override():
    # R4
    import click

    log = []

    def parent_runner(coro):
        log.append("parent")
        return _drive(coro)

    def child_runner(coro):
        log.append("child")
        return _drive(coro)

    @click.group(context_settings={"async_runner": parent_runner})
    async def base():
        pass

    @base.group(context_settings={"async_runner": child_runner})
    async def sub():
        pass

    @sub.command()
    async def tip():
        return "t"

    @base.command()
    async def plain():
        return "p"

    assert base.main(["sub", "tip"], standalone_mode=False) == "t"
    assert log == ["parent", "child", "child"]
    log.clear()
    assert base.main(["plain"], standalone_mode=False) == "p"
    assert log == ["parent", "parent"]


@_contained(check_unawaited=True)
def test_running_loop_raises_and_closes_coroutine():
    # R5
    import asyncio
    import gc
    import warnings

    import pytest

    import click

    ran = []

    @click.command()
    @click.argument("v")
    async def loop_job(v):
        ran.append(v)
        return v

    async def inside():
        with pytest.raises(RuntimeError) as exc_info:
            loop_job.main(["q1"], standalone_mode=False)
        return str(exc_info.value)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        message = asyncio.run(inside())
        gc.collect()

    assert message == LOOP_MESSAGE
    assert ran == []
    assert not [
        w
        for w in caught
        if issubclass(w.category, RuntimeWarning) and "loop_" in str(w.message)
    ]


@_contained(check_unawaited=True)
def test_running_loop_with_cli_runner_exit_code():
    # R5
    import asyncio
    import gc
    import warnings

    import click
    from click.testing import CliRunner

    @click.group()
    def g():
        pass

    @g.command()
    async def loop_work():
        click.echo("should not print")

    async def inside():
        return CliRunner().invoke(g, ["loop-work"])

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = asyncio.run(inside())
        gc.collect()

    assert result.exit_code == 1
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == LOOP_MESSAGE
    assert "should not print" not in result.output
    assert not [
        w
        for w in caught
        if issubclass(w.category, RuntimeWarning) and "loop_" in str(w.message)
    ]


@_contained(check_unawaited=True)
def test_running_loop_custom_runner_is_still_called():
    # R5, R3
    import asyncio

    import click

    @click.command(context_settings={"async_runner": _drive})
    @click.argument("n", type=int)
    async def sq(n):
        return n * n

    async def inside():
        return sq.main(["12"], standalone_mode=False)

    assert asyncio.run(inside()) == 144


@_contained(check_unawaited=True)
def test_async_result_callback_normal_group():
    # R6
    import asyncio

    import click

    received = []

    @click.group()
    def g():
        pass

    @g.result_callback()
    async def post(value):
        await asyncio.sleep(0)
        received.append(value)
        return f"<{value}>"

    @g.command()
    async def val():
        await asyncio.sleep(0)
        return "inner"

    assert g.main(["val"], standalone_mode=False) == "<inner>"
    assert received == ["inner"]


@_contained(check_unawaited=True)
def test_async_result_callback_chain_receives_awaited_list():
    # R6
    import asyncio

    import click

    received = []

    @click.group(chain=True)
    @click.option("--sep", default="-")
    def chain(sep):
        pass

    @chain.result_callback()
    async def join(values, sep):
        await asyncio.sleep(0)
        received.append(list(values))
        return sep.join(values)

    @chain.command()
    async def x():
        return "X"

    @chain.command()
    def y():
        return "Y"

    @chain.command()
    async def z():
        await asyncio.sleep(0)
        return "Z"

    assert chain.main(["--sep", "+", "z", "y", "x"], standalone_mode=False) == "Z+Y+X"
    assert received == [["Z", "Y", "X"]]


@_contained(check_unawaited=True)
def test_async_result_callback_with_custom_runner():
    # R6
    import click

    calls = []

    def runner(coro):
        calls.append(1)
        return _drive(coro)

    @click.group(context_settings={"async_runner": runner})
    def g():
        pass

    @g.result_callback()
    async def finish(value):
        return (click.get_current_context().info_name, value * 10)

    @g.command()
    def num():
        return 7

    assert g.main(["num"], prog_name="gg", standalone_mode=False) == ("gg", 70)
    assert calls == [1]


@_contained()
def test_async_ctx_exit_code():
    # R7
    import asyncio

    import click
    from click.testing import CliRunner

    @click.command()
    @click.argument("code", type=int)
    async def bye(code):
        await asyncio.sleep(0)
        click.get_current_context().exit(code)

    result = CliRunner().invoke(bye, ["7"])
    assert result.exit_code == 7
    assert result.output == ""

    result = CliRunner().invoke(bye, ["0"])
    assert result.exit_code == 0
    assert result.output == ""


@_contained()
def test_async_usage_and_click_exceptions():
    # R7
    import asyncio

    import click
    from click.testing import CliRunner

    @click.command()
    @click.argument("mode")
    async def fail(mode):
        await asyncio.sleep(0)
        if mode == "usage":
            raise click.UsageError("bad mode value")
        raise click.ClickException("generic failure here")

    result = CliRunner().invoke(fail, ["usage"])
    assert result.exit_code == 2
    assert "Usage:" in result.output
    assert "Error: bad mode value" in result.output

    result = CliRunner().invoke(fail, ["other"])
    assert result.exit_code == 1
    assert result.output == "Error: generic failure here\n"


@_contained()
def test_async_abort_and_plain_exception():
    # R7
    import asyncio

    import pytest

    import click
    from click.testing import CliRunner

    @click.command()
    @click.argument("kind")
    async def stop(kind):
        await asyncio.sleep(0)
        if kind == "abort":
            raise click.Abort()
        raise KeyError("missing-key")

    result = CliRunner().invoke(stop, ["abort"])
    assert result.exit_code == 1
    assert result.output == "Aborted!\n"

    with pytest.raises(KeyError, match="missing-key"):
        stop.main(["boom"], standalone_mode=False)


def _run_isolated(code):
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.strip().splitlines()


@_contained()
def test_custom_runner_keeps_asyncio_unimported():
    # R8
    code = """
import sys
import click
print("asyncio" in sys.modules)

def drive(coro):
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value

@click.command(context_settings={"async_runner": drive})
@click.argument("w")
async def rev(w):
    return w[::-1]

print(rev.main(["stressed"], standalone_mode=False))
print("asyncio" in sys.modules)
"""
    assert _run_isolated(code) == ["False", "desserts", "False"]


@_contained()
def test_asyncio_imported_only_for_default_runner():
    # R8
    code = """
import sys
import click
print("asyncio" in sys.modules)

def drive(coro):
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value

seen = []

@click.group(context_settings={"async_runner": drive})
@click.argument("base", type=int)
async def g(base):
    seen.append(base)

@g.command()
def p():
    return 11

print(g.main(["31", "p"], standalone_mode=False) + seen[0])
print("asyncio" in sys.modules)

@click.command()
async def solo():
    return "solo-done"

print(solo.main([], standalone_mode=False))
print("asyncio" in sys.modules)
"""
    assert _run_isolated(code) == ["False", "42", "False", "solo-done", "True"]
