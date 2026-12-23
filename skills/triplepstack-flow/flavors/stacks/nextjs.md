---
version: npm:next
checked: 16.5.2
news: https://nextjs.org/blog
---
# Next.js

## Check with
The project's own scripts first. Otherwise `next typegen`, `tsc --noEmit`, `eslint` (`eslint-config-next`), `next build`, and integration/E2E tests.

## Avoid, and do this instead
- **Secrets in `NEXT_PUBLIC_*` variables.** Everything prefixed with `NEXT_PUBLIC_` is bundled into browser JavaScript.
- **Unauthenticated Server Actions.** Every `"use server"` function is a public HTTP endpoint: check authentication, authorization, and input schemas inside the action itself.
- **`"use client"` high in the tree.** Keep Server Components as the default and push `"use client"` down to the smallest interactive leaves.
- **Swallowing `redirect()` or `notFound()` inside `try/catch`.** Both throw internal Next.js control-flow errors; call them outside `try/catch` or rethrow navigation errors.
- **Plain `<a href="/...">` for internal navigation.** It causes full page reloads. Use `next/link`.
- **Importing `next/router` in the App Router (`app/`).** Use `next/navigation`.
- **Importing server-only code into Client Components.** Guard server modules with `import "server-only"`.

## Before 15.0
- `fetch()` caches by default (`force-cache`). Pass `{ cache: "no-store" }` or `next: { revalidate }` explicitly when data must stay fresh.
- `cookies()`, `headers()`, `params`, and `searchParams` are synchronous.

## From 15.0
- `cookies()`, `headers()`, `draftMode()`, `params`, and `searchParams` are asynchronous; `await` them.
- `fetch()` and `GET` Route Handlers are uncached by default; opt into caching explicitly.

## From 16.0
- Turbopack is the default bundler and Partial Prerendering (PPR) / `'use cache'` are stable; verify caching boundaries explicitly so user-specific data never leaks into shared caches.
