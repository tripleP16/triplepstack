# Accessibility

Open this for any change to a user interface. The bar is WCAG 2.2 level AA, which most accessibility laws point to.

## Build it in

- **Semantic elements first.** A `<button>` for actions, `<a href>` for navigation, real `<label>`s for inputs, headings in order, lists as lists. ARIA only fills gaps HTML cannot, and wrong ARIA is worse than none.
- **Keyboard.** Everything clickable works with Tab, Enter and Space; focus is visible (2.4.7, and 2.4.11 not hidden behind sticky headers); the order follows the reading order; dialogs trap focus and give it back on close; Escape closes them.
- **Names.** Every control and meaningful image has an accessible name (`alt`, `aria-label`, visible label). Decorative images get `alt=""`.
- **Contrast.** Text 4.5:1, large text and UI parts 3:1. Do not signal state with colour alone.
- **Size and spacing.** Pointer targets at least 24×24 CSS px (2.5.8). Text still works at 200% zoom and 320 px wide.
- **Motion.** Respect `prefers-reduced-motion`; nothing flashes more than three times a second.
- **Forms.** Errors say what is wrong and how to fix it, next to the field, and are announced (`aria-live` or focus). Do not make users type the same thing twice (3.3.7), and do not require a puzzle to log in (3.3.8).
- **Mobile.** Flutter: `Semantics`, `semanticLabel`, `MergeSemantics`, and tap targets of 48 dp. Native: content descriptions and dynamic type.

## Proof

- Run the project's accessibility checks through `flow run` when it has them: `axe` with Playwright (`@axe-core/playwright`), `jest-axe`, `eslint-plugin-jsx-a11y` or `vuejs-accessibility`, Flutter's `meetsGuideline(textContrastGuideline)` and `androidTapTargetGuideline`.
- In the visual proof (`references/visual-proof.md`), walk the new flow with the keyboard alone, once.
- Say plainly what was not checked, for example a screen reader pass.
