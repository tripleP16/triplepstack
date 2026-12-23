---
version: pypi:fastapi
checked: 0.168.4
news: https://fastapi.tiangolo.com/release-notes/
---
# FastAPI

## Check with
The project's own commands first. Otherwise `ruff check`, `mypy`/`pyright`, and `pytest` (with `TestClient` or `httpx.AsyncClient` + `ASGITransport`).

## Avoid, and do this instead
- **Blocking I/O inside `async def` routes.** Sync database drivers, `requests`, `httpx.get`, or `time.sleep` stall the entire event loop. Use async drivers/`httpx.AsyncClient`, or define the route as plain `def` so FastAPI runs it in the threadpool.
- **Passing request-scoped DB sessions to `BackgroundTasks`.** The dependency tears down and closes the session after the response is sent. Open a fresh session inside the background task.
- **Raw `dict` request bodies.** They bypass schema validation and OpenAPI docs. Define a Pydantic model.
- **`allow_origins=["*"]` with `allow_credentials=True`.** Browsers reject wildcard origins with credentials; list explicit trusted origins.
- **Returning ORM models without `response_model` or explicit schema conversion.** It risks leaking internal columns or triggering lazy-load errors after session close.
- **Checking auth only in a UI or ad-hoc inside some handlers.** Enforce authentication and per-record authorization via FastAPI `Depends(...)` / `Security(...)` dependencies.

## Before 0.93
- Startup and shutdown hooks use `@app.on_event("startup")` / `@app.on_event("shutdown")`.

## From 0.93
- Use an `@asynccontextmanager` `lifespan` parameter on `FastAPI(lifespan=...)` instead of deprecated `@app.on_event`.
- Prefer `Annotated[T, Depends(...)]` so dependency types are reusable across routes and plain function calls.

## From 0.100
- Use Pydantic v2 (`model_validate`, `model_dump`, `ConfigDict`) directly instead of `pydantic.v1` compatibility shims.

## From 0.166
- Lifespan dependencies, `Annotated` entries in `dependencies=[...]`, context-manager dependencies, and built-in request/form payload size limits are natively supported; configure payload limits on public upload/form endpoints.
