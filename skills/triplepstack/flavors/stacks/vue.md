---
version: npm:vue through nuxt
checked: 3.5.48
news: https://github.com/vuejs/core/blob/main/CHANGELOG.md
---
# Vue

## Check with
`vue-tsc --noEmit`, and `eslint-plugin-vue` with `flat/recommended`. These are off by default and worth it: `vue/no-ref-object-reactivity-loss`, `vue/no-setup-props-reactivity-loss`.

## Avoid, and do this instead
- **`ref` plus `watch` to keep one value in step with another.** Use `computed`. No side effects and nothing async inside it.
- **`watch` without cleaning up.** An old, slow answer overwrites the new one. Cancel the earlier request.
- **`reactive()` for state you replace or destructure.** Both cut the link. Use `ref()`.
- **Changing a prop,** or an object inside it. Emit an event or use `defineModel`.
- **`:key="index"`** on a list that can be sorted, filtered or edited. State ends up on the wrong row. Use a stable id.
- **`v-html` with anything a person typed.** It runs their code. Use text, or sanitize it.
- **`v-if` and `v-for` on the same element.** Filter in a `computed`.
- **Passing `:active-id` to every row.** All rows update on each change. Pass `:active="item.id === activeId"`.
- **Mixins and `getCurrentInstance()`.** Use a composable.
- **A listener, timer or subscription without `onUnmounted`.**

## Composables
- Named `useX`. Called at the top of `setup`, not inside a callback or after an `await` in a plain function.
- Take a value, a ref or a getter (`MaybeRefOrGetter`) and read it with `toValue()` inside the `computed` or `watchEffect`.
- Return a plain object of refs, so it can be destructured.
- A `ref` outside the function is shared by everyone. With server rendering, that means every visitor.

## New components
`<script setup lang="ts">`, with typed `defineProps<{}>()` and `defineEmits<{}>()`. Follow the Options API where the project uses it.

## Before 3.0
- Vue 2 has had no fixes since the end of 2023. Tell the user. Composition API advice here applies only from 2.7.

## From 3.4
- `defineModel()` replaces the `modelValue` prop plus its `update:` event.

## Before 3.5
- Destructuring `defineProps()` gives fixed copies that never update. Use `props.x`, with `withDefaults()` for defaults.
- For a template ref, `const el = ref(null)` with the same name as in the template.

## From 3.5
- `const { size = 'm' } = defineProps<...>()` stays reactive and replaces `withDefaults()`. To pass one on, wrap it: `watch(() => size, ...)`, `useThing(() => size)`.
- `useTemplateRef('name')` for template refs, `useId()` for ids that match between server and browser.
- `onWatcherCleanup()` to cancel, called before the first `await`.
- `defineAsyncComponent({ loader, hydrate: hydrateOnVisible() })` for heavy parts below the fold.
