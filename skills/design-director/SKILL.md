---
name: design-director
description: Systematic UI design workflow for web apps and admin consoles. Use when building, restyling or reviewing any page, component or style. Auto-picks a style direction from the feature being built, writes the design brief first, then tokens, then runs a screenshot QA loop scaled to the change.
---

# Design Director

The bar: a design lead would believe this came from a professional team, and would recognize it as the same product at a glance. Two things count as a fail: generic "clean and modern" with no point of view, and anything that drifts away from the project's existing design baseline into its own separate look.

## 0. Read the existing design system first

- The project's global theme entry (e.g. `global.css`, `tokens.css`, Tailwind theme config): semantic variables, font stack, radius.
- Any project UI baseline or design docs: layout shell sizes, palette and per-module style exceptions.
- The page's existing local CSS and its class prefix.

Follow what exists; your job is to execute it with more craft. Before adding a color, adding a font other than the chosen preset's Latin fonts, or introducing a new material, state the reason in the brief and wait for the user to confirm.

## 1. Design brief: write it in chat BEFORE code

```
Feature / page:   ...
Audience & use:   ... (e.g. project managers, 1440px monitors, opened many times a day)
Density:          airy | balanced | dense
Style:            <number and name from references/styles.md> (auto-picked | user-named | continued from module)
Why this style:   one line tying a trait of the feature to the style
Layout:           primary/secondary structure (list ↔ detail, split panes, timeline…)
Signature move:   ONE memorable detail
Not doing:        what you are deliberately avoiding
```

For a small change (one component, local styling), the brief is two lines: Style (the existing style you continue) and what changes.

### Picking the style

1. The user named a style or gave a reference screenshot: use theirs. Style numbers and names follow the design-director style gallery, which `references/styles.md` mirrors one-to-one. If it is not in `references/styles.md`, write it up as a custom direction with fonts, colors, radius and signature move.
2. The module already has a style (check its local CSS and the project UI baseline): continue it. One style per tab.
3. Otherwise, which is the usual case because teammates rarely name a style: do not stop to ask. Use the feature → style table in `references/styles.md` and pick from the module, the main content shape and how often people use it. Mark it "auto-picked" in the brief with a one-line reason; the user can switch in their reply.

## 2. Tokens first

- The project's global semantic variables (`--primary`, `--background`, `--border`, `--muted-foreground`…) are the only color source. UI library components (e.g. shadcn) take their color through those variables and variants, not through stacked overrides.
- When a feature needs local tokens, declare `--<prefix>-*` on the feature's scope root class at the top of its local CSS (a 2–3 letter prefix, e.g. `ps-` for contracts & settlement). Derive the values from the global variables or from the chosen style, and write the tokens before any component rule.
- Component rules and JSX/TSX reference only tokens and utility theme classes: no raw hex or arbitrary px values, except for one-off illustrative detail. Utility classes (e.g. Tailwind) handle layout.
- Pick local tokens as needed: surface levels, borders, three text levels, accent soft background, semantic soft backgrounds, radius (ONE family), 2–3 shadow levels, motion durations and easing.
- Editing the global theme file (e.g. `global.css`) is a site-wide change and needs the user's confirmation.
- When you establish a new style (a new module or a new exception), record the style, its scope, the token prefix and key values in the project's UI baseline doc (if present), so later work on that module stays consistent.

## 3. Build order

Work in this order: layout & hierarchy → typography → color → detail (borders, dividers, texture) → states → motion → responsive. Get the hierarchy right in grayscale first: if the page doesn't read in grayscale, color won't save it.

## 4. Hard rules

The chosen preset's decoration (amount of color, borders, shadows, radius, texture, its signature loop) overrides the defaults below. Contrast, the type scale, tabular numerals, states, focus rings and `prefers-reduced-motion` always hold.

