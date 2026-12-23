---
version: python
checked: 3.15
news: https://docs.python.org/3/whatsnew/
---
# Python

The version is the oldest one the project supports, so newer syntax is not allowed even if it runs on your machine.

## Check with
The project's own tools first. Otherwise `ruff check`, `ruff format --check`, `pytest`, and `mypy --strict` or `pyright`. The default rules of ruff miss real bugs. Add at least `B`, `S`, `ASYNC`, `RUF` and `BLE`.

## Avoid, and do this instead
- **`except:` or `except Exception:` that goes on as if nothing happened.** Catch what you can handle. Keep the cause: `raise AppError(...) from error`.
- **A list, dict or call as a default value:** `def f(items=[])`. It is shared between calls. Use `None`.
- **`datetime.utcnow()` and `datetime.now()` without a zone.** Use `datetime.now(timezone.utc)`.
- **A network call without a timeout.** `requests` waits forever by default.
- **SQL or shell commands built from strings.** Pass parameters. For `subprocess`, a list, without `shell=True`.
- **`yaml.load`, `pickle` or `eval` on data from outside.** `yaml.safe_load`, or JSON checked against a model.
- **Float for money.** Use `Decimal`, created from a string.
- **Loose dicts passed around.** A `dataclass`, or the project's model library. Check outside data once, at the border.
- **Files, locks and connections without `with`.**
- **Work at import time,** such as connecting or reading files. Put it in a function.

## Async
- Nothing that blocks: no `requests`, no `time.sleep`. Use an async library or `asyncio.to_thread()`.
- `asyncio.create_task(...)` without keeping the result can be thrown away halfway, and its error is lost.
- Never swallow `CancelledError`.

## Before 3.11
- No longer gets security fixes. Tell the user once.

## From 3.11
- `asyncio.TaskGroup` and `asyncio.timeout()` instead of `gather` and loose tasks. `tomllib` for TOML.

## From 3.12
- `def first[T](items: list[T]) -> T` and `type Pair = tuple[int, int]` instead of `TypeVar` and `TypeAlias`.
- `@override` on methods that replace one of the parent.

## From 3.14
- Annotations are read only when needed, so names of later classes need no quotes.
- `asyncio.get_event_loop()` fails without a running loop. Use `asyncio.run()`.
- On Linux, `multiprocessing` no longer copies the parent (`forkserver`). Pass data to workers explicitly.
- `return`, `break` or `continue` in a `finally` hides errors, and now warns.

## Before 3.15
- `open()` without `encoding="utf-8"` depends on the machine. Pass `encoding="utf-8"`.

## From 3.15
- `open()` uses UTF-8 by default. `lazy import x` for slow imports, instead of importing inside functions. `frozendict` for constant maps.
