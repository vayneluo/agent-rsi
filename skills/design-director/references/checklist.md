# Visual QA Checklist

Run it against the screenshots when there are any, otherwise against the code. List the top 5 problems, fix them, then re-shoot only the viewports that changed.

## First glance
- [ ] **5-second test:** within 5 seconds it is clear what this page is and what the main action is.
- [ ] **Squint test:** there is ONE clear focal point and an obvious reading order.
- [ ] **Style test:** someone could name the chosen style without reading the brief, and the signature move is there.
- [ ] **Consistency test:** next to the sidebar and top bar, it looks like the same product.
- [ ] Nothing from the SKILL.md instant-fail list is visible.

## Typography
- [ ] Chinese on `--font-sans`, Latin fonts only from the chosen preset; sizes and weights follow the baseline; at most 3 weights.
- [ ] Amounts, quantities and dates use tabular numbers; numeric columns are right-aligned.
- [ ] CJK text has no negative tracking or italics, body line-height ≥1.6, and no heading ends on a single character.

## Color
- [ ] The amount of color matches the preset (neutrals dominate unless it says otherwise), and the primary marks only what matters.
- [ ] Contrast passes: body ≥4.5:1, and secondary text that carries information isn't `#999`.
- [ ] Semantic colors are consistent and not confused with the primary.
- [ ] Every color comes from a global variable or a local token; no stray hex values.

## Layout & spacing
- [ ] Every gap comes from the 4px scale, and rhythm varies between sections.
- [ ] Left edges and baselines align to the grid.
- [ ] No more than 2 levels of nested bordered boxes; one radius family; nested radii are correct.

## Detail
- [ ] Borders and shadows follow the preset; where it sets none, borders are low-contrast hairlines and shadows appear only on floating layers.
- [ ] Lucide icons only, with consistent stroke and size.
- [ ] Copy and data look like real business data, and fixture data never pretends to be saved.

## States
- [ ] Buttons, links, inputs and table rows have hover, `focus-visible`, active and disabled states.
- [ ] Loading skeletons match the real layout; empty states offer a next action; errors show a Chinese message and retry.

## Motion
- [ ] Only transform/opacity animate, with no layout shift; `prefers-reduced-motion` is respected.

## Responsive & technical
- [ ] 1440: content width is capped and lines aren't stretched.
- [ ] 375 (when narrow layout is in scope): no horizontal overflow, touch targets ≥44px, tables become cards or scroll horizontally.
- [ ] No console errors.
