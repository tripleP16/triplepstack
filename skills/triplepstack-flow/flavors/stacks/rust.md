---
version: rust
checked: 1.92
news: https://blog.rust-lang.org/releases/
match:
  - Cargo.toml
---
# Rust

## Check with
The project's own commands first. Otherwise `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, and `cargo test`.

## Avoid, and do this instead
- **`.unwrap()` / `.expect()` on input, I/O or parsing outside tests.** A bad value panics the whole process. Return the error with `?` and add context (`anyhow::Context`, or a `thiserror` enum in a library).
- **Blocking calls inside `async fn`** (`std::fs`, `std::thread::sleep`, a sync HTTP client). They stall the runtime's worker. Use `tokio::fs` / `tokio::time::sleep`, or `tokio::task::spawn_blocking`.
- **Holding a `std::sync::Mutex` guard across `.await`.** It can deadlock and makes the future `!Send`. Drop the guard before awaiting, or use `tokio::sync::Mutex`.
- **SQL built with `format!`.** Bind parameters (`sqlx::query!`, `.bind()`), never interpolate values.
- **`as` casts between integer sizes.** They truncate silently. Use `TryFrom` / `try_into()` and handle the error.
- **`unsafe` without a `// SAFETY:` comment** saying which invariant holds. Prefer a safe API; if not, keep the block minimal and test the invariant.

## Before 1.75
- `async fn` in a trait needs the `async-trait` crate on this compiler.

## From 1.75
- `async fn` in traits works natively for generic (static) use. Keep `async-trait` only where the trait is used as `dyn Trait`.

## Before 1.80
- `LazyLock` and `LazyCell` are not in std yet: keep the project's `once_cell` or `lazy_static`.

## From 1.80
- Use `std::sync::LazyLock` / `std::cell::LazyCell` for lazily built values instead of adding `once_cell` or `lazy_static`.

## From 1.85
- Edition 2024 exists: in it `std::env::set_var` and `remove_var` are `unsafe`, `extern` blocks must be `unsafe extern`, and `gen` is reserved. Do not change the crate's edition inside an unrelated change.
