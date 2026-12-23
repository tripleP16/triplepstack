---
version: npm:react through next
checked: 19.3.1
news: https://react.dev/blog
---
# React

## Check with
The project's own scripts first. Otherwise `tsc --noEmit`, `eslint` with `eslint-plugin-react-hooks` (including exhaustive-deps), and component tests with React Testing Library.

## Avoid, and do this instead
- **`useEffect` to derive state or handle user events.** Compute derived values during render; run event logic inside event handlers.
- **`useEffect(async () => ...)`** returns a Promise instead of a cleanup function. Define an `async` function inside the effect and abort stale requests with `AbortController`.
- **Array index as `key`** on lists that can be sorted, filtered, or edited. State attaches to the wrong row. Use a stable id.
- **Mutating state arrays or objects in place** (`push`, `splice`, `sort`). Return a new copy or use `toSorted()` / `toSpliced()`.
- **`dangerouslySetInnerHTML` with untrusted text.** Render text directly, or sanitize it with DOMPurify first.
- **Defining a component inside another component.** It remounts and loses state on every render. Move it to module scope.
- **Fetching without cancellation or a query library.** Stale slow responses overwrite newer state.

## Before 19.0
- Pass refs to custom components with `forwardRef`, and read context with `useContext`.
- Prefer JavaScript default parameters over `defaultProps` on function components.

## From 19.0
- `ref` is a regular prop on function components; do not wrap new components in `forwardRef`.
- `defaultProps` on function components is removed; use default parameter values.
- Use `useActionState`, `useFormStatus`, and `useOptimistic` for form mutations and pending states; use `use()` to read Promises and context conditionally.
- When React Compiler is enabled in the project, skip manual `useMemo` and `useCallback` unless profiling proves a bottleneck.

## From 19.2
- Use `<Activity mode="visible|hidden">` instead of unmounting/hiding tabs when you need to preserve state while cleaning up effects.

## From 19.3
- Use stable `<ViewTransition>` for layout/navigation animations and Fragment refs where needed instead of wrapper `<div>` elements.
