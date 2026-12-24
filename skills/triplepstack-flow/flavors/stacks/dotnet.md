---
version: dotnet
checked: 10
news: https://learn.microsoft.com/dotnet/core/whats-new/
match:
  - "*.csproj"
  - "*.sln"
  - "*.slnx"
  - global.json
---
# .NET and C#

Checked against .NET 10 (LTS) and C# 14.

## Check with
The project's own commands first. Otherwise `dotnet format --verify-no-changes`, `dotnet build -warnaserror`, and `dotnet test`.

## Avoid, and do this instead
- **`.Result`, `.Wait()` or `.GetAwaiter().GetResult()` on a task.** It blocks a thread and can deadlock. `await` it all the way up.
- **`async void`** outside event handlers. Exceptions crash the process and callers cannot await it. Return `Task`.
- **`new HttpClient()` per request.** It exhausts sockets. Use `IHttpClientFactory` or one long-lived client, with a timeout.
- **`FromSqlRaw` / `ExecuteSqlRaw` with interpolated or concatenated values.** Use `FromSql` / `ExecuteSql` with an interpolated string, which EF Core turns into parameters.
- **Not passing the `CancellationToken`** you were given. Pass it to every async call that accepts one.
- **`DateTime.Now` for stored or compared times.** Use `DateTimeOffset.UtcNow`, or inject `TimeProvider` so tests can control time.
- **The null-forgiving `!` to silence nullable warnings.** Check for null, or fix the type.

## Before 8
- `TimeProvider` is not built in: use the `Microsoft.Bcl.TimeProvider` package, or the clock abstraction the project already has.

## From 8
- Keyed services (`AddKeyedSingleton`, `[FromKeyedServices]`) replace hand-written factories that pick an implementation by name.
- A C# 12 primary constructor's parameters are mutable captures. Assign them to `readonly` fields when they must not change.

## From 9
- Lock on a `System.Threading.Lock` instance, not on an `object`. Use `Task.WhenEach` to handle tasks as they finish.

## From 10
- C# 14's `field` keyword reaches a property's backing field from its accessor: use it instead of a hand-written field when the accessor only adds a check.
