---
version: npm:typescript
checked: 7.1.2
news: https://devblogs.microsoft.com/typescript/
---
# TypeScript

## Check with
The project's own scripts first. Otherwise `tsc --noEmit`, and `typescript-eslint` with `recommendedTypeChecked`, which finds promises nobody waits for.

## Avoid, and do this instead
- **`any`, `as unknown as X`, `!` and `@ts-ignore` to silence an error.** Fix the type. If you cannot, use `unknown` and narrow it, or `@ts-expect-error` with the reason.
- **`as X` on data from outside:** `JSON.parse`, `res.json()`, forms, storage, environment. It checks nothing. Check the shape once at the border, with the schema library the project has.
- **`list.forEach(async ...)`.** Nobody waits for it and its errors are lost. Use `for...of` with `await`, or `Promise.all`.
- **Several optional fields for one state.** Use a union with a `kind` field, and end the `switch` with a `never` check so that a new case fails to compile.
- **The same type written twice.** Derive it: `typeof`, `Pick`, `Omit`, `ReturnType`, `z.infer`.
- **`const x: Type = ...` when the exact value matters.** `satisfies Type` checks it without losing detail.
- **A type parameter used only once.** It adds nothing: use the plain type.
- **A swallowed error:** an empty `catch`, or one that only logs and goes on.

## New tsconfig
`strict` plus `noUncheckedIndexedAccess`, which `strict` does not include: without it, `list[0]` is never `undefined`. In an existing project, turning it on is a change of its own.

## From 5.5
- `list.filter(x => x !== undefined)` narrows by itself. Do not write a type guard for it.

## From 5.8
- If Node runs the `.ts` files directly, set `erasableSyntaxOnly`: no `enum`, no `namespace`, no constructor shortcuts. Use a union or an `as const` object.

## Before 6.0
- `strict` is off unless the tsconfig says so. Check before you trust a type.

## From 6.0
- The defaults changed. `strict` is on. `types` is empty, so list what you use, such as `["node"]`. `rootDir` is the folder of the tsconfig.
- `baseUrl`, `moduleResolution: node` and `target: es5` are deprecated, and an error in 7. `paths` works without `baseUrl`. Use `bundler` or `nodenext`. Do not hide it with `ignoreDeprecations`.

## From 7.0
- Version 7 has no compiler API yet, so `typescript-eslint` and `vue-tsc` crash with it (tried with 7.1.2). If the project uses them, keep both versions: `npm i -D typescript@npm:@typescript/typescript6 @typescript/native@npm:typescript@7`. Then `tsc` is version 7 and the other tools use 6.
