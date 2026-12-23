---
version: dart
checked: 3.14
news: https://dart.dev/resources/language/evolution
---
# Dart

The version is the lower bound of `sdk` in `pubspec.yaml`. It decides which syntax compiles, whatever SDK is installed. Raising it is a change of its own.

## Check with
`dart format --output=none --set-exit-if-changed .`, `dart analyze --fatal-infos`, `dart test`. The recommended lints leave these out, and they find real bugs: `unawaited_futures`, `avoid_void_async`, `avoid_dynamic_calls`, `cancel_subscriptions`. Also `strict-casts`, `strict-inference` and `strict-raw-types`.

## Avoid, and do this instead
- **`!` to silence a null error.** Copy the field to a local variable and check it.
- **`late` for something that may not be set yet.** Make it nullable. `late` moves the error from the compiler to the user.
- **`void f() async`.** Nobody can wait for it or catch its errors. Return `Future<void>`.
- **`list.forEach((x) async ...)`.** Nobody waits. Use `for` with `await`, or `Future.wait`.
- **`catch (e) {}`,** or catching everything. Use `on SomeException`, and `rethrow` what you cannot handle. Do not catch `Error`: that is a bug to fix.
- **`dynamic` and `Map<String, dynamic>` beyond the border.** Turn JSON into a class once, where it arrives.
- **Returning `null` for a list, `Future` or `Stream`.** Return an empty one.
- **`StreamSubscription`, `StreamController` or `Timer` without cancel or close.**
- **Heavy work in an `async` function.** It still blocks. Use `Isolate.run()`.
- **`==` without `hashCode`,** and either on a class that can change.
- **A class with only static members.** Use top-level functions.

## Before 3.0
- No records, patterns or sealed classes.

## From 3.0
- `sealed` classes with a `switch` expression for states, without a `default`, so a new state fails to compile.
- Records for several results: `(int, String)`. A class once it has a meaning.
- `if (user case final u?)` checks and names a nullable field.

## From 3.8
- `[?maybe]` adds an element only when it is not null.

## From 3.10
- `.center` instead of `MainAxisAlignment.center` where the type is known. Follow the file you are in.

## From 3.12
- `Point({required this._x})` sets a private field, and callers write `x:`.

## From 3.13
- `class Point(var int x, var int y);` declares fields and constructor at once. Do not convert old classes along the way.

## From 3.14
- `dart migrate` raises the language version and applies the fixes it needs.