- **Typography:** Chinese text uses `--font-sans` (e.g. PingFang SC / Microsoft YaHei). Put the chosen preset's Latin fonts ahead of `--font-sans` in the module's font stack so Chinese falls through cleanly, and load them via `@fontsource` or project font config. Build hierarchy with size, weight and color (at most 2–3 weights). Baseline scale: page title 20px/600, section title 16px/600, body/controls 14px/400, table header 14px/500, helper 12px/400 (dense tables 13px). Amounts, quantities, dates and IDs use `font-variant-numeric: tabular-nums` and right-aligned numeric columns; IDs/code use the preset's mono font or `ui-monospace`. CJK text: no negative tracking, body line-height 1.6–1.8, no italics, headings at weight 600 rather than 700+, `text-wrap: balance` on headings so the last line is never a single character.
- **Color:** Neutrals carry 80–90% of the UI; `--primary` goes only on the primary action, active states and key data highlights. Semantic colors (success / warning / danger) stay separate and muted as soft-background pills with darker text, never confused with primary. Contrast: body text ≥4.5:1; `--muted-foreground` (`#999` is only ~2.8:1 on white) is kept for non-essential hints, while informative secondary text uses `#667085` level. Keep domain/tool-specific variables strictly scoped to their contexts.
- **Layout & spacing:** Spacing uses a 4px base (`4 8 12 16 24 32 48`); group related items closely and separate groups with space (proximity beats lines and boxes). Reuse the app's shared page shell (sidebar, top bar, page wrapper); never rebuild shell chrome inside a page. Not everything needs a card—solve with whitespace, hairlines and alignment first. Nest bordered containers at most 2 deep; `inner radius = outer radius − padding`. Left-align text by default against an explicit grid.
- **Detail:** Borders are 1px and low-contrast; soft layered shadows go only on floating layers (dialogs, dropdowns, floating panels), while static cards use borders only. Icons: explicit Lucide (or project standard) imports, one stroke width, sized 16/20px and aligned with text. Copy and data must look real (realistic business IDs like `P2026-068`, customer names, amounts with units); local fixture data must never pretend to be saved by the backend.
- **States:** Every interactive element needs default, hover, `focus-visible` (2px primary ring with offset), active and disabled states. Every data view needs loading (skeleton matching final layout), empty (with a next action) and error (clear localized message plus retry) states.
- **Motion:** Animate only `transform` and `opacity`: 120–200ms micro-interactions, 240–400ms UI transitions, ease-out to enter and ease-in to exit; no perpetual floating or bouncing. Honor `prefers-reduced-motion`. Keep large-area `backdrop-filter` off forms with heavy typing (caret blinks re-compute blur and cause input lag).
- **Responsive:** 1440px desktop is primary; check 375px as well. On narrow screens tables become cards or scroll horizontally with a sticky first column; touch targets ≥44px.

## 5. Admin-console specifics

- **Tables:** sticky header, right-aligned numbers, row hover, subtle dividers (never zebra stripes plus borders together). Show status as small soft pills with a dot. Put row actions in a trailing menu or reveal them on hover.
- **KPI tiles:** small label → large value → colored delta with arrow → optional sparkline. No giant icons in pastel circles.
- **Charts:** take colors from the tokens, keep gridlines very light, and prefer direct labels over legends.

## 6. Screenshot QA (scaled to the change)

| Change | QA |
| --- | --- |
| New page, new module, or restyle of a whole page or tab | One screenshot round: 1440 desktop, plus 375 when the narrow layout changed |
| Local styling, a single component, copy | No screenshots; review the code against `references/checklist.md` |
| User asks for visual verification | The viewports and rounds the user asks for |

The loop: screenshot → open and look at each image → list at most 5 problems against the checklist → fix → re-shoot only the viewports that changed. Stop after the first round if it finds nothing.

How to get screenshots:
1. Run `node <this skill's directory>/scripts/screenshot.mjs <url> [outDir] [--mobile]` from the target project directory. Output defaults to `.scratch/design-qa/`. If Playwright or Chromium is missing, confirm before letting it install dev dependencies into the project (or note any `package.json`/lockfile change in the completion report when pre-authorized).
2. When the page needs a login or backend data, build a temporary fixture under `.scratch/<feature>/` that renders the real components with mock data. Never commit it.

Don't list screenshot paths in replies. If no screenshot was taken, state the remaining visual risk in one line.

## 7. Instant fail (unless the user asked for it or it is a signature move of the chosen preset)

- Purple/blue gradients, rainbow gradients, gradient text, neon, off-palette teal or purple; emoji as icons; a pastel-circle icon on every card
- Every block wrapped in a `rounded-2xl shadow-lg` card; cards inside cards; marketing-style hero banners inside an app
- Glassmorphism everywhere; floating blurred blobs with no purpose; uniform 16px gaps everywhere with no rhythm
- Empty copy ("赋能", "一站式", "全面升级", "Unlock the power of…"); missing hover, focus, empty or loading states

## Done when

The brief was given; tokens come before component rules; every item in `references/checklist.md` was checked against the screenshots (or against the code, per the QA tier); nothing from the instant-fail list is present.

## Files

- `references/styles.md`: the 12 gallery presets with app/console adaptation notes and the feature → style auto-pick table.
- `references/checklist.md`: the visual QA checklist.
- `scripts/screenshot.mjs`: cross-project screenshot and sanity-check helper.
