---
version: go
checked: 1.26
news: https://go.dev/doc/devel/release
---
# Go

## Check with
The project's own commands first. Otherwise `go vet ./...`, `go test -race ./...`, and `golangci-lint run` if installed.

## Avoid, and do this instead
- **Ignoring errors** (`_ = ...` on writes, closes, or I/O). Handle or wrap them: `fmt.Errorf("load order %s: %w", id, err)`.
- **`http.Get` / `http.Post` / `http.DefaultClient`.** It has no timeout and can hang forever. Use an explicit `http.Client{Timeout: ...}` with `http.NewRequestWithContext`.
- **Building SQL with `fmt.Sprintf` or `+`.** Pass query arguments with placeholders (`$1` / `?`).
- **`defer` inside a loop.** Deferred calls wait until the function returns, leaking files, locks, or rows. Extract a helper function or close explicitly per iteration.
- **`context.TODO()` in production code.** Accept `ctx context.Context` as the first parameter and propagate it.
- **Unbounded goroutines without lifecycle cancellation.** Bound concurrency (worker pool or `errgroup.SetLimit`) and respect `ctx.Done()`.
- **Format errors with `%v` or `%s` when callers inspect them.** Use `%w` so `errors.Is` and `errors.As` work.

## Before 1.22
- Loop variables are shared across iterations; shadow `v := v` before launching closures or goroutines inside a `for` loop.

## From 1.22
- `for` loop variables are per-iteration, `for i := range n` is built in, and `http.ServeMux` supports method and path patterns such as `"GET /orders/{id}"`.

## Before 1.23
- `time.After` inside a loop leaks timers until they fire; use `time.NewTimer` and stop it.

## From 1.23
- `time.After` and `time.Ticker` are garbage-collected when unreferenced. Use `slices` / `maps` iterators and `iter.Seq` where appropriate.

## From 1.24
- Use `omitzero` in JSON struct tags for zero-value omission, `os.Root` to prevent path traversal on filesystem operations, and `b.Loop()` in benchmarks.

## From 1.26
- `new(expr)` allocates and initializes a pointer in one expression (e.g., `new(42)` for `*int`), and self-referential generic type constraints are supported.
