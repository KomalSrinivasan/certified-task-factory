# Native async command callbacks

## Context

More and more Python libraries are asyncio-first (HTTP clients, database drivers,
cloud SDKs). Users want to write Click commands as `async def` functions and have Click
run them, instead of writing a sync wrapper around `asyncio.run()` for every command
or pulling in a third-party wrapper such as `asyncclick`. This is requested in
pallets/click issue #2033 ("Support async commands") and the many duplicates linked
there.

Right now, if a callback is defined with `async def`, Click calls it, gets back a
coroutine object that is never awaited, and the command silently does nothing (Python
also prints a "coroutine ... was never awaited" `RuntimeWarning`).

This feature makes Click run coroutines returned by callbacks to completion, lets the
application choose how they are run (for example with `trio`, `anyio`, `uvloop`, or an
existing loop in another thread), and keeps `import click` as light as it is today.

## Public API

```python
class Context:
    def __init__(
        self,
        command: Command,
        parent: Context | None = None,
        info_name: str | None = None,
        obj: Any | None = None,
        auto_envvar_prefix: str | None = None,
        default_map: MutableMapping[str, Any] | None = None,
        terminal_width: int | None = None,
        max_content_width: int | None = None,
        resilient_parsing: bool = False,
        allow_extra_args: bool | None = None,
        allow_interspersed_args: bool | None = None,
        ignore_unknown_options: bool | None = None,
        help_option_names: list[str] | None = None,
        token_normalize_func: Callable[[str], str] | None = None,
        color: bool | None = None,
        show_default: bool | None = None,
        async_runner: Callable[[Coroutine[Any, Any, Any]], Any] | None = None,
    ) -> None: ...

    #: Public attribute. The runner used for this context, or None.
    async_runner: Callable[[Coroutine[Any, Any, Any]], Any] | None
```

Like every other `Context` argument, `async_runner` can be given through a command's
`context_settings`, e.g. `@click.command(context_settings={"async_runner": my_runner})`.

No new top-level names are added to the `click` package. Callbacks may simply be
declared with `async def` wherever a callback is accepted today.

## Requirements

1. **R1.** When a callback Click invokes returns a coroutine (for example because it is
   defined with `async def`), Click runs that coroutine to completion before moving on,
   and the coroutine's return value becomes the callback's result. This applies to
   command callbacks, group callbacks (a group's async callback finishes before its
   subcommand runs), and to commands invoked from another callback with
   `ctx.invoke(other_command, ...)` or `ctx.forward(other_command)`, which return the
   awaited value. `command.main(args, standalone_mode=False)` returns the awaited value
   of an async command, and with `CliRunner` the output written by the coroutine
   appears and the exit code is `0`.
2. **R2.** Async callbacks work with `@click.pass_context`, `@click.pass_obj` and
   `@click.make_pass_decorator(...)`; they receive the same arguments as a sync
   callback would. Inside the running coroutine, `click.get_current_context()` returns
   the context of the command whose callback is running.
3. **R3.** `Context.async_runner` is `None` unless set. When it is set (as a `Context`
   argument or through `context_settings`), every coroutine returned by a callback in
   that context is passed to it exactly once, as its only positional argument, instead
   of being run with `asyncio.run()`. Whatever the runner returns is used as the
   callback's result (and is therefore what `main(..., standalone_mode=False)`
   returns). The runner is never called for sync callbacks.
4. **R4.** A sub-context whose `async_runner` is not set inherits the parent context's
   `async_runner`, so a runner set on a group applies to all its subcommands, nested
   at any depth. A subcommand that sets its own `async_runner` in its
   `context_settings` uses that one instead (and its own subcommands inherit it).
5. **R5.** When no `async_runner` is set and an asyncio event loop is already running in
   the current thread, Click raises `RuntimeError` with exactly the message
   `Cannot run async callback: an event loop is already running in this thread.`
   The coroutine is closed before raising: none of its body runs and no
   "was never awaited" `RuntimeWarning` is emitted. With `standalone_mode=False` this
   `RuntimeError` propagates out of `main()`; with `CliRunner` it is
   `result.exception` and the exit code is `1`. This check is not performed when an
   `async_runner` is set: the custom runner is called even if a loop is running.
6. **R6.** A group's result callback (registered with `@group.result_callback()`) may be
   `async def`. It is run to completion like any other callback. It receives the
   already-awaited return value(s) of the subcommand(s) (never coroutine objects): the
   single value for a normal group, a list of values in invoke order for a
   `chain=True` group. Its awaited return value is what
   `main(..., standalone_mode=False)` returns.
7. **R7.** Exceptions raised inside an async callback are handled exactly as if raised
   from a sync callback: `ctx.exit(code)` exits with that code (and nothing else is
   printed), `raise click.UsageError(msg)` prints the usage line (starting with `Usage:`) and
   `Error: <msg>` and
   exits with code `2`, `raise click.ClickException(msg)` prints `Error: <msg>` and
   exits with code `1`, and `raise click.Abort()` prints `Aborted!` and exits with
   code `1`. Other exceptions propagate unchanged with `standalone_mode=False`.
8. **R8.** `import click` does not import `asyncio`. `asyncio` is only imported when a
   coroutine has to be run without a custom `async_runner`; running async callbacks
   with a custom `async_runner` that does not itself use asyncio leaves `asyncio`
   un-imported.

## Examples

```python
import asyncio
import click

@click.command()
@click.option("--name", default="world")
async def greet(name):
    await asyncio.sleep(0)
    click.echo(f"Hello, {name}!")
    return len(name)

greet.main(["--name", "Ada"], standalone_mode=False)
# prints "Hello, Ada!" and returns 3
```

Custom runner, inherited by subcommands:

```python
calls = []

def my_runner(coro):
    calls.append(coro)
    return asyncio.run(coro)

@click.group(context_settings={"async_runner": my_runner})
def cli():
    pass

@cli.command()
async def ping():
    return "pong"

cli.main(["ping"], standalone_mode=False)   # returns "pong"; len(calls) == 1
```

Async result callback:

```python
@click.group(chain=True)
def pipeline():
    pass

@pipeline.result_callback()
async def total(values):
    return sum(values)

@pipeline.command()
async def one():
    return 1

@pipeline.command()
def two():
    return 2

pipeline.main(["one", "two"], standalone_mode=False)   # returns 3
```

Inside a running event loop, without a custom runner:

```python
async def main():
    greet.main(["--name", "Ada"], standalone_mode=False)

asyncio.run(main())
# RuntimeError: Cannot run async callback: an event loop is already running in this thread.
```

## Non-goals

- Async parameter callbacks, async type conversion, async shell completion, or async
  `Context.call_on_close` / resource cleanup callbacks.
- Running async callbacks on an already running event loop (e.g. by nesting loops or
  scheduling a task); users who need this must supply their own `async_runner`.
- An async `Command.main()` / `async_main()` entry point, or making `CliRunner` async.
- Sharing one event loop across several async callbacks of the same invocation: with
  the default runner each coroutine is run with its own `asyncio.run()` call.
- New dependencies (no `anyio`, `trio`, etc.).

<!-- CANARY certfactory-2d8eea9c-9499-42d7-99ce-7a357d13a3e3 -->
