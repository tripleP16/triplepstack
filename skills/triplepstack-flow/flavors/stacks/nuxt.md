---
version: npm:nuxt
checked: 4.7.1
news: https://nuxt.com/docs/getting-started/upgrade
---
# Nuxt

## Check with
`nuxt typecheck`, `nuxt build`, and `@nuxt/eslint` (set `NODE_OPTIONS=--max-old-space-size=4096` in CI when using type-checked `projectService` rules to avoid Node's ~2 GB OOM). Open the page in both light and dark `prefers-color-scheme` (and with JavaScript off), and look for hydration warnings in the browser console.

## Avoid, and do this instead
- **`ref()` or `reactive()` outside a function, in a composable, store or util.** The server shares it, so one visitor sees the data of the one before. Use `useState('key', () => ...)` or Pinia.
- **`await $fetch()` at the top of a component.** It runs on the server and again in the browser. Use `useFetch` or `useAsyncData` for the first load, and `$fetch` for clicks and forms.
- **`useFetch` inside a click handler or a plain function.** Use `$fetch`.
- **Side effects inside `useAsyncData`,** such as filling a store. Use `callOnce`.
- **`useAsyncData` in your own composable without a key.** Every caller shares one result. Build the key from the input.
- **`window`, `localStorage` or `document` during setup.** Use `onMounted` or `<ClientOnly>`. If the server needs the value too, `useCookie`.
- **Mutating SSR-rendered `useState` (such as theme state) inside `app:mounted`.** `app:mounted` fires while async `<Suspense>` layouts and pages are still hydrating, causing class hydration mismatches that production Vue leaves stuck. Run post-hydration state updates in `app:suspense:resolve`.
- **Storing theme choice only in `localStorage`.** Reloads flash the opposite OS `prefers-color-scheme` palette or toggle state before JS runs. Mirror the resolved theme to `useCookie` and set `htmlAttrs` (`data-theme`) and `useState` on `import.meta.server`.
- **Dates, random numbers or screen width in the first render.** Server and browser disagree. Use `<NuxtTime>`, `useState` or CSS.
- **`navigateTo()` in middleware without `return`.** The page goes on loading.
- **Trusting page middleware for security.** It does not protect `/api`. Check the user in every server handler.
- **`readBody()` and `getQuery()` as they come.** Use `readValidatedBody()` and `getValidatedQuery()` with a schema.
- **A secret in `runtimeConfig.public` or `app.config`.** Both reach the browser. Keep it at the top level of `runtimeConfig` and read it with `useRuntimeConfig(event)`.
- **`process.client` and `process.server`.** Use `import.meta.client` and `import.meta.server`.
- **`swr`, `isr` or `cache` on a page with personal data.** The next visitor gets it.

## Performance
Send only what the page shows (`pick`, `transform`). `Lazy` prefix and `hydrate-on-visible` for heavy parts below the fold. `<NuxtImg>` with sizes (and a mobile `<source media>` inside `<picture>` when hiding a desktop hero via CSS so small viewports do not still fetch it). Preload critical `.woff2` fonts in `app.vue` with `useHead` using explicit `key`, `as: 'font'`, `type: 'font/woff2'`, and `crossorigin: 'anonymous'` so they start before CSS parses without duplicating across hydration. Route rules to prerender or cache public pages.

## Before 4.0
- Nuxt 3 has had no fixes, not even for security, since 31 July 2026. Tell the user once. Do not upgrade inside another task.
- Code lives in the root (`pages/`, `components/`), unless the config says otherwise.
- `data` from `useFetch` is deeply reactive, and `null` before it loads.

## From 4.0
- App code lives in `app/`. `server/`, `shared/` and `public/` stay in the root. Code for both sides goes in `shared/`.
- `data` is shallow: `data.value.name = 'x'` changes nothing on screen. Replace the whole value, or ask for `{ deep: true }`. It is `undefined` before it loads.
- Same key means same data, error and status everywhere, so use the same options too.
- In `createError`, use `status` and `statusText`.
