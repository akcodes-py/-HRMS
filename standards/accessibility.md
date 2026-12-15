# Accessibility standard (WCAG 2.2 AA target)

A screen is not done until it passes this list at 100 % zoom, 1920×1080, in both themes, with the
keyboard only.

## Semantics
- One `<h1>` per page, headings in order, no heading used for styling.
- Landmarks: `<aside>` navigation, `<main>` content, `<nav>` lists — the layout already provides
  these; new pages nest inside `<main>`.
- Interactive elements are real `<button>` / `<a>`. A clickable `<div>` needs `role`, `tabIndex`
  and key handlers, which is a review flag rather than a solution.
- Icon-only controls have an `aria-label`; decorative icons are `aria-hidden`.

## Keyboard
- Every action is reachable with Tab, activated with Enter/Space, and dismissed with Escape.
- Menus (tenant switcher, profile menu) trap nothing, close on Escape and return focus to the
  trigger.
- Focus is visible: 2 px ring, sufficient contrast, never `outline: none` without a replacement.
- No keyboard trap; the skip-to-content path lands on `<main>`.

## Forms
- Every input has a programmatic label (`<label for>` or `aria-label`); placeholders are not labels.
- Errors are announced (`aria-live="polite"` / `role="alert"`) and described (`aria-describedby`),
  not signalled by red alone.
- Required fields are marked in text, not only with `*`.

## Async behaviour
- Loading uses `aria-busy="true"` on the region plus a visible skeleton; a spinner alone is not an
  announcement.
- Results that replace content announce completion in an `aria-live` region (chat replies, screening
  results, toast messages).
- Toasts are dismissible and never the only carrier of an error message.

## Visual
- Contrast ≥ 4.5:1 for body text, ≥ 3:1 for large text and UI boundaries, in light `#F8FAFC` and
  dark `#09090B` themes.
- Information is never colour-only (status badges carry text or icons).
- Text respects user font scaling up to 200 % without clipping or overlapping.
- Motion: transitions are 180 ms ease-out; anything longer or looping respects
  `prefers-reduced-motion`.
- Numbers use `tabular-nums` so columns do not shift.

## Verification (manual, per release)
1. Tab through the page: order matches visual order, focus always visible.
2. Zoom to 200 %: no clipped text, no horizontal scroll at 1920 px.
3. Toggle both themes and check contrast on the densest table.
4. Trigger each async state and confirm it is announced.
5. Automated assistance: axe DevTools or Lighthouse accessibility audit on the changed page; zero
   critical/serious findings before release.
