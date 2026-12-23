---
version: flutter
checked: 3.50
news: https://docs.flutter.dev/release/breaking-changes
---
# Flutter

## Check with
`flutter analyze`, `flutter test`, and golden tests if the project has them. Measure speed only in profile mode on a real, cheap device. For the PR video, record a simulator or device.

## Structure
The official advice: widget → view model → repository → service. Widgets hold no business rules and call no network. Data goes down, events go up. Models are immutable. Use the state and routing packages the project already has.

## Avoid, and do this instead
- **`FutureBuilder(future: load())`, or a stream made in `build`.** It starts again on every rebuild. Create it in `initState` or the view model.
- **Using `context` or `setState` after an `await`.** The screen may be gone. First `if (!context.mounted) return;`, or `if (!mounted) return;` in a `State`.
- **Controllers, focus nodes, timers and subscriptions without `dispose()`.**
- **`_buildHeader()` methods.** They rebuild with the whole screen. Make a small widget with a `const` constructor.
- **`setState` high in the tree.** Move it down to the part that changes.
- **`ListView(children: items.map(...))`** for long lists. Use `ListView.builder`, with `prototypeItem` or `itemExtent`.
- **`shrinkWrap: true` to nest lists.** It lays out every row. Use slivers.
- **`Opacity` in an animation.** Use `FadeTransition` or `AnimatedOpacity`. In `AnimatedBuilder`, pass what does not change as `child`.
- **Rows that move, without a key.** `ValueKey(item.id)`.
- **`MediaQuery.of(context).size`.** It rebuilds on every media change, such as the keyboard. Use `MediaQuery.sizeOf(context)`.
- **Fixed colours, sizes and texts.** Use the theme, let text grow, and use the project's translations.
- **Secrets in the app,** or tokens in `shared_preferences`. Anyone can unpack an app. Keep secrets on the server and tokens in secure storage.

## Tests
Unit tests for view models and repositories with fakes. Widget tests for each state: loading, empty, error, data. A small screen and large text.

## From 3.16
- `PopScope` replaces `WillPopScope`. `TextScaler` replaces `textScaleFactor`.

## From 3.22
- `WidgetState` and `WidgetStateProperty` replace `MaterialState...`.

## From 3.27
- `color.withValues(alpha: 0.5)` replaces `withOpacity(0.5)`.

## From 3.35
- `RadioGroup` holds the value for its radios. `DropdownButtonFormField` takes `initialValue`, not `value`.

## From 3.44
- `onReorderItem` replaces `onReorder`, and already corrects the index. Remove the old `if (newIndex > oldIndex) newIndex--`.

## Before 3.47
- Material comes from `package:flutter/material.dart`. The `material_ui` package needs a newer Flutter.

## From 3.47, before 3.50
- `material_ui` and `cupertino_ui` can already replace the built-in libraries. Use what the project imports. Never both.

## From 3.50
- `package:flutter/material.dart` and `cupertino.dart` are deprecated. New code uses `package:material_ui/material_ui.dart`. Move an existing app in a change of its own: `dart fix --apply --code=migrate_design_widgets`.
